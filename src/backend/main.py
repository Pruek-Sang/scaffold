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
from fastapi.exceptions import RequestValidationError
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import settings
from app.api import build_router
from app.api.health import router as health_router
from app.errors.handlers import (
    http_exception_handler,
    pool_timeout_handler,
    validation_exception_handler,
)
from app.middleware.rate_limit import limiter, rate_limit_exceeded_handler


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Application lifespan: initialise resources on startup, tear down on shutdown."""
    from app.core.database import init_db, close_db
    from app.core.service_auth import check_gateway, check_job_runner

    check_gateway()
    check_job_runner()

    # ── Structured logging setup ────────────────────────────────────────
    import structlog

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

    # ── Event subscriptions ─────────────────────────────────────────────
    from app.services.events import (
        EventBus,
        OBJECT_CREATED,
        OBJECT_DELETED,
        OBJECT_UPDATED,
        SPEC_UPDATED,
    )
    from app.services.validation.handlers import (
        handle_object_changed,
        handle_spec_updated,
    )

    EventBus.subscribe(SPEC_UPDATED, handle_spec_updated)
    EventBus.subscribe(OBJECT_CREATED, handle_object_changed)
    EventBus.subscribe(OBJECT_UPDATED, handle_object_changed)
    EventBus.subscribe(OBJECT_DELETED, handle_object_changed)

    # ── Startup ─────────────────────────────────────────────────────────
    from app.services.document_jobs import recover_at_startup, stop_recovery

    async with init_db():
        recover_at_startup()
        yield
        await stop_recovery()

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

    # === Rate Limiting (slowapi — Redis-backed with in-memory fallback) ===
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)  # type: ignore[arg-type]
    app.add_middleware(SlowAPIMiddleware)

    # === Security Middleware ===
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition", "Content-Length", "Retry-After"],
    )
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=settings.ALLOWED_HOSTS,
    )

    from app.services.document_jobs import RecoverOnTraffic

    app.add_middleware(RecoverOnTraffic)

    # === Prometheus Metrics ===
    if settings.PROMETHEUS_ENABLED:
        from app.middleware.prometheus import setup_metrics

        setup_metrics(app)

    # === Include API Routes ===
    app.include_router(build_router(), prefix="/api/v1")

    # === Structured Error Handling ===
    # Handlers wrap standard errors with canonical error codes for
    # consistent machine-readable API responses.
    app.add_exception_handler(
        StarletteHTTPException,
        http_exception_handler,  # type: ignore[arg-type]
    )
    app.add_exception_handler(
        RequestValidationError,
        validation_exception_handler,  # type: ignore[arg-type]
    )
    app.add_exception_handler(
        PoolTimeoutError,
        pool_timeout_handler,  # type: ignore[arg-type]
    )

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
