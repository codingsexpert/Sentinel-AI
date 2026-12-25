from __future__ import annotations

import time
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import (
    cameras,
    foundation,
    health,
    incidents,
    infra,
    live,
    policies_live,
    videos,
)
from app.core.auth import close_auth_client
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, correlation_id_ctx, get_logger
from app.db.incidents_repo import IncidentsRepository, InMemoryIncidentsRepository
from app.db.live_store import close_live_store_client
from app.db.operations_repo import InMemoryOperationsRepository, OperationsRepository
from app.db.repository import (
    FoundationRepository,
    InMemoryFoundationRepository,
    SupabaseFoundationRepository,
)
from app.infra.queue import close_qstash_client
from app.infra.redis_store import close_redis_client
from app.observability.langfuse_client import close_langfuse_client
from app.rag.gemini_embeddings import close_embedding_client

logger = get_logger(__name__)


def create_app(
    settings: Settings | None = None,
    foundation_repo: FoundationRepository | None = None,
    operations_repo: OperationsRepository | None = None,
    incidents_repo: IncidentsRepository | None = None,
) -> FastAPI:
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        cfg.validate_for_runtime()
        if foundation_repo is not None:
            app.state.foundation_repo = foundation_repo
        elif cfg.supabase_configured:
            app.state.foundation_repo = SupabaseFoundationRepository(cfg)
        else:
            logger.warning(
                "Supabase not configured; running with in-memory repository (dev/test only)."
            )
            app.state.foundation_repo = InMemoryFoundationRepository()
        app.state.operations_repo = (
            operations_repo if operations_repo is not None else InMemoryOperationsRepository()
        )
        app.state.incidents_repo = (
            incidents_repo if incidents_repo is not None else InMemoryIncidentsRepository()
        )
        yield
        # Cleanly release pooled HTTP connections on shutdown
        await close_auth_client()
        await close_langfuse_client()
        await close_embedding_client()
        await close_live_store_client()
        await close_redis_client()
        await close_qstash_client()
        await policies_live.close_rag_http_client()
        if hasattr(app.state.foundation_repo, "aclose"):
            await app.state.foundation_repo.aclose()

    app = FastAPI(
        title=cfg.app_name,
        version="0.1.0",
        description="Evidence-First Video Intelligence & Incident Triage API",
        docs_url=f"{cfg.api_prefix}/docs",
        openapi_url=f"{cfg.api_prefix}/openapi.json",
        lifespan=lifespan,
    )

    app.dependency_overrides[get_settings] = lambda: cfg

    app.add_middleware(GZipMiddleware, minimum_size=500)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next) -> Response:
        incoming_id = request.headers.get("X-Correlation-ID", "").strip()
        corr_id = incoming_id or str(uuid4())
        token = correlation_id_ctx.set(corr_id)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.exception(
                "Unhandled request error",
                extra={"extra_fields": {"path": request.url.path, "method": request.method}},
            )
            correlation_id_ctx.reset(token)
            return JSONResponse(
                status_code=500,
                content={"detail": "Internal server error.", "correlation_id": corr_id},
            )
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Correlation-ID"] = corr_id
        logger.info(
            "http_request",
            extra={
                "extra_fields": {
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                }
            },
        )
        correlation_id_ctx.reset(token)
        return response

    app.include_router(health.router, prefix=cfg.api_prefix)
    app.include_router(foundation.router, prefix=cfg.api_prefix)
    app.include_router(cameras.router, prefix=cfg.api_prefix)
    app.include_router(videos.router, prefix=cfg.api_prefix)
    app.include_router(incidents.router, prefix=cfg.api_prefix)
    app.include_router(live.router, prefix=cfg.api_prefix)
    app.include_router(policies_live.router, prefix=cfg.api_prefix)
    app.include_router(infra.router, prefix=cfg.api_prefix)

    return app


app = create_app()
