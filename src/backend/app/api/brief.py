"""Governed brief-mode endpoint with multi-turn pipeline, RAG citations, and spec auto-generation."""

from __future__ import annotations

import uuid
import logging
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_role
from app.core.database import get_db
from app.models.admin import User
from app.api.rag import _extract_user_jwt, _get_rag_client_singleton
from app.models.bim_core import (
    BriefMappingRun,
    Conversation,
    DefaultValue,
    Message,
    Project,
    ProjectSpec,
)
from app.security.project_access import (
    AccessPolicy,
    require_project_access,
)
from app.schemas.brief import (
    BriefDraftReference, BriefRegionReference, BriefTurnRequest, BriefTurnResponse, ConfigurationPreview,
)
from app.schemas.rag import RagCitation
from app.services.ai_governance import AIGovernanceService
from app.services.archetype_catalog import fixed_frame_request, supports_pilot_layout
from app.services.archetype_floor_study import frame_study
from app.services.brief_configuration import (
    configure_turn, freeze_configuration, prior_for_cards, refresh_configuration, resolve_reference,
)
from app.services.rag import RagClient, RagClientError, RagService
from src.ai.nlp.conversation_state import (
    ConversationState,
    advance_turn,
    create_initial_state,
    state_from_mapping_run,
    state_to_mapping_json,
)
from src.ai.nlp.pipeline import NlpPipeline
from src.ai.nlp.spec_compiler import SpecCompiler
from src.ai.rag.brief_contract import _compute_source_status, _follow_up_choices, _follow_up_questions

router = APIRouter(prefix="/brief", tags=["Brief"])
_logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Lazy initialised pipeline and compiler (no Gemini key by default —
# the pipeline will fall back gracefully)
# ---------------------------------------------------------------------------
_pipeline: NlpPipeline | None = None
_compiler: SpecCompiler | None = None
_compiler_loaded: bool = False


def _get_pipeline() -> NlpPipeline:
    """Get or create the singleton NlpPipeline instance."""
    global _pipeline
    if _pipeline is None:
        _pipeline = NlpPipeline(enable_gemini=True)
    return _pipeline


async def _get_compiler(db: AsyncSession) -> SpecCompiler:
    """Get or create the singleton SpecCompiler, loading default rows on first call.

    Args:
        db: Database session for loading DefaultValue rows.

    Returns:
        A populated SpecCompiler instance.
    """
    global _compiler, _compiler_loaded
    if _compiler is None and not _compiler_loaded:
        result = await db.execute(select(DefaultValue))
        rows = result.scalars().all()
        default_rows = [
            {
                "key": row.key,
                "default_value": row.default_value,
                "unit": row.unit,
                "data_type": row.data_type,
                "discipline": row.discipline,
                "subcategory": row.subcategory,
                "source_standard": row.source_standard,
                "source_article": row.source_article,
                "confidence": row.confidence,
                "is_engineer_only": row.is_engineer_only,
            }
            for row in rows
        ]
        _compiler = SpecCompiler(default_rows)
        _compiler_loaded = True
    elif _compiler is None:
        # Attempt load — if DefaultValue table is empty, compiler stays None
        result = await db.execute(select(DefaultValue))
        rows = result.scalars().all()
        if rows:
            default_rows = [
                {
                    "key": row.key,
                    "default_value": row.default_value,
                    "unit": row.unit,
                    "data_type": row.data_type,
                    "discipline": row.discipline,
                    "subcategory": row.subcategory,
                    "source_standard": row.source_standard,
                    "source_article": row.source_article,
                    "confidence": row.confidence,
                    "is_engineer_only": row.is_engineer_only,
                }
                for row in rows
            ]
            _compiler = SpecCompiler(default_rows)
            _compiler_loaded = True
    return _compiler  # type: ignore[return-value]


def _get_rag_client_for_brief() -> RagClient | None:
    """Return the singleton RagClient if RAG_SERVICE_URL is configured.

    Reuses the same client instance from ``rag.py`` to avoid per-request
    ``httpx.AsyncClient`` construction and connection leaks.
    """
    return _get_rag_client_singleton()


async def _search_rag_for_brief(
    content: str,
    project_id: uuid.UUID,
    current_user: User,
    db: AsyncSession,
    user_jwt: str | None = None,
) -> Any:
    """Search RAG corpus through external client or in-process path.

    Returns a RagRetrievalResult-like object with .hits and supporting fields.
    """
    rag_client = _get_rag_client_for_brief()
    if rag_client is not None:
        try:
            result = await rag_client.search(
                content,
                top_k=5,
                intent="brief_mapping",
                embedding_mode="none",
                user_jwt=user_jwt,
            )
        except RagClientError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"RAG service unavailable: {exc.detail}",
            ) from exc
        # Wrap external response into a result-like object
        hits_raw = result.get("hits", [])
        return _RagBriefResult(
            hits=[_hit_from_dict(h) for h in hits_raw],
            query=result.get("query", content),
            mode=result.get("mode", "external"),
            latency_ms=result.get("latency_ms", 0),
        )
    return await RagService(db).search(
        content,
        top_k=5,
        intent="brief_mapping",
        project_id=project_id,
        user_id=current_user.id,
        embedding_mode="none",
    )


