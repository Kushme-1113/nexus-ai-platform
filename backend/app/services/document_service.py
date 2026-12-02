import hashlib
import io
import json
import re
from typing import Any

from pypdf import PdfReader

from app.core.db import get_db_conn
from app.core.logging import get_logger
from app.core.redis_client import cache_client
from app.services.embedding_service import embed_texts

logger = get_logger(__name__)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


def extract_text_from_bytes(filename: str, content_bytes: bytes) -> str:
    if len(content_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError("Uploaded file exceeds 10 MB limit.")

    lower = filename.lower()
    if lower.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(content_bytes))
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n\n".join(p.strip() for p in pages if p.strip())
        if not text.strip():
            raise ValueError("PDF contains no extractable text layer.")
        return text

    if lower.endswith((".txt", ".md", ".csv", ".log")):
        return content_bytes.decode("utf-8", errors="replace")

    if lower.endswith(".json"):
        parsed = json.loads(content_bytes.decode("utf-8"))
        return json.dumps(parsed, indent=2)

    raise ValueError("Unsupported file type. Supported formats: .pdf, .md, .txt, .json")


def chunk_text(text: str, chunk_size: int = 650, overlap: int = 100) -> list[str]:
    normalized = re.sub(r"\r\n?", "\n", text).strip()
    if not normalized:
        return []

    paragraphs = [p.strip() for p in re.split(r"\n{2,}", normalized) if p.strip()]
    chunks: list[str] = []
    current = ""

    for para in paragraphs:
        if len(para) > chunk_size:
            if current:
                chunks.append(current.strip())
                current = ""
            start = 0
            while start < len(para):
                end = min(len(para), start + chunk_size)
                piece = para[start:end].strip()
                if piece:
                    chunks.append(piece)
                if end >= len(para):
                    break
                start = max(start + 1, end - overlap)
            continue

        candidate = f"{current}\n\n{para}".strip() if current else para
        if len(candidate) <= chunk_size:
            current = candidate
        else:
            chunks.append(current.strip())
            tail = current[-overlap:] if overlap > 0 and len(current) > overlap else ""
            current = f"{tail}\n\n{para}".strip() if tail else para

    if current.strip():
        chunks.append(current.strip())

    return chunks


def ingest_document(
    *,
    workspace_id: str,
    uploaded_by: str | None,
    title: str,
    filename: str,
    mime_type: str,
    content_bytes: bytes,
    min_role: str = "viewer",
) -> dict[str, Any]:
    if min_role not in ("viewer", "editor", "admin"):
        raise ValueError("min_role must be viewer, editor, or admin.")

    raw_text = extract_text_from_bytes(filename, content_bytes)
    chunks = chunk_text(raw_text)
    if not chunks:
        raise ValueError("Document produced zero indexable text chunks.")

    content_hash = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
    embeddings = embed_texts(chunks)

    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, title, filename, min_role, chunk_count, status, created_at
                FROM documents
                WHERE workspace_id = %s AND content_hash = %s
                """,
                (workspace_id, content_hash),
            )
            existing = cur.fetchone()
            if existing:
                return {**dict(existing), "deduplicated": True}

            cur.execute(
                """
                INSERT INTO documents (
                    workspace_id, uploaded_by, title, filename, mime_type,
                    content_hash, min_role, char_count, chunk_count, status
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'indexed')
                RETURNING id, workspace_id, title, filename, min_role, char_count, chunk_count, status, created_at
                """,
                (
                    workspace_id,
                    uploaded_by,
                    title.strip() or filename,
                    filename,
                    mime_type,
                    content_hash,
                    min_role,
                    len(raw_text),
                    len(chunks),
                ),
            )
            doc = dict(cur.fetchone())

            for idx, (chunk_body, vec) in enumerate(zip(chunks, embeddings)):
                vec_str = "[" + ",".join(f"{x:.6f}" for x in vec) + "]"
                cur.execute(
                    """
                    INSERT INTO document_chunks (
                        document_id, workspace_id, chunk_index, content,
                        token_estimate, min_role, embedding, metadata
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s::vector, %s::jsonb)
                    """,
                    (
                        doc["id"],
                        workspace_id,
                        idx,
                        chunk_body,
                        max(1, len(chunk_body.split())),
                        min_role,
                        vec_str,
                        json.dumps({"filename": filename, "title": doc["title"]}),
                    ),
                )

            cur.execute(
                """
                INSERT INTO audit_logs (workspace_id, user_id, action, resource_type, resource_id, metadata)
                VALUES (%s, %s, 'document.ingest', 'document', %s, %s::jsonb)
                """,
                (
                    workspace_id,
                    uploaded_by,
                    str(doc["id"]),
                    json.dumps({"filename": filename, "chunks": len(chunks), "min_role": min_role}),
                ),
            )
            conn.commit()

    cache_client.delete_pattern(f"retrieval:{workspace_id}:")
    logger.info("Ingested document %s (%d chunks)", doc["id"], len(chunks))
    return {**doc, "deduplicated": False}


def list_documents(workspace_id: str, allowed_roles: list[str]) -> list[dict[str, Any]]:
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, workspace_id, title, filename, mime_type, min_role,
                       char_count, chunk_count, status, created_at
                FROM documents
                WHERE workspace_id = %s AND min_role = ANY(%s)
                ORDER BY created_at DESC
                """,
                (workspace_id, allowed_roles),
            )
            return [dict(row) for row in cur.fetchall()]


def delete_document(workspace_id: str, document_id: str, actor_id: str) -> bool:
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM documents WHERE id = %s AND workspace_id = %s RETURNING id",
                (document_id, workspace_id),
            )
            deleted = cur.fetchone()
            if not deleted:
                return False
            cur.execute(
                """
                INSERT INTO audit_logs (workspace_id, user_id, action, resource_type, resource_id)
                VALUES (%s, %s, 'document.delete', 'document', %s)
                """,
                (workspace_id, actor_id, document_id),
            )
            conn.commit()
    cache_client.delete_pattern(f"retrieval:{workspace_id}:")
    return True
