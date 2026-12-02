from tests.conftest import auth_headers


def test_login_and_invalid_token_rejected(client):
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "admin@nexus-demo.dev", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    unauth = client.get("/api/auth/me")
    assert unauth.status_code == 401

    bad_jwt = client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert bad_jwt.status_code == 401

    ok_headers = auth_headers(client, "admin@nexus-demo.dev")
    me = client.get("/api/auth/me", headers=ok_headers)
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "admin@nexus-demo.dev"


def test_rbac_enforcement_on_documents_and_approvals(client, workspace_ids):
    ws_id = workspace_ids["acme-engineering"]
    viewer_h = auth_headers(client, "viewer@nexus-demo.dev")
    editor_h = auth_headers(client, "editor@nexus-demo.dev")

    # Viewer cannot upload documents
    upload_viewer = client.post(
        f"/api/workspaces/{ws_id}/documents/upload",
        headers=viewer_h,
        files={"file": ("note.txt", b"Some viewer note content", "text/plain")},
        data={"title": "Viewer Note", "min_role": "viewer"},
    )
    assert upload_viewer.status_code == 403

    # Editor cannot classify a document as admin-only
    upload_admin_doc = client.post(
        f"/api/workspaces/{ws_id}/documents/upload",
        headers=editor_h,
        files={"file": ("secret.txt", b"Admin secret note", "text/plain")},
        data={"title": "Attempted Admin Doc", "min_role": "admin"},
    )
    assert upload_admin_doc.status_code == 403

    # Viewer cannot run evaluation
    eval_viewer = client.post(f"/api/workspaces/{ws_id}/evaluation/run", headers=viewer_h)
    assert eval_viewer.status_code == 403
