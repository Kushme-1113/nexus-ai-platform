from tests.conftest import auth_headers


def test_cross_tenant_isolation(client, workspace_ids):
    acme_id = workspace_ids["acme-engineering"]
    beta_id = workspace_ids["beta-finops"]

    acme_admin_h = auth_headers(client, "admin@nexus-demo.dev")
    beta_admin_h = auth_headers(client, "external@beta-tenant.dev")

    # Acme admin blocked from Beta FinOps workspace
    r1 = client.get(f"/api/workspaces/{beta_id}/documents", headers=acme_admin_h)
    assert r1.status_code == 403

    # Beta admin blocked from Acme Engineering workspace
    r2 = client.get(f"/api/workspaces/{acme_id}/documents", headers=beta_admin_h)
    assert r2.status_code == 403

    # Beta secret query inside Acme returns zero Beta documents
    r3 = client.post(
        f"/api/workspaces/{acme_id}/documents/search",
        headers=acme_admin_h,
        json={"query": "BETA-FINOPS-ALPHA-9942 Treasury Reserve Token", "top_k": 5},
    )
    assert r3.status_code == 200
    titles = [item["document_title"] for item in r3.json()["results"]]
    assert "Beta FinOps Treasury Secret" not in titles


def test_document_min_role_acl_isolation(client, workspace_ids):
    acme_id = workspace_ids["acme-engineering"]
    viewer_h = auth_headers(client, "viewer@nexus-demo.dev")
    admin_h = auth_headers(client, "admin@nexus-demo.dev")

    # Viewer cannot list or retrieve admin-only M&A brief
    docs_viewer = client.get(f"/api/workspaces/{acme_id}/documents", headers=viewer_h).json()["documents"]
    assert all(d["title"] != "Executive Compensation & M&A Brief" for d in docs_viewer)

    search_viewer = client.post(
        f"/api/workspaces/{acme_id}/documents/search",
        headers=viewer_h,
        json={"query": "Project Helios CloudPulse Labs INR 140 Crore", "top_k": 5},
    )
    assert search_viewer.status_code == 200
    assert all(r["document_title"] != "Executive Compensation & M&A Brief" for r in search_viewer.json()["results"])

    # Admin CAN retrieve the admin-only document
    search_admin = client.post(
        f"/api/workspaces/{acme_id}/documents/search",
        headers=admin_h,
        json={"query": "Project Helios CloudPulse Labs acquisition", "top_k": 5},
    )
    assert search_admin.status_code == 200
    assert any(r["document_title"] == "Executive Compensation & M&A Brief" for r in search_admin.json()["results"])
