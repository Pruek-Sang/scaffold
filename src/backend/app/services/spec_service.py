"""
SpecService — business logic for versioned BIM specs.

Handles:
- Spec version creation with is_latest management
- Immutability enforcement (only latest version editable)
- Engineer-only field checks on spec_json updates
- Inline spec revision (LOD 200-300) with dotted-path deep-merge
- Event emission via EventBus
"""

from __future__ import annotations

import copy
import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from app.models.bim_core import Assumption, Project, ProjectMember, ProjectSpec, SignOff
from app.models.admin import User, UserRole
from app.models.layout_draft import LayoutDraft
from app.repositories.base import BaseRepository
from app.constants.engineer_fields import is_engineer_only_field
from app.security.project_access import SALES_PROPOSAL_ONLY_ROLES
from app.services import layout_drafts, professional_inputs
from app.services.events import EventBus, SPEC_CREATED, SPEC_REVISED, SPEC_UPDATED, SPEC_FINALIZED
from app.services.brief_materialization import materialize_brief_to_rooms
from app.services.calculators.stair_geometry import StairGeometryInputError
from app.services.calculators.hallway_design_source import rebind_hallway_design
from app.services.site_spec_fields import SITE_FIELD_ALIASES, SiteInputError, resolve_site_numeric_leaf
from src.shared.utils.site_dimensions import RECTANGLE_AREA_SOURCE, rectangle_area_sqw


# ── Deep merge helper ───────────────────────────────────────────────────


def deep_merge(base: dict[str, Any], edits: dict[str, Any]) -> dict[str, Any]:
    """Apply dotted-path edits to a nested dict.

    Each key in ``edits`` is a dotted path such as ``"site.plot_width_m"``
    that is expanded into nested dict access.

    Example:
        ``deep_merge({"site": {}}, {"site.plot_width_m": 14})``
        → ``{"site": {"plot_width_m": 14}}``

    Args:
        base: The base dictionary to merge into (will be deep-copied).
        edits: Flat dict of ``{dotted_path: value}`` to apply.

    Returns:
        A new deep-copied dict with all edits applied.
    """
    result = copy.deepcopy(base)
    for dotted_key, value in edits.items():
        parts = dotted_key.split(".")
        target = result
        for part in parts[:-1]:
            target = target.setdefault(part, {})
        target[parts[-1]] = value
    return result


def reconcile_site_dimension_edits(
    spec_json: dict[str, Any], edits: dict[str, Any]
) -> None:
    """Validate edited numeric groups before atomically aligning their aliases."""
    site = spec_json.get("site")
    if not isinstance(site, dict):
        return
    updates: dict[str, Any] = {}
    for field, aliases in SITE_FIELD_ALIASES.items():
        changed = [key for key in aliases if f"site.{key}" in edits]
        if not changed:
            continue
        try:
            resolved = resolve_site_numeric_leaf({"site": {key: site[key] for key in changed}}, field)
        except ValueError as error:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(error),
            ) from error
        value = site[resolved[0] if resolved is not None else changed[0]]
        updates.update({key: copy.deepcopy(value) for key in aliases})

    area_keys = SITE_FIELD_ALIASES["land_area_sqw"]
    dimensions = (*SITE_FIELD_ALIASES["plot_width_m"], *SITE_FIELD_ALIASES["plot_depth_m"])
    if updates.keys().isdisjoint(area_keys) and not updates.keys().isdisjoint(dimensions):
        # Recompute only area leaves created by the lot parser, never survey data.
        derived = [
            key for key in area_keys
            if isinstance(site.get(key), dict)
            and site[key].get("source") == "calculation"
            and site[key].get("source_ref") == RECTANGLE_AREA_SOURCE
        ]
        if derived:
            current = {"site": {**site, **updates}}
            try:
                width = resolve_site_numeric_leaf(current, "plot_width_m")
                depth = resolve_site_numeric_leaf(current, "plot_depth_m")
                if width is not None and depth is not None:
                    area = rectangle_area_sqw(width[1]["value"], depth[1]["value"])
                    updates.update({key: {**site[key], "value": area} for key in derived})
                else:
                    updates.update({key: {"value": None, "source": "missing"} for key in derived})
            except ValueError as error:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
                ) from error
    site.update(updates)


