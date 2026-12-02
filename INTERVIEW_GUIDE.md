# NexusAI — Engineering & System Design Interview Guide

This guide explains the internal architecture, database schema, request lifecycle, retrieval algorithms, security controls, trade-offs, and 26 technical interview questions with structured answers based directly on the `nexus-ai-platform` implementation.

---

## 1. Architecture & Request Lifecycle

### Core Modules
- **API & Auth Layer (`backend/app/api/routes/`, `backend/app/api/deps.py`)**: FastAPI routers protected by `get_current_user` (JWT HS256 verification) and `require_workspace_role(min_role)` (RBAC + multi-tenant membership enforcement).
- **Document Pipeline (`backend/app/services/document_service.py`)**: Extracts text from `.pdf` (`pypdf`), `.md`, `.txt`, and `.json`, deduplicates per workspace via SHA-256 `content_hash`, splits into overlapping paragraph-aware chunks (`chunk_size=650`, `overlap=100`), generates 384-d embeddings, and writes into PostgreSQL + `pgvector`.
- **Hybrid Retrieval (`backend/app/services/retrieval_service.py`)**: Runs dense cosine search (`embedding <=> query_vec`) and sparse full-text search (`tsvector` + `websearch_to_tsquery` + `ts_rank_cd`), fuses candidates via Reciprocal Rank Fusion (`k=60`), and reranks with lexical overlap.
- **LangGraph Agent (`backend/app/services/agent_service.py`)**: Compiles a 5-node `StateGraph`:
  1. `guardrail_check`: Blocks direct prompt-injection, delimiter smuggling, cross-tenant SQL probes, and length abuse.
  2. `hybrid_retrieve`: Queries tenant-isolated and role-filtered chunks (`workspace_id = %s AND min_role = ANY(%s)`).
  3. `synthesize_grounded`: Uses `google-genai` (`gemini-4-hydrogen`) when configured or deterministic extractive synthesis offline, enforcing `[C1]`..`[Ck]` citations and abstaining on low-evidence queries.
  4. `tool_planner`: Detects external action intents (`create_incident_ticket`, `send_slack_notification`, `trigger_n8n_workflow`) and blocks `viewer` role.
  5. `human_approval_gate`: Persists a `pending_approvals` row and halts external execution until explicit human confirmation.
- **Workflow Execution (`backend/app/services/workflow_service.py`)**: Uses `SELECT ... FOR UPDATE` inside a PostgreSQL transaction to prevent double-execution races, signs outbound n8n webhooks with HMAC-SHA256 (`X-Nexus-Signature`), and logs every decision to `audit_logs`.

### Streaming Request Lifecycle (`POST /api/workspaces/{id}/chat/stream`)
1. Client sends JWT + `query` + optional `conversation_id`.
2. Sliding-window Redis rate limiter (`rl:chat_stream:<ip>`) checks quota (`40 req / 60s`).
3. `require_workspace_role("viewer")` verifies membership in `workspace_memberships`.
4. LangGraph executes guardrail -> hybrid retrieval -> synthesis -> tool planning -> optional approval staging.
5. FastAPI emits SSE frames (`status`, `citations`, `token`, `approval_required`, `done`).
6. Frontend renders streamed tokens, clickable citation cards, LangGraph node trace pills, and opens the native `<dialog>` confirmation modal if `approval_required` arrives.

---

## 2. Database Design & Trade-Offs

- **Single `pgvector` Database vs. Separate Vector Store (Pinecone/Qdrant)**:
  - *Choice*: PostgreSQL + `pgvector` (`HNSW` index + `tsvector` GIN index) in one ACID database.
  - *Why*: Eliminates dual-write consistency bugs when documents are deleted or ACL roles change. Tenant (`workspace_id`) and RBAC (`min_role`) predicates execute atomically inside the exact same SQL query as vector/keyword retrieval.
  - *Trade-off*: Single-node Postgres scales comfortably to millions of chunks; at 100M+ vectors, sharding by `workspace_id` or offloading to a dedicated vector cluster would become necessary.
