import hashlib
import hmac
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from app.core.config import get_settings
from tests.conftest import auth_headers


def test_langgraph_human_approval_and_n8n_webhook_dispatch(client, workspace_ids, monkeypatch):
    received_webhooks: list[dict] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            received_webhooks.append(
                {
                    "body": json.loads(raw.decode("utf-8")),
                    "raw": raw,
                    "sig": self.headers.get("X-Nexus-Signature", ""),
                }
            )
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"ok": true}')

        def log_message(self, format, *args):
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        settings = get_settings()
        monkeypatch.setattr(settings, "n8n_webhook_url", f"http://127.0.0.1:{port}/webhook/test")
        monkeypatch.setattr(settings, "n8n_webhook_secret", "test-hmac-secret")

        ws_id = workspace_ids["acme-engineering"]
        editor_h = auth_headers(client, "editor@nexus-demo.dev")
        viewer_h = auth_headers(client, "viewer@nexus-demo.dev")

        # 1. Trigger agent request that requires external workflow approval
        chat_resp = client.post(
            f"/api/workspaces/{ws_id}/chat",
            headers=editor_h,
            json={"query": "Summarize SEV1 acknowledgement SLA and trigger n8n workflow escalation."},
        )
        assert chat_resp.status_code == 200, chat_resp.text
        data = chat_resp.json()
        assert data["approval_request"] is not None
        approval_id = data["approval_request"]["id"]
        assert data["approval_request"]["status"] == "pending"
        # Not executed before human approval!
        assert len(received_webhooks) == 0

        # 2. Viewer cannot approve
        viewer_approve = client.post(
            f"/api/workspaces/{ws_id}/approvals/{approval_id}/decision",
            headers=viewer_h,
            json={"decision": "approved", "note": "Unauthorized"},
        )
        assert viewer_approve.status_code == 403

        # 3. Editor approves -> webhook fires with valid HMAC signature
        approve = client.post(
            f"/api/workspaces/{ws_id}/approvals/{approval_id}/decision",
            headers=editor_h,
            json={"decision": "approved", "note": "Verified SEV1 runbook escalation"},
        )
        assert approve.status_code == 200, approve.text
        updated = approve.json()["approval"]
        assert updated["status"] == "executed"
        assert len(received_webhooks) == 1
        expected_sig = hmac.new(
            b"test-hmac-secret",
            received_webhooks[0]["raw"],
            hashlib.sha256,
        ).hexdigest()
        assert received_webhooks[0]["sig"] == f"sha256={expected_sig}"

        # 4. Double-deciding fails cleanly
        replay = client.post(
            f"/api/workspaces/{ws_id}/approvals/{approval_id}/decision",
            headers=editor_h,
            json={"decision": "approved", "note": "Replay"},
        )
        assert replay.status_code == 400
    finally:
        server.shutdown()
        server.server_close()