@router.post("/projects/{project_id}/configuration-preview")
async def preview_configuration(
    payload: ConfigurationPreview,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> dict[str, Any]:
    """Read-only, deterministic field suggestions. Never call the LLM or persist a draft."""
    from src.ai.rag.brief_contract import map_brief_text

    reference = resolve_reference(payload.reference) if payload.reference else None
    state = (await _load_or_create_state(project.id, payload.conversation_id, db)
             if payload.conversation_id else create_initial_state(project.id))
    preview: dict[str, Any] = configure_turn(state, map_brief_text(payload.content), payload, preview=True)
    if reference:
        caps = reference.get("capabilities") or {}
        reference_summary: dict[str, Any] = {
            "archetype_id": reference["archetype_id"],
            "catalog_version": reference["catalog_version"],
            "status": reference["status"],
            "pilot_layout_supported": bool(caps.get("pilot_layout_supported")),
            **({k: reference[k] for k in (
                "selected_view_id",
                "selected_view_role",
                "selected_view_label_th",
                "selected_view_sha256",
                "view_count",
                "views_manifest_sha256",
                "assumptions_status",
            ) if k in reference}),
        }
        preview["review"]["reference"] = reference_summary
        if "interior_review" in reference:
            preview["review"]["interior"] = reference["interior_review"]
        if not caps.get("pilot_layout_supported"):
            from app.services.site_spec_fields import SiteInputError

            try:
                study = frame_study(reference, state.merged_mapping["site"])
            except SiteInputError as exc:
                raise HTTPException(status_code=422, detail=exc.detail) from exc
            if study is not None:
                preview["review"]["frame_study"] = study
        if payload.reference and caps.get("pilot_layout_supported"):
            preview["review"]["pilot"] = {
                **payload.reference.model_dump(exclude_none=True),
                **fixed_frame_request(payload.reference.archetype_id, payload.reference.catalog_version),
            }
    return preview


@router.post("/projects/{project_id}/turns", response_model=BriefTurnResponse, status_code=201)
async def create_brief_turn(
    request: Request,
    payload: BriefTurnRequest,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> BriefTurnResponse:
    project_id = project.id

    governance = await AIGovernanceService(db).evaluate_request(
        current_user,
        request_path=f"/api/v1/brief/projects/{project_id}/turns",
        request_method="POST",
        request_kind="brief_mapping",
        project_id=project_id,
        metadata={
            "input_type": payload.input.type,
            "explicit_tier": payload.input.explicit_tier,
        },
        prompt_tokens=max(1, len(payload.input.content) // 4),
    )
    if not governance.allowed:
        raise HTTPException(
            status_code=governance.status_code,
            detail=governance.block_reason or "AI request blocked",
        )

    # Preserve permission and quota decisions before resolving any catalog data.
    reference = resolve_reference(payload.reference) if payload.reference else None
    if payload.pilot_layout is not None and (
        reference is None or payload.pilot_layout.archetype_id != reference["archetype_id"]
        or payload.pilot_layout.catalog_version != reference["catalog_version"]
        or not supports_pilot_layout(payload.pilot_layout.archetype_id, payload.pilot_layout.catalog_version)
    ):
        raise HTTPException(status_code=422, detail="Choose the matching pilot and review its area policy.")
    if payload.pilot_layout and payload.pilot_layout.frame_study and not payload.preliminary:
        raise HTTPException(status_code=422, detail="A frame comparison is preliminary only.")
    claim = None
    if payload.previous_assistant_id is not None:
        if payload.conversation_id is None:
            raise HTTPException(status_code=422, detail="A Brief head requires a conversation")
        # RAG may commit the user message before the assistant reply exists.
        # A durable, unique child id covers that gap and a dropped HTTP response.
        claim = uuid.uuid5(payload.conversation_id, f"scaffold/turn/{payload.previous_assistant_id}")
        if await db.scalar(select(Conversation.id).where(
            Conversation.project_id == project_id, Conversation.id == payload.conversation_id,
        ).with_for_update()) is not None:
            latest = await db.scalar(
                select(Message.id)
                .join(Conversation, Conversation.id == Message.conversation_id)
                .where(Conversation.project_id == project_id, Conversation.id == payload.conversation_id,
                       Message.role == "assistant")
                .order_by(Message.created_at.desc(), Message.id.desc())
                .limit(1)
            )
            if latest != payload.previous_assistant_id or await db.get(Message, claim) is not None:
                raise HTTPException(status_code=409, detail={
                    "code": "STALE_BRIEF", "message": "Another turn has already updated this conversation",
                })

    conversation = await _get_or_create_conversation(project_id, payload.conversation_id, db)
    user_message = Message(
        conversation_id=conversation.id,
        author_id=current_user.id,
        role="user",
        content=payload.input.content,
        message_metadata={"input_type": payload.input.type, "source": "brief_mode"},
    )
    if claim is not None:
        user_message.id = claim
    db.add(user_message)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        if claim is None or await db.get(Message, claim) is None:
            raise
        raise HTTPException(status_code=409, detail={
            "code": "STALE_BRIEF", "message": "This turn is already being processed",
        }) from exc

    # ── Step 1: Load conversation state from latest mapping_run ────────
    state = await _load_or_create_state(project_id, conversation.id, db)
    prior_reference = state.configuration.get("reference") or {}
    if reference:
        state.configuration["reference"] = reference
    elif "reference" in payload.model_fields_set:
        state.configuration.pop("reference", None)

    # Choosing or clearing a view does not authorize replacing a pending house with a generic layout.
    selected = state.configuration.get("reference") or {}
    capabilities = selected.get("capabilities") or {}
    switching = prior_reference.get("archetype_id") != selected.get("archetype_id")
    prior_pending = state.configuration.pop("layout_pending", False)
    layout_pending = bool(
        capabilities.get("multi_view_pack") and not capabilities.get("pilot_layout_supported")
        or (prior_pending and switching and not payload.pilot_layout)
    )
    if layout_pending:
        state.configuration["layout_pending"] = True

    # ── Step 2: Run the 3-tier NLP pipeline ────────────────────────────
    pipeline = _get_pipeline()
    result = await pipeline.process(
        payload.input.content,
        explicit_tier=payload.input.explicit_tier,
        input_type=payload.input.type,
    )

    # ── Step 3+4: Correction flow + merge (Bug #1A) ────────────────────
    # advance_turn() resolves any pending correction first, then merges this
    # turn's new fields — INCLUDING when a correction was just confirmed, so
    # answers carried on the confirm turn are never dropped. It also proposes a
    # new correction when this turn changes a previously-set field.
    pending = state.pending_correction
    if payload.configuration is not None:
        configure_turn(state, result, payload.configuration)
    outcome = advance_turn(state, result, payload.input.content)
    if "fields" in state.configuration:
        refresh_configuration(state)
    correction_response = outcome.response_override

    # A correction reply belongs to the proposed site value only. A resolved
    # turn can also be a rejection, so check the exact value after the merge.
    # The draft keeps the pending engineering review and its source status.
    corrected_site_draft = (
        pending is not None
        and outcome.turn_intent == "correction_resolved"
        and outcome.correction_field in {"site.land_area_sqw", "site.plot_width_m", "site.plot_depth_m"}
        and "site_area_consistency" in outcome.unresolved_before
        and state.unresolved == ["engineer_default_confirmation"]
        and state.merged_mapping["site"].get(outcome.correction_field.split(".")[1]) == pending["new_value"]
    )
    if corrected_site_draft:
        correction_response = "แก้ไขข้อมูลที่ดินแล้วค่ะ ค่าตั้งต้นทางวิศวกรรมยังรอวิศวกรตรวจสอบ"

    state.conversation_id = conversation.id

    # ── Step 5: RAG search (external or in-process) ────────────────────
    user_jwt = _extract_user_jwt(request)
    rag_result = await _search_rag_for_brief(
        payload.input.content,
        project_id=project_id,
        current_user=current_user,
        db=db,
        user_jwt=user_jwt,
    )

    # If we have a correction response (prompt or confirmation), use it instead
    if correction_response is not None:
        response_text = correction_response
    else:
        response_text = _compose_response_text(state.unresolved, len(rag_result.hits))

    # ── Step 6: Save mapping_run with updated state ────────────────────
    mapping_json = state_to_mapping_json(state)
    mapping_run = BriefMappingRun(
        project_id=project_id,
        source_message_id=user_message.id,
        mapping_json=mapping_json,
        unresolved_json=state.unresolved,
        confidence_json=state.confidence,
        status="draft",
        created_by=current_user.id,
    )
    db.add(mapping_run)
    await db.flush()

    # ── Step 7: Auto-generate spec if ready ────────────────────────────
    spec_generated = False
    spec_id: uuid.UUID | None = None

    # A draft does not accept defaults on anyone's behalf. Keep the original
    # mapping and review status, and still require complete owner/site inputs.
    review_later = payload.preliminary and state.can_generate_preliminary()
    if ((state.is_ready or corrected_site_draft or review_later) and state.pending_correction is None
            and outcome.turn_intent != "ambiguous_followup_short_answer"):
        compiler = await _get_compiler(db)
        if compiler is not None:
            previous_result = await db.execute(
                select(ProjectSpec)
                .where(ProjectSpec.project_id == project_id, ProjectSpec.is_latest.is_(True))
                .order_by(ProjectSpec.version.desc())
                .limit(1)
            )
            previous_spec = previous_result.scalars().first()
            previous_json = None
            if previous_spec is not None:
                from app.services.calculators.layout_engine import select_layout_variant

                previous_program = dict(previous_spec.spec_json.get("program", {}))
                prior_layout = previous_program.get("layout_variant")
                if prior_layout is None or (
                    isinstance(prior_layout, dict) and prior_layout.get("value") is None
                ):
                    # Record the legacy choice in the NEW spec, never mutate the
                    # prior version or reselect a default from the new profile.
                    previous_program["layout_variant"] = {
                        "value": select_layout_variant(previous_spec.spec_json, project_id),
                        "source": "system_default",
                        "profile_id": "residential-layout-legacy-v0",
                        "source_status": "derived_preliminary",
                        "source_ref": {"spec_id": str(previous_spec.id)},
                    }
                previous_json = {**previous_spec.spec_json, "program": previous_program}
            spec_json = compiler.compile(
                state.merged_mapping, state.confidence, previous_spec=prior_for_cards(previous_json, state.configuration),
            )
            freeze_configuration(spec_json, state.configuration)
            # The previous turn's consent and derived geometry cannot authorize a new design,
            # unless the user explicitly keeps the identical pilot_layout while editing other Brief fields.
            frozen = spec_json.get("brief_configuration")
            if isinstance(frozen, dict):
                prev_cfg = (
                    previous_spec.spec_json.get("brief_configuration")
                    if previous_spec is not None and isinstance(previous_spec.spec_json, dict)
                    else None
                )
                prev_pilot = prev_cfg.get("pilot_layout") if isinstance(prev_cfg, dict) else None
                prev_approved = prev_cfg.get("approved_layout") if isinstance(prev_cfg, dict) else None
                frozen.pop("pilot_layout", None)
                frozen.pop("pilot_area_ledger", None)
                frozen.pop("muji_preliminary", None)
                frozen.pop("approved_layout", None)
                if payload.pilot_layout is not None:
                    new_pilot = payload.pilot_layout.model_dump(exclude_none=True)
                    frozen["pilot_layout"] = new_pilot
                    if prev_approved is not None and new_pilot == prev_pilot:
                        frozen["approved_layout"] = prev_approved
                    if frozen["pilot_layout"]["archetype_id"] == "SC-1F-MUJI":
                        from app.services.muji_preliminary import draft_defaults

                        frozen["muji_preliminary"] = draft_defaults(
                            fixed_frame=new_pilot.get("frame_study") == "fixed-frame-1217-v1",
                        )
                from app.services.hip_preliminary import apply_storey_height

                # Before stairs, walls and the roof take their levels from the saved spec.
                apply_storey_height(spec_json, frozen.get("pilot_layout"))

            # ── Clear is_latest on existing specs for this project ──
            # This enforces ADR-002's "single latest spec" semantics.
            from sqlalchemy import update as sa_update

            # A gallery-only draft is retrievable through the turn, but never owns the canvas.
            if not layout_pending:
                await db.execute(
                    sa_update(ProjectSpec)
                    .where(ProjectSpec.project_id == project_id)
                    .values(is_latest=False)
                )
                await db.flush()

            # Create new ProjectSpec row
            spec = ProjectSpec(
                project_id=project_id,
                version=await _get_next_spec_version(project_id, db),
                status="draft",
                lod_level=100,
                spec_json=spec_json,
                source_type="brief_mode",
                source_message_id=user_message.id,
                created_by=current_user.id,
                is_latest=not layout_pending,
            )
            db.add(spec)
            await db.flush()
            spec_id = spec.id
            spec_generated = True

            # Link the mapping run to the generated spec
            mapping_run.resulting_project_spec_id = spec_id

            # ── Wave 2: materialise spec into floors/rooms ────────────
            from app.services.brief_materialization import (
                materialize_brief_to_rooms,
            )
            from app.services.calculators.roof_geometry import RoofGeometryInputError
            from app.services.calculators.opening_layout import OpeningAssemblyInputError
            from app.services.calculators.stair_geometry import StairGeometryInputError
            from app.services.site_spec_fields import SiteInputError

            from app.services.spec_service import SpecService

            try:
                # Reuse the same validated source as an inline revision. A services-only
                # turn must not discard the landing and hallway geometry of an existing plan.
                carried = not layout_pending and previous_spec is not None and await SpecService(db).carry_hallway_source(
                    previous_spec, spec,
                )
                await materialize_brief_to_rooms(
                    db=db,
                    project=project,
                    project_spec=spec,
                    source_mapping_run_id=mapping_run.id,
                    previous_hallway_spec=previous_spec if carried else None,
                )
            except SiteInputError as exc:
                await db.rollback()
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=exc.detail) from exc
            except StairGeometryInputError as exc:
                await db.rollback()
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=exc.detail) from exc
            except (RoofGeometryInputError, OpeningAssemblyInputError) as exc:
                marker = "NEEDS_ENGINEER_INPUT:"
                await db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={"code": "NEEDS_ENGINEER_INPUT",
                            "message": str(exc)[len(marker):].strip(),
                            "field_path": "catalog.opening_assemblies"
                            if isinstance(exc, OpeningAssemblyInputError) else "roof"},
                ) from exc
            except ValueError as exc:
                marker = "NEEDS_ENGINEER_RECONFIRMATION:"
                if not str(exc).startswith(marker):
                    raise
                await db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={"code": "NEEDS_ENGINEER_RECONFIRMATION",
                            "message": str(exc)[len(marker):].strip()},
                ) from exc

    _logger.info(
        "brief_turn_state project_id=%s conversation_id=%s turn_intent=%s "
        "unresolved_before=%s unresolved_after=%s correction_field=%s "
        "spec_generated=%s spec_id=%s citation_count=%s mapping_run_id=%s",
        project_id,
        conversation.id,
        outcome.turn_intent,
        outcome.unresolved_before,
        outcome.unresolved_after,
        outcome.correction_field,
        spec_generated,
        spec_id,
        len(rag_result.hits),
        mapping_run.id,
    )
    print(
        json.dumps(
            {
                "event": "brief_turn_state",
                "project_id": str(project_id),
                "conversation_id": str(conversation.id),
                "turn_intent": str(outcome.turn_intent),
                "unresolved_before": outcome.unresolved_before,
                "unresolved_after": outcome.unresolved_after,
                "correction_field": outcome.correction_field,
                "spec_generated": spec_generated,
                "spec_id": str(spec_id) if spec_id else None,
                "citation_count": len(rag_result.hits),
                "mapping_run_id": str(mapping_run.id),
            },
            ensure_ascii=True,
            sort_keys=True,
        ),
        flush=True,
    )

    questions = state.unresolved
    if payload.preliminary and spec_generated and set(state.unresolved) <= {
        "north_direction", "engineer_default_confirmation",
    }:
        questions = []
        response_text = "พร้อมคำนวณแบบร่างจากค่าตั้งต้นแล้ว ตรวจสอบข้อมูลทางวิศวกรรมภายหลังได้ก่อนนำไปก่อสร้าง"
        if "north_direction" in state.unresolved:
            response_text += " ทิศเหนือจริงของแปลงยังรอตรวจสอบ"

    if layout_pending and spec_generated:
        response_text = (
            "บันทึกร่าง Brief แล้ว ยังไม่มีผังที่ตรวจสอบกับที่ดินและภาพอ้างอิงครบ "
            "จึงยังไม่สร้างห้อง คำนวณ หรือออก BOQ กรุณาทวนแบบและเลือกผังที่รองรับก่อน"
        )
    if payload.pilot_layout is not None and spec_generated:
        measured = spec.spec_json["brief_configuration"]["pilot_area_ledger"]
        response_text += (
            f" ผังทดลอง {measured['archetype_id']} มีพื้นที่ภายในสุทธิ {measured['net_interior_m2']:.2f} ตร.ม."
            f" ต่ำกว่าเป้าตามภาพ {measured['catalog_target_m2']:g} ตร.ม. อยู่ {measured['shortfall_m2']:.2f} ตร.ม."
            " แยกพื้นที่จอดรถ ผนัง และแนวธรณีประตู ยังต้องตรวจแบบก่อนก่อสร้าง"
        )

    # ── Step 8: Save assistant message ─────────────────────────────────
    assistant_message = Message(
        conversation_id=conversation.id,
        author_id=None,
        role="assistant",
        content=response_text,
        message_metadata={
            "source": "brief_mode_rag",
            "mapping_run_id": str(mapping_run.id),
            "spec_generated": spec_generated,
            "layout_pending": layout_pending,
            "spec_id": str(spec_id) if spec_id else None,
            "citations": [
                {
                    "chunk_id": str(hit.chunk_id),
                    "source_path": hit.source_path,
                    "score": hit.score,
                }
                for hit in rag_result.hits
            ],
        },
    )
    db.add(assistant_message)
    await db.commit()
    await db.refresh(assistant_message)

    return BriefTurnResponse(
        draft_reference=_brief_draft_reference(),
        project_id=project_id,
        conversation_id=conversation.id,
        user_message_id=user_message.id,
        assistant_message_id=assistant_message.id,
        mapping_run_id=mapping_run.id,
        mode=result.mode,
        response_text=response_text,
        mapping=state.merged_mapping,
        unresolved=state.unresolved,
        confidence=state.confidence,
        # Bug #1B: derive follow-ups from the ACCUMULATED state, not this turn's
        # sparse result, so already-answered questions are never re-asked.
        follow_up_questions=_follow_up_questions(questions, state.merged_mapping),
        follow_up_choices=_follow_up_choices(questions, state.merged_mapping),
        citations=[_citation_from_hit(hit) for hit in rag_result.hits],
        spec_generated=spec_generated,
        layout_pending=layout_pending,
        spec_id=spec_id,
        source_status=_compute_source_status(state.merged_mapping, state.unresolved),
    )


