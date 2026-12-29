"""
SCAFFOLD RAG Service — Standalone AI/NLP Worker
================================================
Minimal FastAPI app for RAG operations: embedding, search, brief NLP.
Connects to the same Neon database as the gateway.

Designed to run as a separate Cloud Run service (scaffold-rag) so that
heavy AI workloads (embedding, inference) scale independently from the
API gateway.

Architecture:
   - Reuses the same `app.core.config.settings` and `app.core.database`
     modules from the backend package (copied into the Docker image).
    - Mounts ONLY RAG-related routes: /api/v1/rag/* and /api/v1/brief/*.
    - User JWT authentication is inherited from the mounted route modules
      (get_current_user, require_role). User tokens are validated using
      SECRET_KEY (HS256) or PEM files (RS256), configured via env vars.
      Cloud Run service-to-service authentication is handled by Cloud Run
      IAM/proxy with Google-signed ID tokens — not JWT_SECRET.
      On any other host, RAG_AUTH_MODE=service-key makes this app check a
      signature on every request except /health (app.core.service_auth).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Lifespan: initialise database on startup, tear down on shutdown."""
    # ── Structured logging setup ────────────────────────────────────────
    import structlog
    from app.core.database import close_db, init_db
    from app.core.service_auth import check_rag

    check_rag()

    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )

    # ── Startup ─────────────────────────────────────────────────────────
    async with init_db():
        yield

    # ── Shutdown ────────────────────────────────────────────────────────
    await close_db()


def create_application() -> FastAPI:
    """Factory: creates and configures the RAG-only FastAPI application."""
    from app.core.config import settings
    from app.core.service_auth import MODE, ServiceAuthMiddleware

    app = FastAPI(
        title=f"{settings.APP_NAME} RAG Service",
        version=settings.APP_VERSION,
        description="SCAFFOLD RAG Worker — standalone AI/NLP service",
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url="/redoc" if settings.DEBUG else None,
        openapi_url="/openapi.json" if settings.DEBUG else None,
        lifespan=lifespan,
    )

    # === CORS (same origins as gateway) ===
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
        allow_headers=["*"],
    )

    # Added last, so it runs before CORS and every route.
    if settings.RAG_AUTH_MODE == MODE:
        app.add_middleware(ServiceAuthMiddleware)

    # === RAG routes (mounted under /api/v1/rag) ===
    from app.api.rag import router as rag_router

    app.include_router(rag_router, prefix="/api/v1")

    # === Brief-mode routes (mounted under /api/v1/brief) ===
    from app.api.brief import router as brief_router

    app.include_router(brief_router, prefix="/api/v1")

    # === Health check (liveness probe — Cloud Run) ===
    @app.get("/health", tags=["System"])
    async def health_liveness() -> dict:
        """Lightweight liveness probe — process alive check only.
        
        RAG is an internal service — liveness probe just needs to know
        the process is alive. No DB query needed (avoids crash if DB
        is temporarily unreachable during startup).
        """
        return {"status": "alive"}

    return app


app = create_application()
