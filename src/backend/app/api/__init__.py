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
from app.api.assumptions import router as assumptions_router
from app.api.sign_offs import router as sign_offs_router
from app.api.me import router as me_router
from app.api.project_surface import router as project_surface_router
from app.api.auth import router as auth_router
from app.api.sessions import router as sessions_router
from app.api.totp import router as totp_router
from app.api.validation import router as validation_router
from app.api.ai_governance import router as ai_governance_router
from app.api.design_runs import router as design_runs_router
from app.api.canvas import router as canvas_router
from app.api.exports import router as exports_router
from app.api.rag import router as rag_router
from app.api.brief import router as brief_router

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
router.include_router(assumptions_router)
router.include_router(sign_offs_router)
router.include_router(catalog_router)
router.include_router(conversations_router)
router.include_router(me_router)
router.include_router(project_surface_router)
router.include_router(ai_governance_router)
router.include_router(rag_router)
router.include_router(brief_router)

# ── Auth routers ─────────────────────────────────────────────────────
router.include_router(auth_router)
router.include_router(sessions_router)
router.include_router(totp_router)

# ── Design Runs router ───────────────────────────────────────────────
router.include_router(design_runs_router)

# ── Canvas router ────────────────────────────────────────────────────
router.include_router(canvas_router)

# ── Exports router ───────────────────────────────────────────────────
router.include_router(exports_router)

# ── Validation router ────────────────────────────────────────────────
router.include_router(validation_router)