# ===================================================================
# Internal helpers
# ===================================================================


def _brief_draft_reference() -> BriefDraftReference:
    """Read-only defaults for the Brief. The completed run carries any overrides."""
    from app.services.calculators.estimate_reference import preliminary_basis, regional_factors, regional_snapshot
    from app.services.calculators.province_basis import draft_bearing_kpa
    from app.services.mep_design_basis import effective_mep_rules

    regions = {}
    for code in regional_factors():
        basis = preliminary_basis(code, "full_rcbo_din_rail")
        region = basis["region"]
        pile = region["foundation_mode"] == "pile_preliminary_required"
        regions[code] = BriefRegionReference(
            bearing_kpa=draft_bearing_kpa(region, basis["spread_bearing_kpa"], pile),
            pile=pile, material_factor=region["material_factor"], labor_factor=region["labor_factor"],
        )
    rules = effective_mep_rules({}, "electrical")
    return BriefDraftReference(
        edition=regional_snapshot()["edition"], regions=regions,
        voltage_ln=rules["voltage_ln"], voltage_ll=rules["voltage_ll"], power_factor=rules["power_factor"],
        branch_conductor_count_1ph=rules["branch_conductor_count_1ph"],
        branch_conductor_count_3ph=rules["branch_conductor_count_3ph"],
    )


