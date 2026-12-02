
import pytest
from fastapi.testclient import TestClient

from app.core.db import close_pool, get_db_conn
from app.core.redis_client import reset_cache_for_tests
from app.db.migrate import run_migrations
from app.db.seed import seed_demo_data
from app.main import app


@pytest.fixture(scope="session", autouse=True)
def setup_database():
    run_migrations()
    seed_demo_data()
    yield
    close_pool()


@pytest.fixture(autouse=True)
def clear_cache():
    reset_cache_for_tests()


@pytest.fixture(scope="session")
def client() -> TestClient:
    with TestClient(app) as tc:
        yield tc


@pytest.fixture(scope="session")
def workspace_ids() -> dict[str, str]:
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT slug, id FROM workspaces")
            return {row["slug"]: str(row["id"]) for row in cur.fetchall()}


def auth_headers(client: TestClient, email: str, password: str = "NexusDemo#2026") -> dict[str, str]:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
