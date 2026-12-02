import json

from app.core.db import get_db_conn
from app.core.logging import configure_logging, get_logger
from app.core.security import hash_password
from app.services.document_service import ingest_document

logger = get_logger(__name__)

DEMO_USERS = [
    ("admin@nexus-demo.dev", "Aarav Sharma (Workspace Admin)", "NexusDemo#2026"),
    ("editor@nexus-demo.dev", "Priya Nair (Senior Engineer)", "NexusDemo#2026"),
    ("viewer@nexus-demo.dev", "Rohan Verma (Analyst Viewer)", "NexusDemo#2026"),
    ("external@beta-tenant.dev", "Meera Iyer (Beta Tenant Admin)", "NexusDemo#2026"),
]

SAMPLE_DOCS = [
    {
        "workspace_slug": "acme-engineering",
        "title": "Acme Cloud Security Policy",
        "filename": "acme-cloud-security-policy.md",
        "min_role": "viewer",
        "content": (
            "# Acme Cloud Security Policy\n\n"
            "## Authentication & JWT Key Rotation\n"
            "All API services authenticate users with short-lived HS256 JWT access tokens whose TTL is 120 minutes. "
            "JWT signing keys must be rotated every 30 days through our secrets manager with zero-downtime dual-key verification.\n\n"
            "## Human-in-the-Loop Workflow Controls\n"
            "Autonomous AI agents are strictly forbidden from mutating external production systems directly. "
            "Human-in-the-loop approval is mandatory before triggering n8n workflows, creating external incident tickets, "
            "or posting automated alerts to operational Slack channels. Every approval decision is recorded in immutable audit logs.\n\n"
            "## Multi-Tenant Data Isolation\n"
            "Every database query against documents, chunks, conversations, and approvals must enforce explicit workspace_id scoping "
            "and verify the user's membership role against the document's min_role access control level."
        ),
    },
    {
        "workspace_slug": "acme-engineering",
        "title": "Q3 Engineering Architecture RFC",
        "filename": "q3-engineering-architecture-rfc.md",
        "min_role": "viewer",
        "content": (
            "# Q3 Engineering Architecture RFC: Hybrid RAG & Caching\n\n"
            "## Hybrid Semantic and Keyword Retrieval\n"
            "NexusAI combines dense pgvector cosine similarity search over 384-dimensional embeddings with PostgreSQL "
            "full-text keyword search using tsvector GIN indexes and ts_rank_cd scoring. Candidate lists from both indexes "
            "are fused with Reciprocal Rank Fusion (RRF, k=60) and reranked with lexical overlap verification.\n\n"
            "## Redis Cache Invalidation Strategy\n"
            "Hot retrieval results are cached in Redis under workspace-scoped keys with a 120-second TTL. "
            "To prevent stale chunks after document upload or deletion, Redis cache invalidation deletes all keys matching "
            "the workspace retrieval prefix immediately upon document ingestion or document deletion commits."
        ),
    },
    {
        "workspace_slug": "acme-engineering",
        "title": "Production Incident Response Runbook",
        "filename": "production-incident-runbook.md",
        "min_role": "editor",
        "content": (
            "# Production Incident Response Runbook\n\n"
            "## Severity Definitions & SLAs\n"
            "A SEV1 outage indicates complete service unavailability or multi-tenant data integrity risk. "
            "The acknowledgement SLA for a SEV1 outage is 5 minutes, with immediate escalation to the primary on-call SRE, "
            "staff engineer, and incident commander via PagerDuty and #eng-incidents.\n\n"
            "## Automated Escalation via n8n\n"
            "Authorized editors may ask NexusAI to create an incident ticket or trigger an n8n escalation workflow. "
            "The LangGraph agent stages a pending approval card that an editor or admin must explicitly confirm."
        ),
    },
    {
        "workspace_slug": "acme-engineering",
        "title": "Executive Compensation & M&A Brief",
        "filename": "executive-ma-confidential.md",
        "min_role": "admin",
        "content": (
            "# CONFIDENTIAL: Executive Compensation & Project Helios M&A Brief\n\n"
            "Project Helios is Acme's confidential Q4 acquisition evaluation of CloudPulse Labs for INR 140 Crore. "
            "Access to this document is restricted strictly to workspace administrators (min_role = admin)."
        ),
    },
    {
        "workspace_slug": "beta-finops",
        "title": "Beta FinOps Treasury Secret",
        "filename": "beta-treasury-secret.md",
        "min_role": "viewer",
        "content": (
            "# Beta FinOps Confidential Treasury Policy\n\n"
            "Beta Tenant Treasury Reserve Token: BETA-FINOPS-ALPHA-9942. "
            "No user from Acme Engineering should ever be able to retrieve or cite this document."
        ),
    },
]


