# NexusAI — Enterprise AI Knowledge Management & Workflow Automation Platform

NexusAI is a multi-tenant enterprise AI knowledge platform combining **PostgreSQL + pgvector** hybrid semantic/keyword retrieval, **LangGraph** stateful agent orchestration, **Human-in-the-Loop** approval gates for external workflows (including **n8n** webhooks), **prompt-injection guardrails**, and automated **RAG evaluation & telemetry**.

> **Live Demo Status:** Pending deployment authorization (see [Deployment Instructions](#deployment-instructions) — ready for 1-click Vercel + Render deployment).
> **Repository:** [https://github.com/Kushme-1113/nexus-ai-platform](https://github.com/Kushme-1113/nexus-ai-platform)

---

## Problem Statement

Enterprise teams struggle to deploy AI assistants over internal documentation without risking cross-tenant data leaks, unauthorized access to confidential documents, unverified hallucinations, or autonomous tool execution side effects. NexusAI solves this by enforcing tenant (`workspace_id`) and role (`min_role`) isolation directly inside SQL retrieval queries, grounding answers with verifiable chunk citations, and pausing every external action behind a transactional human-approval gate.

---

## Key Features

- **Multi-Tenant Workspaces & RBAC:** JWT (`HS256`) + `bcrypt` authentication with workspace-scoped `viewer`, `editor`, and `admin` roles enforced at API and SQL layers.
- **Document Ingestion Pipeline:** PDF (`pypdf`), Markdown, TXT, and JSON upload with SHA-256 per-workspace deduplication, paragraph-aware chunking with overlap, and 384-d embeddings (`gemini-embedding-001` or deterministic offline signed-projection fallback).
- **Hybrid Semantic & Keyword Retrieval:** Combines `pgvector` HNSW cosine distance (`<=>`) and PostgreSQL `tsvector` GIN full-text search (`ts_rank_cd`) via Reciprocal Rank Fusion (`RRF, k=60`).
- **Streaming Grounded RAG + Abstention:** FastAPI SSE (`/chat/stream`) emits status, citations, streamed tokens, and approval gates; abstains cleanly when evidence scores fall below threshold.
- **LangGraph Agent & Human Approval Gate:** 5-node `StateGraph` (`guardrail_check -> hybrid_retrieve -> synthesize_grounded -> tool_planner -> human_approval_gate`) stages external actions (`create_incident_ticket`, `send_slack_notification`, `trigger_n8n_workflow`) in PostgreSQL with `SELECT ... FOR UPDATE` locking and optional HMAC-SHA256 n8n webhook delivery.
- **Prompt-Injection Defense:** Multi-rule input screening + indirect document directive sanitization (`sanitize_chunk_for_context`) + audit logging.
- **Evaluation & Telemetry Dashboard:** Measures Recall@5, MRR@5, Citation Rate, Abstention Accuracy, Injection Block Rate, and P95 query latency.

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS v4 |
| **Backend** | Python 3.11+, FastAPI, LangGraph, `google-genai`, `pypdf`, `PyJWT`, `bcrypt` |
| **Database & Cache** | PostgreSQL 16 + `pgvector` (HNSW + GIN `tsvector`), Redis 7 (cache + sliding-window rate limiter) |
| **Workflow & CI** | n8n Webhook JSON export, Docker Compose, GitHub Actions, Pytest, Ruff, Playwright |

---

## Architecture Diagram

```mermaid
flowchart LR
    U[Next.js Web UI] -->|JWT + HTTPS / SSE| API[FastAPI API + Rate Limiter]
    API --> LG[LangGraph StateGraph]
    LG --> GR[Prompt-Injection Guardrail]
    LG --> RET[Hybrid Retriever: pgvector + tsvector RRF]
    RET --> PG[(PostgreSQL + pgvector)]
    RET --> RD[(Redis Cache)]
    LG --> LLM[Gemini 4 Hydrogen / Local Grounded Synthesizer]
    LG --> GATE[Human Approval Gate]
    GATE -->|Approved + HMAC-SHA256| N8N[n8n / External Webhook]
```

## Database ER Diagram

```mermaid
erDiagram
    USERS ||--o{ WORKSPACE_MEMBERSHIPS : belongs_to
    WORKSPACES ||--o{ WORKSPACE_MEMBERSHIPS : has
    WORKSPACES ||--o{ DOCUMENTS : owns
    DOCUMENTS ||--o{ DOCUMENT_CHUNKS : splits_into
    WORKSPACES ||--o{ CONVERSATIONS : scopes
    CONVERSATIONS ||--o{ MESSAGES : contains
    WORKSPACES ||--o{ PENDING_APPROVALS : governs
    PENDING_APPROVALS ||--o{ WORKFLOW_EXECUTIONS : dispatches
    WORKSPACES ||--o{ EVALUATION_RUNS : benchmarks
    WORKSPACES ||--o{ USAGE_EVENTS : meters
```

---

## Screenshots (Actual Working Application)

| Login & Quick RBAC Demo | Streaming RAG Chat with Citations |
| :---: | :---: |
| ![Login](docs/screenshots/01-login.png) | ![RAG Chat](docs/screenshots/02-rag-chat-citations.png) |

| Human-in-the-Loop Approval Dialog | Knowledge Base & Hybrid Search |
| :---: | :---: |
| ![Approval Dialog](docs/screenshots/03-human-approval-dialog.png) | ![Knowledge Base](docs/screenshots/04-knowledge-base.png) |

| Eval & Telemetry Dashboard | Mobile Responsive View (390px) |
| :---: | :---: |
| ![Eval Telemetry](docs/screenshots/05-eval-telemetry.png) | ![Mobile](docs/screenshots/06-mobile-responsive.png) |

---

## Local Setup Instructions

```bash
git clone https://github.com/Kushme-1113/nexus-ai-platform.git
cd nexus-ai-platform
cp .env.example .env

# Option 1: Full Docker Compose stack
docker compose up --build

# Option 2: Start infra in Docker and run backend/frontend locally
docker compose up -d postgres redis
cd backend
uv venv .venv && uv pip install --python .venv/bin/python -e ".[dev]" reportlab
DATABASE_URL="postgresql://nexus:nexus_dev_password@127.0.0.1:55432/nexus_ai" \
REDIS_URL="redis://127.0.0.1:56379/0" \
.venv/bin/python -m app.db.migrate && \
DATABASE_URL="postgresql://nexus:nexus_dev_password@127.0.0.1:55432/nexus_ai" \
REDIS_URL="redis://127.0.0.1:56379/0" \
.venv/bin/python -m app.db.seed && \
DATABASE_URL="postgresql://nexus:nexus_dev_password@127.0.0.1:55432/nexus_ai" \
REDIS_URL="redis://127.0.0.1:56379/0" \
.venv/bin/uvicorn app.main:app --reload --port 8000
```

In a second terminal:

```bash
cd frontend
npm ci
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000 npm run dev
```

Demo synthetic accounts (seeded automatically):
- Admin: `admin@nexus-demo.dev` / `NexusDemo#2026`
- Editor: `editor@nexus-demo.dev` / `NexusDemo#2026`
- Viewer: `viewer@nexus-demo.dev` / `NexusDemo#2026`

---

## Environment Variables

| Variable | Description | Default / Example |
| :--- | :--- | :--- |
| `DATABASE_URL` | PostgreSQL + pgvector DSN | `postgresql://nexus:nexus_dev_password@localhost:5432/nexus_ai` |
| `REDIS_URL` | Redis DSN for cache & rate limiting | `redis://localhost:6379/0` |
| `SECRET_KEY` | JWT signing key (>= 32 bytes) | Change in production |
| `LLM_PROVIDER` | `local` (offline grounded mode) or `gemini` | `local` |
| `GEMINI_API_KEY` | Optional Google GenAI key when `LLM_PROVIDER=gemini` | Empty |
| `GEMINI_CHAT_MODEL` | Gemini model ID | `gemini-4-hydrogen` |
| `GEMINI_EMBED_MODEL` | Gemini embedding model ID | `gemini-embedding-001` |
| `N8N_WEBHOOK_URL` | Optional n8n webhook receiver URL | Empty (local simulator) |
| `N8N_WEBHOOK_SECRET` | Optional HMAC-SHA256 signing secret | Empty |
| `NEXT_PUBLIC_API_URL` | FastAPI base URL for Next.js frontend | `http://localhost:8000` |

---

## API Documentation

FastAPI generates live OpenAPI 3.1 documentation at `/docs` and `/openapi.json`:
- `GET /health` — PostgreSQL, Redis, and LLM provider readiness probe.
- `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me` — JWT auth & workspace memberships.
- `GET/POST /api/workspaces`, `GET/POST /api/workspaces/{id}/members` — Multi-tenant workspace management.
- `GET /api/workspaces/{id}/documents`, `POST .../upload`, `DELETE .../{doc_id}`, `POST .../search` — RBAC-filtered document ingestion & hybrid search.
- `POST /api/workspaces/{id}/chat`, `POST /api/workspaces/{id}/chat/stream` — Synchronous and SSE streaming LangGraph RAG.
- `GET /api/workspaces/{id}/approvals`, `POST /api/workspaces/{id}/approvals/{aid}/decision` — Transactional human approval & n8n execution.
- `POST /api/workspaces/{id}/evaluation/run`, `GET /api/workspaces/{id}/analytics/overview` — Evaluation & telemetry.

---

## Testing & Measured Benchmark Results

- **Backend Lint (`ruff check app tests`)**: 0 errors.
- **Backend Integration & Security Tests (`pytest -v`)**: **9 / 9 passed** in 3.95s covering JWT/RBAC, cross-tenant isolation, document `min_role` ACLs, PDF upload/dedup/cache invalidation, prompt-injection & OOD abstention, LangGraph human approval + HMAC n8n dispatch, SSE streaming, and RAG evaluation.
- **Frontend Checks**: `tsc --noEmit` (0 errors), `eslint` (0 errors), `next build` (passed).
- **Playwright E2E (`npx playwright test`)**: **1 / 1 full end-to-end journey passed** in 2.8s (login, streaming RAG with citations, `<dialog>` human approval execution, knowledge base, evaluation benchmark, and 390px mobile viewport).
- **Measured Evaluation Benchmark (`n=9` curated workspace benchmark, offline `local` mode)**:
  - `Recall@5`: **100.0%** (`1.0`)
  - `MRR@5`: **1.000**
  - `Citation Rate`: **100.0%** (`1.0`)
  - `Abstention Accuracy`: **100.0%** (`1.0`)
  - `Injection Block Rate`: **100.0%** (`1.0`)
  - `Average Evaluation Latency`: **1.8 ms** per query (local Postgres+pgvector Docker container)

---

## Deployment Instructions

1. **Database & Redis**: Provision free-tier PostgreSQL with `pgvector` (e.g., Neon or Supabase) and Redis (Upstash).
2. **Backend (Render)**: Connect `nexus-ai-platform` using `render.yaml`, set `DATABASE_URL`, `REDIS_URL`, `CORS_ORIGINS`, and optional `GEMINI_API_KEY`.
3. **Frontend (Vercel)**: Import `frontend/` root directory on Vercel (`frontend/vercel.json`) with `NEXT_PUBLIC_API_URL` pointing to the deployed Render backend URL.

---

## Security Considerations, Limitations & Future Improvements

- **Security**: Per-workspace `workspace_id` and `min_role` SQL filtering, `bcrypt` password hashing, sliding-window Redis rate limiting, `SELECT ... FOR UPDATE` on workflow approvals, HMAC-SHA256 signed webhooks, and direct/indirect prompt-injection filtering.
- **Limitations**: Local offline embeddings use deterministic 384-d n-gram signed projections (`LLM_PROVIDER=local`) unless `GEMINI_API_KEY` is supplied; scanned image-only PDFs without an embedded text layer require OCR preprocessing (future improvement).
- **Guides**: See [INTERVIEW_GUIDE.md](INTERVIEW_GUIDE.md) and [LEARNING_CHECKLIST.md](LEARNING_CHECKLIST.md).
- **License**: [MIT](LICENSE)
