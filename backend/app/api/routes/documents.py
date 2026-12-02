from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from app.api.deps import WorkspaceContext, require_workspace_role
from app.models.schemas import SearchRequest
from app.services.document_service import delete_document, ingest_document, list_documents
from app.services.guardrail_service import allowed_roles_for_member
from app.services.retrieval_service import hybrid_search

router = APIRouter(prefix="/api/workspaces/{workspace_id}/documents", tags=["documents"])


@router.get("")
def get_documents(ctx: WorkspaceContext = Depends(require_workspace_role("viewer"))):
    allowed = allowed_roles_for_member(ctx.role)
    docs = list_documents(ctx.workspace_id, allowed)
    return {"documents": docs, "member_role": ctx.role}


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(default=""),
    min_role: str = Form(default="viewer"),
    ctx: WorkspaceContext = Depends(require_workspace_role("editor")),
):
    if min_role == "admin" and ctx.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only workspace admins can classify documents as admin-only.",
        )
    content = await file.read()
    try:
        doc = ingest_document(
            workspace_id=ctx.workspace_id,
            uploaded_by=ctx.user.user_id,
            title=title or (file.filename or "Untitled"),
            filename=file.filename or "upload.txt",
            mime_type=file.content_type or "application/octet-stream",
            content_bytes=content,
            min_role=min_role,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"document": doc}


@router.delete("/{document_id}")
def remove_document(
    document_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_role("editor")),
):
    deleted = delete_document(ctx.workspace_id, document_id, ctx.user.user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Document not found in workspace.")
    return {"deleted": True, "document_id": document_id}


@router.post("/search")
def search_workspace_documents(
    payload: SearchRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role("viewer")),
):
    results = hybrid_search(
        workspace_id=ctx.workspace_id,
        member_role=ctx.role,
        query=payload.query,
        top_k=payload.top_k,
    )
    return {"results": results}
