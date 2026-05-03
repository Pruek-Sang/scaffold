"""
Health Check Endpoint — Real Connectivity Check
Verifies DB + Redis + VectorDB are reachable before reporting "healthy"

Kubernetes uses this for liveness/readiness probes.
If this returns 503, K8s will stop routing traffic and restart the pod.
"""
import logging
from time import monotonic

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import text

logger = logging.getLogger("scaffold.health")

router = APIRouter(tags=["System"])


# =============================================================================
# Dependency checkers
# =============================================================================

async def check_database() -> dict:
    """Check PostgreSQL connectivity with a lightweight query (shared engine).

    Uses the singleton engine from ``app.core.database`` instead of creating
    a fresh engine per health check — this is more resource-efficient and
    avoids leaking connection pools on repeated calls.
    """
    try:
        from app.core.database import get_engine

        engine = get_engine()
        start = monotonic()
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        elapsed_ms = round((monotonic() - start) * 1000, 1)

        return {"status": "ok", "latency_ms": elapsed_ms}
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        return {"status": "error", "error": str(e)[:200]}


async def check_redis() -> dict:
    """Check Redis connectivity with PING command."""
    try:
        from app.core.config import settings
        import redis.asyncio as aioredis

        client = aioredis.from_url(settings.REDIS_URL, socket_timeout=2)
        await client.ping()
        await client.close()

        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Redis health check failed: {e}")
        return {"status": "error", "error": str(e)[:200]}


async def check_vector_db() -> dict:
    """Check Vector DB connectivity."""
    try:
        from app.core.config import settings
        import httpx

        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{settings.VECTOR_DB_URL}/api/v1/heartbeat")
            if resp.status_code == 200:
                return {"status": "ok"}
            return {"status": "error", "error": f"HTTP {resp.status_code}"}
    except Exception as e:
        logger.warning(f"VectorDB health check failed (non-critical): {e}")
        return {"status": "unavailable", "error": str(e)[:200]}


# =============================================================================
# Routes
# =============================================================================

@router.get("/health", summary="Basic health check (K8s liveness probe)")
async def health_liveness():
    """
    Lightweight liveness probe — just confirms the process is alive.
    Kubernetes calls this every 10s. Keep it fast (<100ms).
    """
    return {"status": "alive"}


@router.get("/health/ready", summary="Readiness check (K8s readiness probe)")
async def health_readiness():
    """
    Full readiness probe — checks ALL dependencies.
    Kubernetes stops routing traffic if this fails.

    Returns 200 if all critical dependencies are healthy.
    Returns 503 if any critical dependency is down.
    """
    checks = {
        "database": await check_database(),
        "redis": await check_redis(),
        "vector_db": await check_vector_db(),
    }

    # Determine overall health
    # NOTE: Redis deferred (TD-003) — only database is critical for now.
    #       Redis and VectorDB are checked but won't block readiness.
    critical_checks = ["database"]
    all_critical_ok = all(
        checks[svc]["status"] == "ok" for svc in critical_checks
    )

    status_code = 200 if all_critical_ok else 503

    response_data = {
        "status": "healthy" if all_critical_ok else "degraded",
        "timestamp": None,  # Set by middleware
        "checks": checks,
    }

    if not all_critical_ok:
        failed = [svc for svc in critical_checks if checks[svc]["status"] != "ok"]
        response_data["detail"] = f"Unhealthy dependencies: {', '.join(failed)}"
        return JSONResponse(status_code=status_code, content=response_data)

    return response_data


@router.get("/health/startup", summary="Startup check (K8s startup probe)")
async def health_startup():
    """
    Startup probe — called during container initialization.
    Returns 200 only when the application is fully initialized.
    """
    # Check only critical dependency (database)
    db_check = await check_database()

    if db_check["status"] == "ok":
        return {
            "status": "started",
            "checks": {"database": db_check},
        }
    else:
        raise HTTPException(
            status_code=503,
            detail=f"Startup incomplete — database not ready: {db_check.get('error')}"
        )