- **384-Dimensional Embeddings (`gemini-embedding-001` with `output_dimensionality=384` + Local Signed Projection)**:
  - *Choice*: Fixed 384-d `vector(384)` column supporting both Gemini Matryoshka embeddings and deterministic offline signed projection.
  - *Why*: Reduces HNSW memory footprint by 4x compared to 1536-d vectors while letting CI and offline demos run deterministically without external API keys.
- **Redis Cache + In-Memory Fallback**:
  - *Choice*: Workspace-prefixed retrieval cache (`retrieval:<workspace_id>:...`) with `delete_pattern` invalidation on document ingest/delete, plus automatic fallback to process-local memory if Redis is unreachable.
  - *Trade-off*: In-memory fallback preserves availability in single-instance demos, though multi-replica production deployments require shared Redis for consistent rate limiting and invalidation.

---

## 3. 26 Technical Interview Questions & Answers

1. **Q: How does NexusAI prevent cross-tenant data leakage in RAG?**
   A: Every table carries a non-null `workspace_id`, all routes extract `workspace_id` and validate active membership in `workspace_memberships` via `require_workspace_role`, and `hybrid_search` applies `WHERE dc.workspace_id = %s` at the SQL layer before vector/keyword ranking.
2. **Q: Why filter `min_role` inside the SQL query instead of post-filtering retrieved top-K chunks?**
   A: Post-filtering can leave fewer than `K` results or zero results when top matches belong to `admin`-only documents, and risks accidental leakage if a bug skips the filter. Filtering in SQL guarantees both correctness and full `top_k` recall over authorized documents.
3. **Q: How does Reciprocal Rank Fusion (RRF) combine dense and sparse search?**
   A: Dense cosine scores and PostgreSQL `ts_rank_cd` scores are on incomparable scales. RRF converts each list to ordinal ranks and sums `1 / (60 + rank)`, rewarding chunks that rank well in either or both modalities without fragile score calibration.
4. **Q: Why use `k=60` in RRF?**
   A: `k=60` dampens extreme rank-1 dominance while still prioritizing top-5 candidates from both semantic and exact-keyword retrievers.
5. **Q: What happens when a user queries an exact error code or acronym like `SEV1` or `HS256`?**
   A: Pure embedding search can miss exact tokens; the `tsvector` GIN index retrieves exact token matches and boosts them through RRF + lexical overlap reranking.
6. **Q: How does NexusAI prevent stale search results after a document is deleted?**
   A: `delete_document` and `ingest_document` call `cache_client.delete_pattern(f"retrieval:{workspace_id}:")` immediately after the PostgreSQL commit.
7. **Q: How do you prevent race conditions if two editors click "Approve" on the same workflow simultaneously?**
   A: `decide_and_execute_approval` wraps the check-and-update in a transaction using `SELECT ... FROM pending_approvals WHERE id = %s AND workspace_id = %s FOR UPDATE`, ensuring only the first transaction observes `status = 'pending'`.
8. **Q: Why require human approval before executing n8n webhooks or creating tickets?**
   A: Prompt injection or LLM hallucination can cause unintended side effects in external systems. Staging a `pending_approvals` record decouples AI reasoning from irreversible mutations.
9. **Q: How do you authenticate outbound webhook calls to n8n?**
   A: When `N8N_WEBHOOK_SECRET` is configured, the payload is serialized deterministically (`sort_keys=True`) and signed with HMAC-SHA256 in the `X-Nexus-Signature` header so n8n can verify authenticity.
10. **Q: How does your prompt-injection defense handle both direct and indirect attacks?**
    A: Direct queries are screened by `detect_prompt_injection` before retrieval; retrieved document chunks pass through `sanitize_chunk_for_context` to strip imperative override lines before entering the synthesis prompt.
11. **Q: Why does the agent abstain on out-of-domain questions instead of answering from model weights?**
    A: Enterprise assistants must prioritize faithfulness over fluency. When `lexical_overlap`, `vector_score`, and `combined_score` fall below thresholds, the synthesizer returns an explicit abstention with zero citations.