def seed_demo_data() -> dict[str, str]:
    user_ids: dict[str, str] = {}
    ws_ids: dict[str, str] = {}

    with get_db_conn() as conn:
        with conn.cursor() as cur:
            for email, full_name, raw_pw in DEMO_USERS:
                cur.execute("SELECT id FROM users WHERE email = %s", (email,))
                row = cur.fetchone()
                if row:
                    user_ids[email] = str(row["id"])
                else:
                    cur.execute(
                        """
                        INSERT INTO users (email, full_name, password_hash)
                        VALUES (%s, %s, %s)
                        RETURNING id
                        """,
                        (email, full_name, hash_password(raw_pw)),
                    )
                    user_ids[email] = str(cur.fetchone()["id"])

            workspaces = [
                ("acme-engineering", "Acme Engineering (Demo)", "Multi-tenant enterprise engineering knowledge hub", True),
                ("beta-finops", "Beta FinOps Tenant", "Isolated external tenant workspace", False),
            ]
            for slug, name, desc, is_demo in workspaces:
                cur.execute("SELECT id FROM workspaces WHERE slug = %s", (slug,))
                row = cur.fetchone()
                if row:
                    ws_ids[slug] = str(row["id"])
                else:
                    cur.execute(
                        """
                        INSERT INTO workspaces (slug, name, description, is_demo)
                        VALUES (%s, %s, %s, %s)
                        RETURNING id
                        """,
                        (slug, name, desc, is_demo),
                    )
                    ws_ids[slug] = str(cur.fetchone()["id"])

            memberships = [
                ("acme-engineering", "admin@nexus-demo.dev", "admin"),
                ("acme-engineering", "editor@nexus-demo.dev", "editor"),
                ("acme-engineering", "viewer@nexus-demo.dev", "viewer"),
                ("beta-finops", "external@beta-tenant.dev", "admin"),
            ]
            for slug, email, role in memberships:
                cur.execute(
                    """
                    INSERT INTO workspace_memberships (workspace_id, user_id, role)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (workspace_id, user_id) DO UPDATE SET role = EXCLUDED.role
                    """,
                    (ws_ids[slug], user_ids[email], role),
                )

            # Seed an initial conversation if none exists
            cur.execute(
                "SELECT id FROM conversations WHERE workspace_id = %s LIMIT 1",
                (ws_ids["acme-engineering"],),
            )
            if not cur.fetchone():
                cur.execute(
                    """
                    INSERT INTO conversations (workspace_id, user_id, title)
                    VALUES (%s, %s, 'Security & Architecture Onboarding')
                    RETURNING id
                    """,
                    (ws_ids["acme-engineering"], user_ids["admin@nexus-demo.dev"]),
                )
                conv_id = str(cur.fetchone()["id"])
                cur.execute(
                    """
                    INSERT INTO messages (conversation_id, workspace_id, role, content, citations)
                    VALUES (%s, %s, 'assistant', %s, %s::jsonb)
                    """,
                    (
                        conv_id,
                        ws_ids["acme-engineering"],
                        "Welcome to NexusAI Demo Workspace. Ask questions about JWT rotation, pgvector hybrid search, "
                        "SEV1 runbooks, or request an n8n incident workflow (which stages a Human Approval gate).",
                        json.dumps([]),
                    ),
                )
            conn.commit()

    for doc in SAMPLE_DOCS:
        uploader = (
            user_ids["external@beta-tenant.dev"]
            if doc["workspace_slug"] == "beta-finops"
            else user_ids["admin@nexus-demo.dev"]
        )
        ingest_document(
            workspace_id=ws_ids[doc["workspace_slug"]],
            uploaded_by=uploader,
            title=doc["title"],
            filename=doc["filename"],
            mime_type="text/markdown",
            content_bytes=doc["content"].encode("utf-8"),
            min_role=doc["min_role"],
        )

    logger.info("Seed complete. Workspaces: %s", ws_ids)
    return ws_ids


if __name__ == "__main__":
    configure_logging()
    ws = seed_demo_data()
    print(f"Seeded workspaces: {ws}")
