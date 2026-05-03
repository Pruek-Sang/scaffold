"""
API Routes — Route Handler Layer
Thin controllers that delegate to services.

Philosophy: Routes handle HTTP concerns ONLY.
           Business logic lives in services/.
"""
from fastapi import APIRouter

from app.api.projects import router as projects_router
from app.api.floors import router as floors_router
from app.api.rooms import router as rooms_router
from app.api.elements import router as elements_router
from app.api.specs import router as specs_router
from app.api.catalog import router as catalog_router
from app.api.conversations import router as conversations_router

router = APIRouter()


@router.get("/ping", tags=["System"])
async def ping():
    """Simple ping endpoint for connectivity checks."""
    return {"message": "pong"}


# ── Include all resource routers ─────────────────────────────────────
router.include_router(projects_router)
router.include_router(floors_router)
router.include_router(rooms_router)
router.include_router(elements_router)
router.include_router(specs_router)
router.include_router(catalog_router)
router.include_router(conversations_router)
