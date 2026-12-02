import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.api.deps import WorkspaceContext, enforce_rate_limit, require_workspace_role
from app.core.db import get_db_conn
from app.models.schemas import ChatRequest
from app.services.agent_service import run_agent_turn

router = APIRouter(prefix="/api/workspaces/{workspace_id}", tags=["chat"])


def _ensure_conversation(workspace_id: str, user_id: str, conversation_id: str | None, query: str) -> str:
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            if conversation_id:
                cur.execute(
                    "SELECT id FROM conversations WHERE id = %s AND workspace_id = %s",
                    (conversation_id, workspace_id),
                )
                row = cur.fetchone()
                if not row:
                    raise HTTPException(status_code=404, detail="Conversation not found in workspace.")
                return str(row["id"])

            title = query.strip()[:72] or "New Conversation"
            cur.execute(
                """
                INSERT INTO conversations (workspace_id, user_id, title)
                VALUES (%s, %s, %s)
                RETURNING id
                """,
                (workspace_id, user_id, title),
            )
            new_id = str(cur.fetchone()["id"])
            conn.commit()
            return new_id


@router.get("/conversations")
def list_conversations(ctx: WorkspaceContext = Depends(require_workspace_role("viewer"))):
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, title, created_at, updated_at
                FROM conversations
                WHERE workspace_id = %s
                ORDER BY updated_at DESC
                LIMIT 30
                """,
                (ctx.workspace_id,),
            )
            return {"conversations": [dict(r) for r in cur.fetchall()]}


@router.get("/conversations/{conversation_id}/messages")
def get_messages(
    conversation_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_role("viewer")),
):
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM conversations WHERE id = %s AND workspace_id = %s",
                (conversation_id, ctx.workspace_id),
            )
            if not cur.fetchone():
                raise HTTPException(status_code=404, detail="Conversation not found in workspace.")
            cur.execute(
                """
                SELECT id, role, content, citations, agent_trace, guardrail_status, latency_ms, token_usage, created_at
                FROM messages
                WHERE conversation_id = %s AND workspace_id = %s
                ORDER BY created_at ASC
                """,
                (conversation_id, ctx.workspace_id),
            )
            return {"messages": [dict(r) for r in cur.fetchall()]}


@router.post("/chat", dependencies=[Depends(enforce_rate_limit("chat", 40, 60))])
def chat_sync(
    payload: ChatRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role("viewer")),
):
    conv_id = _ensure_conversation(ctx.workspace_id, ctx.user.user_id, payload.conversation_id, payload.query)
    return run_agent_turn(
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.user_id,
        member_role=ctx.role,
        conversation_id=conv_id,
        query=payload.query,
    )


@router.post("/chat/stream", dependencies=[Depends(enforce_rate_limit("chat_stream", 40, 60))])
async def chat_stream(
    payload: ChatRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role("viewer")),
):
    conv_id = _ensure_conversation(ctx.workspace_id, ctx.user.user_id, payload.conversation_id, payload.query)
    result = run_agent_turn(
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.user_id,
        member_role=ctx.role,
        conversation_id=conv_id,
        query=payload.query,
    )

    async def event_generator():
        yield f"event: status\ndata: {json.dumps({'stage': 'guardrail_and_retrieval', 'conversation_id': conv_id})}\n\n"
        yield f"event: citations\ndata: {json.dumps({'citations': result['citations']})}\n\n"
        words = result["answer"].split(" ")
        chunk_buf: list[str] = []
        for idx, word in enumerate(words):
            chunk_buf.append(word)
            if len(chunk_buf) >= 4 or idx == len(words) - 1:
                piece = (" " if idx >= len(chunk_buf) else "") + " ".join(chunk_buf)
                yield f"event: token\ndata: {json.dumps({'text': piece})}\n\n"
                chunk_buf = []
                await asyncio.sleep(0.01)
        if result["approval_request"]:
            yield f"event: approval_required\ndata: {json.dumps(result['approval_request'])}\n\n"
        yield f"event: done\ndata: {json.dumps(result)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")
