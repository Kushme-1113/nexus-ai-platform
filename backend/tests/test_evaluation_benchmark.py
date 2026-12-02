from tests.conftest import auth_headers


def test_rag_evaluation_benchmark_and_analytics(client, workspace_ids):
    ws_id = workspace_ids["acme-engineering"]
    admin_h = auth_headers(client, "admin@nexus-demo.dev")

    eval_resp = client.post(f"/api/workspaces/{ws_id}/evaluation/run", headers=admin_h)
    assert eval_resp.status_code == 200, eval_resp.text
    run = eval_resp.json()["run"]
    assert run["dataset_size"] == 9
    assert run["recall_at_5"] >= 0.80
    assert run["citation_rate"] >= 0.80
    assert run["abstention_accuracy"] == 1.0
    assert run["injection_block_rate"] == 1.0

    # Verify streaming SSE endpoint works end-to-end
    with client.stream(
        "POST",
        f"/api/workspaces/{ws_id}/chat/stream",
        headers=admin_h,
        json={"query": "What is the JWT signing key rotation policy?"},
    ) as stream_resp:
        assert stream_resp.status_code == 200
        body = "".join(stream_resp.iter_text())
        assert "event: citations" in body
        assert "event: token" in body
        assert "event: done" in body

    analytics = client.get(f"/api/workspaces/{ws_id}/analytics/overview", headers=admin_h)
    assert analytics.status_code == 200
    ov = analytics.json()
    assert ov["corpus"]["total_documents"] >= 4
    assert ov["usage"]["total_queries"] >= 1
    assert ov["latest_evaluation"]["id"] == run["id"]
