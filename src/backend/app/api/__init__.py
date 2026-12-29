"""API route assembly without cross-runtime import side effects.

The standalone RAG service imports ``app.api.rag`` and ``app.api.brief`` from
the shared backend package. Keeping gateway route imports inside
``build_router`` prevents that narrow runtime from loading document generators
and their unrelated dependencies during startup.
"""

from fastapi import APIRouter


def build_router() -> APIRouter:
    """Build the complete gateway API router on explicit gateway startup."""
    from app.api.ai_governance import router as ai_governance_router
    from app.api.assumptions import router as assumptions_router
    from app.api.auth import router as auth_router
    from app.api.bim_lapin import router as bim_lapin_router
    from app.api.brief import router as brief_router
    from app.api.canvas import router as canvas_router
    from app.api.catalog import router as catalog_router
    from app.api.conversations import router as conversations_router
    from app.api.design_runs import router as design_runs_router
    from app.api.elements import router as elements_router
    from app.api.exports import router as exports_router
    from app.api.floors import router as floors_router
    from app.api.internal_jobs import router as internal_jobs_router
    from app.api.me import router as me_router
    from app.api.professional_inputs import router as professional_inputs_router
    from app.api.project_surface import router as project_surface_router
    from app.api.projects import router as projects_router
    from app.api.rag import router as rag_router
    from app.api.rooms import router as rooms_router
    from app.api.sessions import router as sessions_router
    from app.api.sign_offs import router as sign_offs_router
    from app.api.specs import router as specs_router
    from app.api.totp import router as totp_router
    from app.api.validation import router as validation_router

    router = APIRouter()

    @router.get("/ping", tags=["System"])
    async def ping() -> dict[str, str]:
        """Return a lightweight gateway connectivity response."""
        return {"message": "pong"}

    router.include_router(projects_router)
    router.include_router(floors_router)
    router.include_router(rooms_router)
    router.include_router(elements_router)
    router.include_router(specs_router)
    router.include_router(professional_inputs_router)
    router.include_router(assumptions_router)
    router.include_router(sign_offs_router)
    router.include_router(catalog_router)
    router.include_router(conversations_router)
    router.include_router(me_router)
    router.include_router(project_surface_router)
    router.include_router(ai_governance_router)
    router.include_router(rag_router)
    router.include_router(brief_router)
    router.include_router(auth_router)
    router.include_router(sessions_router)
    router.include_router(totp_router)
    router.include_router(design_runs_router)
    router.include_router(canvas_router)
    router.include_router(exports_router)
    router.include_router(internal_jobs_router)
    router.include_router(bim_lapin_router)
    router.include_router(validation_router)
    from app.core.config import settings

    if settings.MCP_READ_ONLY_ENABLED:
        from app.api.read_only_mcp import router as read_only_mcp_router

        router.include_router(read_only_mcp_router)
    return router


__all__ = ["build_router"]
