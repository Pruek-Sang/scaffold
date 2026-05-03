"""
SCAFFOLD Backend — FastAPI Application Server
Production-grade API with Clean Architecture

Philosophy:
- Separation of Concerns: routes → services → repositories
- Dependency Injection: FastAPI's Depends()
- Type Safety: Pydantic models with strict typing
- Observability: Structured logging, Prometheus metrics, OpenTelemetry tracing
"""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from app.core.config import settings
from app.api import router as api_router
from app.api.health import router as health_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Application lifespan: initialise resources on startup, tear down on shutdown."""
    from app.core.database import init_db, close_db

    # ── Startup ─────────────────────────────────────────────────────────
    async with init_db():
        yield

    # ── Shutdown ────────────────────────────────────────────────────────
    await close_db()


def create_application() -> FastAPI:
    """Factory function: creates and configures the FastAPI application."""
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="SCAFFOLD Backend — World-Class API Server",
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url="/redoc" if settings.DEBUG else None,
        openapi_url="/openapi.json" if settings.DEBUG else None,
        lifespan=lifespan,
    )

    # === Security Middleware ===
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
        allow_headers=["*"],
    )
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=settings.ALLOWED_HOSTS,
    )

    # === Include API Routes ===
    app.include_router(api_router, prefix="/api/v1")

    # === Health Check Endpoints (K8s Probes) ===
    # /health        → Liveness  (is process alive?)
    # /health/ready  → Readiness (are dependencies reachable?)
    # /health/startup → Startup  (is initialization complete?)
    app.include_router(health_router)

    return app


app = create_application()

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
        log_level=settings.LOG_LEVEL.lower(),
    )
