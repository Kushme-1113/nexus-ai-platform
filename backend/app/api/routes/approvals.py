from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import WorkspaceContext, require_workspace_role
from app.core.db import get_db_conn
from app.models.schemas import ApprovalDecisionRequest
from app.services.workflow_service import decide_and_execute_approval

router = APIRouter(prefix="/api/workspaces/{workspace_id}/approvals", tags=["approvals"])


@router.get("")
def list_approvals(ctx: WorkspaceContext = Depends(require_workspace_role("viewer"))):
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT pa.id, pa.tool_name, pa.action_summary, pa.payload, pa.status,
                       pa.decision_note, pa.execution_result, pa.created_at, pa.decided_at,
                       u.email AS requested_by_email
                FROM pending_approvals pa
                LEFT JOIN users u ON u.id = pa.requested_by
                WHERE pa.workspace_id = %s
                ORDER BY pa.created_at DESC
                LIMIT 50
                """,
                (ctx.workspace_id,),
            )
            return {"approvals": [dict(r) for r in cur.fetchall()]}


@router.post("/{approval_id}/decision")
def decide_approval(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role("editor")),
):
    try:
        updated = decide_and_execute_approval(
            workspace_id=ctx.workspace_id,
            approval_id=approval_id,
            decided_by=ctx.user.user_id,
            decision=payload.decision,
            note=payload.note,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"approval": updated}