async def _load_or_create_state(
    project_id: uuid.UUID,
    conversation_id: uuid.UUID,
    db: AsyncSession,
) -> ConversationState:
    """Load conversation state from the latest mapping_run, or create fresh.

    Args:
        project_id: The project UUID.
        conversation_id: The conversation UUID.
        db: Database session.

    Returns:
        A ``ConversationState`` either restored from the latest mapping_run
        or freshly initialised.
    """
    # Find the latest mapping run for this conversation
    stmt = (
        select(BriefMappingRun)
        .join(Message, BriefMappingRun.source_message_id == Message.id)
        .where(
            Message.conversation_id == conversation_id,
            BriefMappingRun.project_id == project_id,
        )
        .order_by(BriefMappingRun.created_at.desc())
        .limit(1)
    )
    result = await db.execute(stmt)
    latest_run = result.scalars().first()

    if latest_run is not None:
        return state_from_mapping_run(latest_run)

    return create_initial_state(project_id)


async def _verify_project(project_id: uuid.UUID, db: AsyncSession) -> None:
    result = await db.execute(select(Project.id).where(Project.id == project_id))
    if result.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")


async def _get_or_create_conversation(
    project_id: uuid.UUID,
    conversation_id: uuid.UUID | None,
    db: AsyncSession,
) -> Conversation:
    if conversation_id is not None:
        result = await db.execute(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.project_id == project_id,
            )
        )
        conversation = result.scalars().first()
        if conversation is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
        return conversation

    for _attempt in range(8):
        max_result = await db.execute(
            select(func.coalesce(func.max(Conversation.conversation_no), 0)).where(
                Conversation.project_id == project_id
            )
        )
        conversation = Conversation(
            project_id=project_id,
            conversation_no=int(max_result.scalar_one()) + 1,
            title="Brief mode",
        )
        try:
            async with db.begin_nested():
                db.add(conversation)
                await db.flush()
            return conversation
        except IntegrityError as exc:
            err_text = str(getattr(exc, "orig", exc))
            if (
                "uq_bim_conversations_project_number" not in err_text
                and "UNIQUE constraint failed: bim.conversations" not in err_text
                and "UNIQUE constraint failed: conversations" not in err_text
            ):
                raise
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Could not allocate conversation number — please retry",
    )