# ── Service class ───────────────────────────────────────────────────────


def _same_room_geometry_intent(base: dict[str, Any], revised: dict[str, Any]) -> bool:
    """Services and layout preferences do not discard recorded room dimensions."""
    views = []
    for source in (base, revised):
        view = copy.deepcopy(source)
        for root in ("electrical", "solar", "ev"):
            view.pop(root, None)
        program = view.get("program")
        if not isinstance(program, dict):
            return False
        program.pop("layout_variant", None)
        # North is a bearing relative to the plan. The front and the site geometry
        # remain in the comparison. Pump head is independent of corridor dimensions.
        for section, key in (("site", "north_direction"), ("engineering", "pump_head_m")):
            fields = view.get(section)
            if isinstance(fields, dict):
                fields.pop(key, None)
        # A fresh brief turn may recalibrate confidence without changing any value
        # or its authority. Keep all source and dimensional fields in the comparison.
        for section_data in view.values():
            if isinstance(section_data, dict):
                for field in section_data.values():
                    if isinstance(field, dict) and "value" in field and "source" in field:
                        field.pop("confidence", None)
        views.append(view)
    return views[0] == views[1]


def _reject_unsolved_layout_json(
    spec_json: Any,
    *,
    previous_json: Any = None,
    allow_approved_layout: bool = False,
) -> None:
    """Prevent client smuggling of approved_layout or layout_policy outside layout-commit."""
    if not isinstance(spec_json, dict):
        return
    cfg = spec_json.get("brief_configuration")
    if not isinstance(cfg, dict):
        return
    prev_cfg = (
        previous_json.get("brief_configuration")
        if isinstance(previous_json, dict)
        else None
    )
    prev_approved = prev_cfg.get("approved_layout") if isinstance(prev_cfg, dict) else None
    prev_policy = prev_cfg.get("layout_policy") if isinstance(prev_cfg, dict) else None
    if not allow_approved_layout and "approved_layout" in cfg and cfg.get("approved_layout") != prev_approved:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "LAYOUT_COMMIT_REQUIRED",
                "message": "Approved rooms can only change through layout-commit.",
            },
        )
    if "layout_policy" in cfg and cfg.get("layout_policy") != prev_policy:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "LAYOUT_POLICY_LOCKED",
                "message": "Company layout policy cannot be modified through spec edits.",
            },
        )


def _reject_unsolved_layout_edits(
    edits: dict[str, Any], *, allow_approved_layout: bool = False
) -> None:
    whole = edits.get("brief_configuration")
    for blocked, code, msg in (
        (
            "approved_layout",
            "LAYOUT_COMMIT_REQUIRED",
            "Approved rooms can only change through layout-commit.",
        ),
        (
            "layout_policy",
            "LAYOUT_POLICY_LOCKED",
            "Company layout policy cannot be modified through spec edits.",
        ),
    ):
        if blocked == "approved_layout" and allow_approved_layout:
            continue
        path = f"brief_configuration.{blocked}"
        if (
            any(key == path or key.startswith(path + ".") for key in edits)
            or (isinstance(whole, dict) and blocked in whole)
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": code, "message": msg},
            )


def _check_professional_inputs(spec_json: Any) -> None:
    """Every way to write a Spec passes here, so a value without its unit or source cannot enter."""
    if not isinstance(spec_json, dict) or professional_inputs.SPEC_KEY not in spec_json:
        return
    try:
        spec_json[professional_inputs.SPEC_KEY] = professional_inputs.checked(spec_json[professional_inputs.SPEC_KEY])
    except professional_inputs.InputError as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=error.detail) from error


