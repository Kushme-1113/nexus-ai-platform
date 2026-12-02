import io

from reportlab.pdfgen import canvas

from tests.conftest import auth_headers


def _build_pdf_bytes(text_lines: list[str]) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    y = 750
    for line in text_lines:
        c.drawString(72, y, line)
        y -= 20
    c.save()
    return buf.getvalue()


def test_pdf_upload_dedup_search_and_delete(client, workspace_ids):
    ws_id = workspace_ids["acme-engineering"]
    editor_h = auth_headers(client, "editor@nexus-demo.dev")

    pdf_bytes = _build_pdf_bytes(
        [
            "Kubernetes PodDisruptionBudget Policy 2026.",
            "Every production stateful service requires minAvailable set to 2 replicas.",
            "Canary rollouts automatically pause if error rate exceeds 1.5 percent.",
        ]
    )

    upload1 = client.post(
        f"/api/workspaces/{ws_id}/documents/upload",
        headers=editor_h,
        files={"file": ("k8s-pdb-policy.pdf", pdf_bytes, "application/pdf")},
        data={"title": "Kubernetes PDB Policy", "min_role": "viewer"},
    )
    assert upload1.status_code == 201, upload1.text
    doc = upload1.json()["document"]
    assert doc["deduplicated"] is False
    assert doc["chunk_count"] >= 1
    doc_id = doc["id"]

    # Re-uploading identical content deduplicates cleanly
    upload2 = client.post(
        f"/api/workspaces/{ws_id}/documents/upload",
        headers=editor_h,
        files={"file": ("k8s-pdb-policy-copy.pdf", pdf_bytes, "application/pdf")},
        data={"title": "Kubernetes PDB Copy", "min_role": "viewer"},
    )
    assert upload2.status_code == 201
    assert upload2.json()["document"]["deduplicated"] is True

    # Hybrid search finds the newly uploaded PDF content
    search = client.post(
        f"/api/workspaces/{ws_id}/documents/search",
        headers=editor_h,
        json={"query": "PodDisruptionBudget minAvailable replicas canary error rate", "top_k": 5},
    )
    assert search.status_code == 200
    assert any(r["document_id"] == doc_id for r in search.json()["results"])

    # Deleting removes it and clears cached search results
    delete_resp = client.delete(f"/api/workspaces/{ws_id}/documents/{doc_id}", headers=editor_h)
    assert delete_resp.status_code == 200

    search_after = client.post(
        f"/api/workspaces/{ws_id}/documents/search",
        headers=editor_h,
        json={"query": "PodDisruptionBudget minAvailable replicas canary error rate", "top_k": 5},
    )
    assert all(r["document_id"] != doc_id for r in search_after.json()["results"])
