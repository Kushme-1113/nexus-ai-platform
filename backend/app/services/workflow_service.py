import hashlib
import hmac
import json
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.db import get_db_conn
from app.core.logging import get_logger

logger = get_logger(__name__)

ALLOWED_TOOLS = {
    "create_incident_ticket": {
        "description": "Create an incident or engineering ticket in the external tracker",
        "required_fields": ["title", "severity", "summary"],
    },
    "send_slack_notification": {
        "description": "Dispatch a structured notification to a workspace operations channel",
        "required_fields": ["channel", "message"],
    },
    "trigger_n8n_workflow": {
        "description": "Invoke an external n8n automation webhook with structured context",
        "required_fields": ["workflow_key", "summary"],
    },
}


def create_pending_approval(
    *,
    workspace_id: str,
    conversation_id: str | None,
    requested_by: str,
    tool_name: str,
    action_summary: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    if tool_name not in ALLOWED_TOOLS:
        raise ValueError(f"Unsupported tool: {tool_name}")

    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO pending_approvals (
                    workspace_id, conversation_id, requested_by,
                    tool_name, action_summary, payload, status
                )
                VALUES (%s, %s, %s, %s, %s, %s::jsonb, 'pending')
                RETURNING id, workspace_id, conversation_id, requested_by,
                          tool_name, action_summary, payload, status, created_at
                """,
                (
                    workspace_id,
                    conversation_id,
                    requested_by,
                    tool_name,
                    action_summary,
                    json.dumps(payload),
                ),
            )
            row = dict(cur.fetchone())
            cur.execute(
                """
                INSERT INTO audit_logs (workspace_id, user_id, action, resource_type, resource_id, metadata)
                VALUES (%s, %s, 'approval.requested', 'pending_approval', %s, %s::jsonb)
                """,
                (workspace_id, requested_by, str(row["id"]), json.dumps({"tool_name": tool_name})),
            )
            conn.commit()
    return row


def decide_and_execute_approval(
    *,
    workspace_id: str,
    approval_id: str,
    decided_by: str,
    decision: str,
    note: str = "",
) -> dict[str, Any]:
    if decision not in ("approved", "rejected"):
        raise ValueError("Decision must be 'approved' or 'rejected'.")

    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, workspace_id, tool_name, action_summary, payload, status
                FROM pending_approvals
                WHERE id = %s AND workspace_id = %s
                FOR UPDATE
                """,
                (approval_id, workspace_id),
            )
            approval = cur.fetchone()
            if not approval:
                raise KeyError("Approval request not found in workspace.")
            if approval["status"] != "pending":
                raise ValueError(f"Approval already finalized with status '{approval['status']}'.")

            if decision == "rejected":
                cur.execute(
                    """
                    UPDATE pending_approvals
                    SET status = 'rejected', decided_by = %s, decision_note = %s, decided_at = NOW()
                    WHERE id = %s
                    RETURNING *
                    """,
                    (decided_by, note, approval_id),
                )
                updated = dict(cur.fetchone())
                cur.execute(
                    """
                    INSERT INTO audit_logs (workspace_id, user_id, action, resource_type, resource_id, metadata)
                    VALUES (%s, %s, 'approval.rejected', 'pending_approval', %s, %s::jsonb)
                    """,
                    (workspace_id, decided_by, approval_id, json.dumps({"note": note})),
                )
                conn.commit()
                return updated

            execution_status, target, exec_result = _dispatch_external_action(
                workspace_id=workspace_id,
                approval_id=approval_id,
                tool_name=approval["tool_name"],
                payload=approval["payload"],
            )

            final_status = "executed" if execution_status in ("delivered", "simulated") else "failed"
            cur.execute(
                """
                UPDATE pending_approvals
                SET status = %s, decided_by = %s, decision_note = %s,
                    execution_result = %s::jsonb, decided_at = NOW()
                WHERE id = %s
                RETURNING *
                """,
                (final_status, decided_by, note, json.dumps(exec_result), approval_id),
            )
            updated = dict(cur.fetchone())
            cur.execute(
                """
                INSERT INTO workflow_executions (
                    workspace_id, approval_id, target, status, request_payload, response_payload
                )
                VALUES (%s, %s, %s, %s, %s::jsonb, %s::jsonb)
                """,
                (
                    workspace_id,
                    approval_id,
                    target,
                    execution_status,
                    json.dumps(approval["payload"]),
                    json.dumps(exec_result),
                ),
            )
            cur.execute(
                """
                INSERT INTO audit_logs (workspace_id, user_id, action, resource_type, resource_id, metadata)
                VALUES (%s, %s, 'approval.executed', 'pending_approval', %s, %s::jsonb)
                """,
                (
                    workspace_id,
                    decided_by,
                    approval_id,
                    json.dumps({"tool_name": approval["tool_name"], "execution_status": execution_status}),
                ),
            )
            conn.commit()
            return updated


def _dispatch_external_action(
    *,
    workspace_id: str,
    approval_id: str,
    tool_name: str,
    payload: dict[str, Any],
) -> tuple[str, str, dict[str, Any]]:
    settings = get_settings()
    body = {
        "event": "nexus.workflow.approved",
        "workspace_id": workspace_id,
        "approval_id": approval_id,
        "tool_name": tool_name,
        "payload": payload,
    }

    if settings.n8n_webhook_url:
        raw_body = json.dumps(body, sort_keys=True).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if settings.n8n_webhook_secret:
            sig = hmac.new(
                settings.n8n_webhook_secret.encode("utf-8"),
                raw_body,
                hashlib.sha256,
            ).hexdigest()
            headers["X-Nexus-Signature"] = f"sha256={sig}"
        try:
            with httpx.Client(timeout=8.0) as client:
                resp = client.post(settings.n8n_webhook_url, content=raw_body, headers=headers)
            if 200 <= resp.status_code < 300:
                return (
                    "delivered",
                    settings.n8n_webhook_url,
                    {"http_status": resp.status_code, "body": resp.text[:500]},
                )
            return (
                "failed",
                settings.n8n_webhook_url,
                {"http_status": resp.status_code, "error": resp.text[:500]},
            )
        except Exception as exc:
            logger.warning("n8n webhook dispatch failed: %s", exc)
            return ("failed", settings.n8n_webhook_url, {"error": str(exc)})

    return (
        "simulated",
        f"internal-simulator://{tool_name}",
        {
            "mode": "simulated_local_webhook",
            "message": f"Executed '{tool_name}' after human approval (set N8N_WEBHOOK_URL for live n8n delivery).",
            "dispatched_payload": body,
        },
    )