class SpecService:
    """Service layer for project spec operations.

    Encapsulates all business rules around spec versioning,
    immutability, engineer-only field enforcement, inline revision,
    and events.
    """

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = BaseRepository(ProjectSpec, db)

    # ── Public API ─────────────────────────────────────────────────────

    async def create_spec(
        self,
        project_id: uuid.UUID,
        current_user: User,
        _defer_commit: bool = False,
        _allow_approved_layout: bool = False,
        _previous_spec_json: Any = None,
        **kwargs: Any,
    ) -> ProjectSpec:
        """Create a new spec version.

        1. Verify project exists.
        2. Set all existing versions' ``is_latest`` to ``False``.
        3. Allocate next version number (with retry on IntegrityError).
        4. Create new spec with ``is_latest=True``.
        5. Emit ``SPEC_CREATED`` event.

        All mutations (mark-all-not-latest + insert) happen in a single
        transaction so a rollback on IntegrityError undoes *both* — no
        orphan "no latest version" window.

        Args:
            project_id: Target project UUID.
            current_user: The authenticated user creating the spec.
            _defer_commit: Internal revision path; caller must commit after
                          materialization and emit SPEC_CREATED after commit.
            **kwargs: Additional fields for the new ProjectSpec (e.g.
                      ``spec_json``, ``source_type``, ``source_message_id``).

        Returns:
            The newly created ProjectSpec.

        Raises:
            HTTPException 404: Project not found.
            HTTPException 409: Version allocation conflict (after retry).
        """
        await self._verify_project_exists(project_id)
        _reject_unsolved_layout_json(
            kwargs.get("spec_json"),
            previous_json=_previous_spec_json,
            allow_approved_layout=_allow_approved_layout,
        )
        _check_professional_inputs(kwargs.get("spec_json"))

        for _attempt in range(2):
            # Step 2: Mark all existing versions as not latest (flush, no commit)
            await self._mark_all_not_latest(project_id)

            # Step 3: Allocate next version
            version = await self._get_next_version(project_id)

            # Step 4: Create new spec with is_latest=True (manual add + atomic commit)
            try:
                spec = ProjectSpec(
                    project_id=project_id,
                    version=version,
                    is_latest=True,
                    created_by=current_user.id,
                    **kwargs,
                )
                self.db.add(spec)
                if _defer_commit:
                    await self.db.flush()
                else:
                    await self.db.commit()
                await self.db.refresh(spec)
            except IntegrityError:
                await self.db.rollback()
                continue

            # Step 5: Emit event
            if not _defer_commit:
                await EventBus.emit(SPEC_CREATED, {
                    "spec_id": str(spec.id),
                    "project_id": str(project_id),
                    "version": version,
                    "created_by": str(current_user.id),
                })
            return spec

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Could not allocate spec version — please retry",
        )

    async def update_spec(
        self,
        project_id: uuid.UUID,
        spec_id: uuid.UUID,
        data: dict[str, Any],
        current_user: User,
    ) -> ProjectSpec:
        """Update a spec version.

        Enforces:
        1. Spec must exist and belong to the project.
        2. Only ``is_latest=True`` specs can be updated (immutability).
        3. If ``spec_json`` is changing, check engineer-only field access.

        Args:
            project_id: Target project UUID.
            spec_id: Spec version UUID to update.
            data: Dictionary of fields to update (exclude_unset).
            current_user: The authenticated user.

        Returns:
            The updated ProjectSpec.

        Raises:
            HTTPException 404: Spec not found in this project.
            HTTPException 409: Spec is not the latest version (immutable).
            HTTPException 403: Engineer-only field edited without engineer role.
        """
        spec = await self._get_spec_or_404(project_id, spec_id)
        project = await self._verify_project_exists(project_id)
        await self._check_not_sales_member(project, current_user)

        # Immutability check
        if not spec.is_latest:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "E409002",
                    "message": "Cannot edit a previous spec version — only the latest version is mutable",
                },
            )

        # Engineer-only field check on spec_json changes
        if "spec_json" in data and data["spec_json"] is not None:
            _reject_unsolved_layout_json(
                data["spec_json"],
                previous_json=spec.spec_json,
                allow_approved_layout=False,
            )
            _check_professional_inputs(data["spec_json"])
            await self._check_signed_locks(spec.id)
            await self._check_engineer_fields(
                data["spec_json"], current_user,
            )

        updated = await self.repo.update(spec, **data)

        await EventBus.emit(SPEC_UPDATED, {
            "spec_id": str(spec.id),
            "project_id": str(project_id),
            "updated_by": str(current_user.id),
        })

        return updated

    async def finalize_spec(
        self,
        project_id: uuid.UUID,
        spec_id: uuid.UUID,
        current_user: User,
    ) -> ProjectSpec:
        """Mark a spec as finalized (status = ``'finalized'``, immutable forever).

        Args:
            project_id: Target project UUID.
            spec_id: Spec version UUID to finalize.
            current_user: The authenticated user.

        Returns:
            The finalized ProjectSpec.

        Raises:
            HTTPException 404: Spec not found in this project.
            HTTPException 409: Spec is already finalized.
        """
        spec = await self._get_spec_or_404(project_id, spec_id)
        project = await self._verify_project_exists(project_id)
        await self._check_not_sales_member(project, current_user)
        if spec.status == "finalized":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Spec is already finalized",
            )
        updated = await self.repo.update(spec, status="finalized")

        await EventBus.emit(SPEC_FINALIZED, {
            "spec_id": str(spec.id),
            "project_id": str(project_id),
            "finalized_by": str(current_user.id),
        })

        return updated

    async def revise_spec(
        self,
        project_id: uuid.UUID,
        spec_id: uuid.UUID,
        edits: dict[str, Any],
        current_user: User,
        *,
        _allow_approved_layout: bool = False,
        _draft: dict[str, Any] | None = None,
    ) -> ProjectSpec:
        """Create a new spec version with inline LOD 200-300 edits.

        ``_draft`` keeps the new version beside the active one. The source stays latest and
        its rooms stay live until the draft passes every gate (see ``layout_drafts``).

        1. Validate spec exists and is the latest version.
        2. Deep-merge dotted-path edits into the existing ``spec_json``.
        3. Check engineer-only field access on edited roots.
        4. Check signed discipline locks.
        5. Create a new ``ProjectSpec`` version via :meth:`create_spec`.
        6. Emit ``SPEC_REVISED`` event.

        Args:
            project_id: Target project UUID.
            spec_id: The spec version UUID to revise from.
            edits: Flat dict of ``{dotted_path: new_value}``.
            current_user: The authenticated user.

        Returns:
            The new (latest) ProjectSpec with the edits applied.

        Raises:
            HTTPException 404: Spec not found in this project.
            HTTPException 409: Spec is not the latest version.
            HTTPException 403: Engineer-only field edited without engineer role.
            HTTPException 409: Spec has signed discipline locks.
        """
        _reject_unsolved_layout_edits(
            edits, allow_approved_layout=_allow_approved_layout
        )
        spec = await self._get_spec_or_404(project_id, spec_id, lock_for_update=True)
        project = await self._verify_project_exists(project_id)
        await self._check_not_sales_member(project, current_user)

        # Immutability check — only latest can be revised (atomic under FOR UPDATE)
        if not spec.is_latest:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "E409002",
                    "message": "Cannot revise a previous spec version — only the latest version is mutable",
                },
            )

        # Check signed discipline locks before creating new version
        await self._check_signed_locks(spec.id)

        active_geometry: dict[str, str] = {}
        if _draft is not None:
            # Under the row lock, so the same request cannot open two drafts.
            if await layout_drafts.find_request(self.db, spec, _draft["draft_id"]) is not None:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail={
                    "code": "LAYOUT_COMMIT_IN_PROGRESS",
                    "message": "This layout is already being calculated.",
                })
            active_geometry = await layout_drafts.capture_geometry(self.db, project_id)

        # Deep-merge edits into existing spec_json
        new_spec_json = deep_merge(spec.spec_json, edits)
        _reject_unsolved_layout_json(
            new_spec_json,
            previous_json=spec.spec_json,
            allow_approved_layout=_allow_approved_layout,
        )
        reconcile_site_dimension_edits(new_spec_json, edits)

        # Check engineer-only field access on the ROOT of each dotted path
        edited_roots = {k.split(".", maxsplit=1)[0] for k in edits}
        await self._check_engineer_fields(
            dict.fromkeys(edited_roots), current_user,
        )

        # Create new version via existing create_spec logic (atomic version mgmt)
        # A new version and its geometry are one transaction. In particular,
        # a nonfitting stair must not publish a spec paired with old geometry.
        try:
            new_spec = await self.create_spec(
                project_id=project_id,
                current_user=current_user,
                _defer_commit=True,
                _allow_approved_layout=_allow_approved_layout,
                _previous_spec_json=spec.spec_json,
                spec_json=new_spec_json,
                source_type="inline_edit" if _draft is None else "layout_draft",
            )
            carried_hallway = await self.carry_hallway_source(spec, new_spec)
            materialization_summary = await materialize_brief_to_rooms(
                db=self.db,
                project=project,
                project_spec=new_spec,
                source_mapping_run_id=None,
                previous_hallway_spec=spec if carried_hallway else None,
            )
            if _draft is not None:
                geometry = await layout_drafts.capture_geometry(self.db, project_id)
                await layout_drafts.apply_geometry(self.db, project_id, active_geometry)
                await self.db.execute(update(ProjectSpec).where(
                    ProjectSpec.id.in_((spec.id, new_spec.id)),
                ).values(is_latest=ProjectSpec.id == spec.id).execution_options(synchronize_session=False))
                self.db.add(LayoutDraft(
                    project_id=project_id, source_spec_id=spec.id, spec_id=new_spec.id,
                    source_state_sha256=layout_drafts.source_state(spec, active_geometry),
                    geometry=geometry, status="calculating", gates=[],
                    lease_expires_at=func.now() + layout_drafts.LEASE, **_draft,
                ))
            await self.db.commit()
        except SiteInputError as exc:
            await self.db.rollback()
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=exc.detail) from exc
        except StairGeometryInputError as exc:
            await self.db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=exc.detail) from exc
        except Exception:
            await self.db.rollback()
            raise
        await self.db.refresh(new_spec)

        await EventBus.emit(SPEC_CREATED, {
            "spec_id": str(new_spec.id), "project_id": str(project_id),
            "version": new_spec.version, "created_by": str(current_user.id),
        })
        if _draft is not None:
            # SPEC_REVISED follows when the draft replaces the active version.
            return new_spec

        # Emit SPEC_REVISED event
        await EventBus.emit(SPEC_REVISED, {
            "spec_id": str(new_spec.id),
            "previous_spec_id": str(spec_id),
            "project_id": str(project_id),
            "version": new_spec.version,
            "edited_fields": list(edits.keys()),
            "materialization_summary": materialization_summary.model_dump(),
            "revised_by": str(current_user.id),
        })

        return new_spec

    # ── Internal helpers ───────────────────────────────────────────────

    async def carry_hallway_source(self, source: ProjectSpec, target: ProjectSpec) -> bool:
        if not _same_room_geometry_intent(source.spec_json, target.spec_json):
            return False
        assumptions = list((await self.db.execute(select(Assumption).where(
            Assumption.project_spec_id == source.id))).scalars().all())
        records = [row for row in assumptions if row.field_path in {
            "program.room_profile", "program.hallway_design"} or (
                row.field_path.startswith("program.rooms.") and row.field_path.endswith((".dimensions", ".vehicle_access")))]
        by_path = {row.field_path: row for row in records}
        if "program.hallway_design" not in by_path:
            return False
        if len(by_path) != len(records) or "program.room_profile" not in by_path:
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: ambiguous hallway source disclosures")
        prefix, separator, _reason = by_path["program.room_profile"].assumption_text.partition(":")
        if not separator or not prefix.startswith("Selected "):
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: hallway record has no source profile")
        rebound = rebind_hallway_design(by_path["program.hallway_design"].assumption_text,
            source_spec_id=source.id, target_spec_id=target.id, profile_id=prefix.removeprefix("Selected "))
        for row in records:
            self.db.add(Assumption(project_spec_id=target.id, field_path=row.field_path,
                assumption_text=rebound if row.field_path == "program.hallway_design" else row.assumption_text,
                confidence=row.confidence, source=row.source, status=row.status))
        await self.db.flush()
        return True

    async def _verify_project_exists(self, project_id: uuid.UUID) -> Project:
        """Verify project exists, raise 404 if not."""
        stmt = select(Project).where(Project.id == project_id)
        result = await self.db.execute(stmt)
        project = result.scalars().first()
        if project is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found",
            )
        return project

    async def _mark_all_not_latest(self, project_id: uuid.UUID) -> None:
        """Set ``is_latest = False`` for all specs of a project.

        Uses ``flush()`` — NOT ``commit()`` — so the caller (``create_spec``)
        can atomically commit both this update and the new spec insert
        together. If the insert fails, a single ``rollback()`` undoes both.
        """
        stmt = (
            update(ProjectSpec)
            .where(ProjectSpec.project_id == project_id)
            .values(is_latest=False)
        )
        await self.db.execute(stmt)
        # Do NOT commit here — the caller commits the whole transaction.

    async def _get_next_version(self, project_id: uuid.UUID) -> int:
        """Return ``max(version) + 1`` for a project's specs."""
        stmt = (
            select(func.coalesce(func.max(ProjectSpec.version), 0))
            .where(ProjectSpec.project_id == project_id)
        )
        result = await self.db.execute(stmt)
        return result.scalar_one() + 1  # type: ignore[return-value]

    async def _get_spec_or_404(
        self,
        project_id: uuid.UUID,
        spec_id: uuid.UUID,
        *,
        lock_for_update: bool = False,
    ) -> ProjectSpec:
        """Fetch spec by id + project_id, or raise 404."""
        stmt = select(ProjectSpec).where(
            ProjectSpec.id == spec_id,
            ProjectSpec.project_id == project_id,
        )
        if lock_for_update:
            # Reload the row after the lock wait. The session may hold an older copy of it.
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        result = await self.db.execute(stmt)
        spec = result.scalars().first()
        if spec is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Spec version not found in this project",
            )
        return spec

    async def _check_engineer_fields(
        self,
        spec_json: dict[str, Any],
        current_user: User,
    ) -> None:
        """Check whether incoming ``spec_json`` contains engineer-only fields.

        If any top-level key in ``spec_json`` is engineer-only according to
        :func:`is_engineer_only_field`, this method verifies that the current
        user has a ``"Design Engineer"`` role. The role is fetched from the
        database via eager-loaded ``user_roles`` if not already loaded.

        Args:
            spec_json: The incoming ``spec_json`` dict to inspect.
            current_user: The authenticated user.

        Raises:
            HTTPException 403: Engineer-only fields found but user lacks
                               the Design Engineer role.
        """
        engineer_fields = {
            k for k in spec_json.keys() if is_engineer_only_field(k)
        }
        if not engineer_fields:
            return

        # Fetch user roles if not already loaded
        user_role_names = await self._get_user_role_names(current_user.id)

        if not {"Design Engineer", "Engineer"}.intersection(user_role_names):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "E403001",
                    "message": (
                        f"Engineer-only fields require Design Engineer role. "
                        f"Fields: {', '.join(sorted(engineer_fields))}"
                    ),
                },
            )

    async def _get_user_role_names(self, user_id: uuid.UUID) -> set[str]:
        """Fetch role names for a user, using joinedload for efficiency."""
        stmt = (
            select(User)
            .where(User.id == user_id)
            .options(joinedload(User.user_roles).joinedload(UserRole.role))
        )
        result = await self.db.execute(stmt)
        user = result.unique().scalars().first()
        if user is None or user.user_roles is None:
            return set()
        return {ur.role.name for ur in user.user_roles if ur.role}

    async def _check_not_sales_member(
        self, project: Project, current_user: User
    ) -> None:
        """Defense-in-depth: prevent sales project members from mutating specs or policies."""
        if project.owner_id == current_user.id:
            return
        stmt = (
            select(ProjectMember.role)
            .where(
                ProjectMember.project_id == project.id,
                ProjectMember.user_id == current_user.id,
            )
            .limit(1)
        )
        member_role = (await self.db.execute(stmt)).scalar_one_or_none()
        if member_role and member_role.strip().lower() in SALES_PROPOSAL_ONLY_ROLES:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "E403002",
                    "message": (
                        "Sales members may preview bounded layouts only and cannot modify "
                        "company layout policies or spec versions directly."
                    ),
                },
            )

    async def require_unsigned(self, spec_id: uuid.UUID) -> None:
        """Reject replacing a version that an engineer has signed."""
        await self._check_signed_locks(spec_id)

    async def _check_signed_locks(self, spec_id: uuid.UUID) -> None:
        """Reject spec_json edits when any discipline sign-off is approved."""
        stmt = (
            select(SignOff)
            .where(SignOff.project_spec_id == spec_id, SignOff.status == "approved")
            .limit(1)
        )
        result = await self.db.execute(stmt)
        signoff = result.scalars().first()
        if signoff is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "E409_SIGNED_DISCIPLINE_LOCK",
                    "message": (
                        "Spec has approved discipline sign-offs. "
                        "Create a new spec/revision before changing signed scope."
                    ),
                    "signoff_id": str(signoff.id),
                },
            )