async def _get_next_spec_version(project_id: uuid.UUID, db: AsyncSession) -> int:
    """Get the next spec version number for a project.

    Args:
        project_id: The project UUID.
        db: Database session.

    Returns:
        The next version number (1-based).
    """
    max_result = await db.execute(
        select(func.coalesce(func.max(ProjectSpec.version), 0)).where(
            ProjectSpec.project_id == project_id
        )
    )
    return int(max_result.scalar_one()) + 1


def _compose_response_text(unresolved: list[str], citation_count: int) -> str:
    if set(unresolved) == {"engineer_default_confirmation"}:
        return (
            f"สรุปความต้องการเบื้องต้นแล้ว มีเอกสารอ้างอิง {citation_count} รายการ "
            "ค่าตั้งต้นทางวิศวกรรมยังรอวิศวกรตรวจสอบก่อนยืนยันแบบ"
        )
    if unresolved:
        return (
            f"สรุปความต้องการเบื้องต้นแล้ว มีเอกสารอ้างอิง {citation_count} รายการ "
            "กรุณาตอบคำถามเพิ่มเติมเพื่อปรับแบบร่าง"
        )
    return (
        f"สรุปความต้องการเบื้องต้นแล้ว มีเอกสารอ้างอิง {citation_count} รายการ "
        "ตรวจข้อมูลที่บันทึกได้เลย การยืนยันข้อมูลนี้ไม่มีผลเป็นการลงนามทางวิศวกรรม"
    )


