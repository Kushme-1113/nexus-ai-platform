import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import analytics, approvals, auth, chat, documents, evaluation, health, workspaces
from app.core.config import get_settings
from app.core.db import close_pool, get_pool
from app.core.logging import configure_logging, get_logger

settings = get_settings()
configure_logging(settings.log_level)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_pool()
    logger.info("NexusAI backend started")
    yield
    close_pool()
    logger.info("NexusAI backend stopped")


app = FastAPI(
    title="NexusAI Enterprise Knowledge & Workflow Platform",
    version="1.0.0",
    description="Multi-tenant RBAC hybrid RAG, LangGraph agent orchestration, human approval gates, and evaluation API.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    req_id = str(uuid.uuid4())[:8]
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    response.headers["X-Request-ID"] = req_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    logger.info(
        "%s %s -> %s",
        request.method,
        request.url.path,
        response.status_code,
        extra={"request_id": req_id, "duration_ms": duration_ms, "status": response.status_code},
    )
    return response


app.include_router(health.router)
app.include_router(auth.router)
app.include_router(workspaces.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(approvals.router)
app.include_router(evaluation.router)
app.include_router(analytics.router)