12. **Q: Explain the difference between `HNSW` and `IVFFlat` in `pgvector`.**
    A: `HNSW` builds a hierarchical navigable small-world graph with higher recall and no training step required on empty tables, at the cost of higher memory; `IVFFlat` requires k-means list training on populated data.
13. **Q: How does SHA-256 document deduplication work?**
    A: After extracting text, `ingest_document` computes `sha256(raw_text)` and enforces `UNIQUE (workspace_id, content_hash)` so re-uploading an identical file in the same workspace is idempotent without blocking another tenant from uploading the same standard policy.
14. **Q: Why use Server-Sent Events (SSE) instead of WebSockets for AI chat streaming?**
    A: AI token generation is unidirectional server-to-client per HTTP request. SSE works cleanly over standard HTTP/2, requires no persistent connection upgrade state for chat, and naturally pairs with `StreamingResponse`.
15. **Q: How is sliding-window rate limiting implemented in Redis?**
    A: Using a sorted set (`ZREMRANGEBYSCORE`, `ZCARD`, `ZADD`, `EXPIRE`) inside a Redis pipeline keyed by bucket and client IP, avoiding fixed-window boundary burst spikes.
16. **Q: What happens in your platform if Redis temporarily goes down?**
    A: `ResilientCache` catches connection errors and transparently degrades to an in-memory TTL store and rate-limit list so the API stays available instead of crashing every request.
17. **Q: Why use `LangGraph` instead of a single monolithic prompt function?**
    A: `StateGraph` makes control flow explicit and inspectable: guardrail rejection short-circuits before DB retrieval, tool planning only runs for authorized roles, and every node appends an auditable step to `agent_trace`.
18. **Q: What metrics does the evaluation suite measure and why?**
    A: `Recall@5` and `MRR@5` measure retrieval coverage and ranking; `Citation Rate` measures grounding; `Abstention Accuracy` checks OOD refusal; `Injection Block Rate` checks security guardrail coverage.
19. **Q: Why store `citations` and `agent_trace` as `JSONB` columns on `messages`?**
    A: Each message's citations and execution trace are read together with the message timeline and vary in length; `JSONB` avoids extra join fan-out while remaining queryable in Postgres.
20. **Q: How do you protect passwords and tokens?**
    A: Passwords are hashed with `bcrypt` (salted adaptive hashing), JWTs use HS256 with bounded expiration (`120m`), and security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`) are attached via middleware.
21. **Q: Why did you choose a native `<dialog>` element (`showModal()`) for the Human Approval modal?**
    A: Native `<dialog>` provides top-layer rendering, inert background, `Esc` dismissal, focus containment, and focus return without fragile custom focus-trap libraries.
22. **Q: How do you handle large PDFs cleanly?**
    A: `extract_text_from_bytes` enforces a 10 MB payload cap, validates extractable text layers, and chunks along paragraph boundaries with overlap so context isn't severed mid-sentence.
23. **Q: How would you scale NexusAI to 100k documents per tenant?**
    A: Offload PDF extraction and embedding to an async worker queue (Celery/BullMQ/ARQ), partition `document_chunks` by `workspace_id`, and tune `ef_search` on `pgvector` HNSW indexes.
24. **Q: How would you evaluate LLM faithfulness when switching from local extractive mode to Gemini?**
    A: Run an LLM-as-judge or NLI claim-verification pass checking each sentence against its cited `[Ck]` chunk, alongside the deterministic retrieval and abstention benchmark.
25. **Q: Why does `viewer` fail with HTTP 403 on document upload and approval endpoints?**
    A: `require_workspace_role("editor")` checks `ROLE_RANK[member_role] >= ROLE_RANK["editor"]` before entering route handlers, enforcing least privilege at the API boundary.
26. **Q: What is the biggest limitation of the current local embedding fallback?**
    A: Signed n-gram random projections capture lexical and subword similarity fast and deterministically, but lack deep synonym/cross-lingual semantics compared to `gemini-embedding-001`—which is why the provider is configurable via `LLM_PROVIDER=gemini`.