def _citation_from_hit(hit: Any) -> RagCitation:
    return RagCitation(
        chunk_id=hit.chunk_id if hasattr(hit, "chunk_id") else hit.get("chunk_id", ""),
        chunk_key=hit.chunk_key if hasattr(hit, "chunk_key") else hit.get("chunk_key", ""),
        source_key=hit.source_key if hasattr(hit, "source_key") else hit.get("source_key", ""),
        source_path=hit.source_path if hasattr(hit, "source_path") else hit.get("source_path", ""),
        title=hit.title if hasattr(hit, "title") else hit.get("title", ""),
        source_type=hit.source_type if hasattr(hit, "source_type") else hit.get("source_type", ""),
        discipline=hit.discipline if hasattr(hit, "discipline") else hit.get("discipline"),
        score=hit.score if hasattr(hit, "score") else hit.get("score", 0.0),
        metadata=hit.metadata if hasattr(hit, "metadata") else hit.get("metadata", {}),
    )


class _RagBriefResult:
    """Lightweight result wrapper for external RAG client responses in brief mode."""

    def __init__(
        self,
        hits: list[Any],
        query: str,
        mode: str,
        latency_ms: int,
    ) -> None:
        self.hits = hits
        self.query = query
        self.mode = mode
        self.latency_ms = latency_ms


def _hit_from_dict(h: dict[str, Any]) -> Any:
    """Convert a JSON hit dict to an object with dot-accessible attributes.

    Handles both flat hit dicts and nested citation structure from external RAG:
    - Nested: {"citation": {"chunk_id": ..., ...}, "content": "..."}
    - Flat: {"chunk_id": ..., "content": "..."} (legacy/in-process)
    """
    import types

    # If hit has a nested "citation" key, extract fields from the citation sub-object
    # Guard against null / non-dict citation from external RAG
    raw_citation = h.get("citation", h)
    citation_data = raw_citation if isinstance(raw_citation, dict) else h

    obj = types.SimpleNamespace()
    obj.chunk_id = citation_data.get("chunk_id", "")
    obj.chunk_key = citation_data.get("chunk_key", "")
    obj.content = h.get("content", "")
    obj.score = citation_data.get("score", 0.0)
    obj.source_key = citation_data.get("source_key", "")
    obj.source_path = citation_data.get("source_path", "")
    obj.title = citation_data.get("title", "")
    obj.source_type = citation_data.get("source_type", "")
    obj.discipline = citation_data.get("discipline")
    obj.metadata = citation_data.get("metadata", {})
    return obj
