from fastapi import APIRouter, Depends

from app.api.deps import WorkspaceContext, require_workspace_role
from app.core.db import get_db_conn
from app.services.evaluation_service import run_workspace_evaluation

router = APIRouter(prefix="/api/workspaces/{workspace_id}/evaluation", tags=["evaluation"])


@router.get("")
def list_evaluation_runs(ctx: WorkspaceContext = Depends(require_workspace_role("viewer"))):
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, dataset_size, recall_at_5, mrr_at_5, citation_rate,
                       abstention_accuracy, injection_block_rate, avg_latency_ms,
                       details, created_at
                FROM evaluation_runs
                WHERE workspace_id = %s
                ORDER BY created_at DESC
                LIMIT 15
                """,
                (ctx.workspace_id,),
            )
            return {"runs": [dict(r) for r in cur.fetchall()]}


@router.post("/run")
def trigger_evaluation(ctx: WorkspaceContext = Depends(require_workspace_role("editor"))):
    run = run_workspace_evaluation(
        workspace_id=ctx.workspace_id,
        member_role=ctx.role,
        triggered_by=ctx.user.user_id,
    )
    return {"run": run}
