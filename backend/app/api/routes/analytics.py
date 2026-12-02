from fastapi import APIRouter, Depends

from app.api.deps import WorkspaceContext, require_workspace_role
from app.core.db import get_db_conn

router = APIRouter(prefix="/api/workspaces/{workspace_id}/analytics", tags=["analytics"])


@router.get("/overview")
def analytics_overview(ctx: WorkspaceContext = Depends(require_workspace_role("viewer"))):
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    COUNT(*)::int AS total_queries,
                    COALESCE(SUM(prompt_tokens), 0)::int AS total_prompt_tokens,
                    COALESCE(SUM(completion_tokens), 0)::int AS total_completion_tokens,
                    COALESCE(ROUND(AVG(latency_ms)::numeric, 1), 0)::float AS avg_latency_ms,
                    COALESCE(PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY latency_ms), 0)::float AS p95_latency_ms,
                    COUNT(*) FILTER (WHERE guardrail_blocked)::int AS blocked_queries
                FROM usage_events
                WHERE workspace_id = %s
                """,
                (ctx.workspace_id,),
            )
            usage = dict(cur.fetchone())

            cur.execute(
                """
                SELECT
                    COUNT(*)::int AS total_documents,
                    COALESCE(SUM(chunk_count), 0)::int AS total_chunks
                FROM documents
                WHERE workspace_id = %s
                """,
                (ctx.workspace_id,),
            )
            corpus = dict(cur.fetchone())

            cur.execute(
                """
                SELECT
                    COUNT(*) FILTER (WHERE status = 'pending')::int AS pending_approvals,
                    COUNT(*) FILTER (WHERE status = 'executed')::int AS executed_workflows,
                    COUNT(*) FILTER (WHERE status = 'rejected')::int AS rejected_workflows
                FROM pending_approvals
                WHERE workspace_id = %s
                """,
                (ctx.workspace_id,),
            )
            workflows = dict(cur.fetchone())

            cur.execute(
                """
                SELECT id, dataset_size, recall_at_5, mrr_at_5, citation_rate, abstention_accuracy,
                       injection_block_rate, avg_latency_ms, created_at
                FROM evaluation_runs
                WHERE workspace_id = %s
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (ctx.workspace_id,),
            )
            latest_eval = cur.fetchone()

            cur.execute(
                """
                SELECT action, resource_type, resource_id, metadata, created_at
                FROM audit_logs
                WHERE workspace_id = %s
                ORDER BY created_at DESC
                LIMIT 12
                """,
                (ctx.workspace_id,),
            )
            recent_audit = [dict(r) for r in cur.fetchall()]

    return {
        "usage": usage,
        "corpus": corpus,
        "workflows": workflows,
        "latest_evaluation": dict(latest_eval) if latest_eval else None,
        "recent_audit_logs": recent_audit,
    }
