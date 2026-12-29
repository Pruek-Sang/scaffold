from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditEvent, LiabilityEvent
from app.models.bim_core import Project, ProjectSpec, SignOff
from app.models.drawing_export import Export
from app.models.run_results import CalcResult, DesignRun, ValidationResult
from app.services.generators.audit_pack_generator import (
    AuditPackInput,
    AuditPackPDFGenerator,
    SimpleReviewPDFGenerator,
)


CANONICAL_DISCIPLINES: tuple[str, ...] = (
    "architecture",
    "electrical",
    "sanitary",
    "civil",
)

DISCIPLINE_ALIASES: dict[str, str] = {
    "arch": "architecture",
    "architecture": "architecture",
    "elec": "electrical",
    "electrical": "electrical",
    "sani": "sanitary",
    "sanitary": "sanitary",
    "plumbing": "sanitary",
    "civ": "civil",
    "civil": "civil",
    "structural": "civil",
}

DISCIPLINE_REQUIRED_EXPORTS: dict[str, tuple[str, ...]] = {
    "architecture": ("FLR-PLAN-PDF", "BOQ-ARCH"),
    "electrical": ("LOAD-SCHEDULE", "SLD", "BOQ-ELEC"),
    "sanitary": ("FIXTURE-SCHEDULE", "PIPE-LAYOUT", "BOQ-SAN"),
    "civil": ("REBAR-SCHEDULE", "STR-CALC", "BOQ-CONC"),
}

SIGNOFF_FIELD_PREFIX = "discipline:"
SIGNOFF_GUARD_CODES: tuple[str, ...] = (
    "blocker_validation",
    "non_latest_spec",
    "stale_exports",
    "missing_exports",
)


@dataclass(frozen=True)
class SignoffServiceError(Exception):
    status_code: int
    code: str
    message: str
    blockers: list[dict[str, Any]] | None = None
    missing_codes: list[str] | None = None

    def to_detail(self) -> dict[str, object]:
        return {
            "code": self.code,
            "message": self.message,
            "blockers": self.blockers or [],
            "missing_codes": self.missing_codes or [],
        }


def normalize_discipline(value: str) -> str:
    key = value.strip().lower().replace("_", "-")
    normalized = DISCIPLINE_ALIASES.get(key.replace("-", "_")) or DISCIPLINE_ALIASES.get(key)
    if normalized is None:
        raise SignoffServiceError(
            422,
            "invalid_discipline",
            f"Unknown discipline: {value}",
        )
    return normalized


def discipline_field_path(discipline: str) -> str:
    return f"{SIGNOFF_FIELD_PREFIX}{discipline}"


def encode_signoff_notes(
    *,
    discipline: str,
    license_number: str,
    comment: str,
    event: str,
    design_run_id: uuid.UUID | None = None,
) -> str:
    return json.dumps(
        {
            "discipline": discipline,
            "license_number": license_number,
            "comment": comment,
            "event": event,
            **({"design_run_id": str(design_run_id)} if design_run_id else {}),
        },
        ensure_ascii=False,
        sort_keys=True,
    )


def decode_signoff_notes(notes: str | None) -> dict[str, Any]:
    if not notes:
        return {}
    try:
        value = json.loads(notes)
    except json.JSONDecodeError:
        return {"comment": notes}
    return value if isinstance(value, dict) else {"comment": notes}


def user_is_engineer(role_names: set[str]) -> bool:
    return bool({"Engineer", "Design Engineer", "Admin", "Superuser"}.intersection(role_names))


def user_is_admin(role_names: set[str]) -> bool:
    return bool({"Admin", "Superuser"}.intersection(role_names))


def _signed_for_run(
    signoff: SignOff | None, discipline: str, run: DesignRun | None, spec_id: uuid.UUID,
) -> bool:
    """A spec may have multiple runs. Unbound approvals remain historical only."""
    if (
        run is None or run.status != "completed" or run.spec_id != spec_id
        or signoff is None or signoff.status != "approved"
        or signoff.project_spec_id != spec_id or not signoff.signed_by or not signoff.signed_at
        or signoff.role_at_signing != "Design Engineer"
        or signoff.field_path != discipline_field_path(discipline)
    ):
        return False
    notes = decode_signoff_notes(signoff.notes)
    return (
        notes.get("design_run_id") == str(run.id)
        and notes.get("event") == "approved"
        and notes.get("discipline") == discipline
        and isinstance(notes.get("license_number"), str)
        and bool(notes["license_number"].strip())
    )


async def get_engineer_review(
    db: AsyncSession,
    project_id: uuid.UUID,
    *,
    include_engineer_fields: bool = False,
) -> dict[str, Any]:
    project, spec = await _get_project_and_latest_spec(db, project_id)
    design_run = await _get_latest_run_for_spec(db, project_id, spec.id)
    signoffs = await _get_signoffs_for_spec(db, spec.id)

    issued_codes = await _issued_export_codes(db, design_run.id if design_run else None)
    discipline_status: list[dict[str, Any]] = []
    for discipline in CANONICAL_DISCIPLINES:
        blockers = await _validation_blockers(db, design_run.id if design_run else None, discipline)
        missing_codes = _missing_export_codes(issued_codes, discipline)
        existing = signoffs.get(discipline)
        if not _signed_for_run(existing, discipline, design_run, spec.id):
            existing = None
        notes = decode_signoff_notes(existing.notes if existing else None)
        status = "signed" if existing else "ready"
        if design_run is None or design_run.status != "completed" or design_run.spec_id != spec.id:
            status = "incomplete"
        if blockers:
            status = "blocked"
        elif missing_codes:
            status = "incomplete"

        discipline_status.append(
            {
                "discipline": discipline,
                "status": status,
                "can_sign": status == "ready",
                "pending_issues": blockers,
                "missing_export_codes": missing_codes,
                "signoff_id": str(existing.id) if existing else None,
                "signed_at": existing.signed_at.isoformat() if existing and existing.signed_at else None,
                "license_number": notes.get("license_number"),
                "comment": notes.get("comment"),
            }
        )

    return {
        "project_id": str(project.id),
        "project_name": project.name,
        "spec_id": str(spec.id),
        "spec_version": spec.version,
        "design_run_id": str(design_run.id) if design_run else None,
        "discipline_status": discipline_status,
        "engineer_only_props": (
            _engineer_only_defaults(spec.spec_json) + _regional_review_fields(design_run, project_id, spec.id)
            if include_engineer_fields else []
        ),
        "signoff_history": [
            _serialize_signoff(signoff, discipline)
            for discipline, signoff in sorted(signoffs.items())
        ],
    }


async def sign_disciplines(
    db: AsyncSession,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    role_names: set[str],
    disciplines: list[str],
    license_number: str,
    comment: str,
    design_run_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    if not user_is_engineer(role_names):
        raise SignoffServiceError(403, "signoff_forbidden", "Engineer role is required")

    _project, spec = await _get_project_and_latest_spec(db, project_id)
    if not spec.is_latest:
        raise SignoffServiceError(409, "non_latest_spec", "Only latest spec can be signed off")

    design_run = await _get_latest_run_for_spec(db, project_id, spec.id)
    if design_run is None:
        raise SignoffServiceError(409, "missing_design_run", "No design run exists for latest spec")

    if (
        design_run.status != "completed" or design_run.spec_id != spec.id
        or design_run.project_id != project_id
        or (design_run_id is not None and design_run_id != design_run.id)
    ):
        raise SignoffServiceError(409, "stale_design_run", "The design has changed. Reopen the current review.")
    if not license_number.strip() or not comment.strip():
        raise SignoffServiceError(422, "invalid_signoff", "Enter a license number and a review comment.")

    signed: list[dict[str, Any]] = []
    subjects = [normalize_discipline(value) for value in disciplines]
    if not subjects or len(set(subjects)) != len(subjects):
        raise SignoffServiceError(422, "invalid_discipline", "Select each discipline once.")
    issued_codes = await _issued_export_codes(db, design_run.id)
    for discipline in subjects:
        blockers = await _validation_blockers(db, design_run.id, discipline)
        if blockers:
            raise SignoffServiceError(
                409,
                "blocker_validation",
                f"{discipline} has blocker validation results",
                blockers=blockers,
            )

        missing_codes = _missing_export_codes(issued_codes, discipline)
        if missing_codes:
            raise SignoffServiceError(
                409,
                "missing_exports",
                f"{discipline} is missing required exports",
                missing_codes=missing_codes,
            )

    for discipline in subjects:
        signoff = await _upsert_discipline_signoff(
            db,
            spec,
            design_run.id,
            user_id,
            discipline,
            license_number,
            comment,
        )
        await _record_signoff_events(
            db,
            actor_id=user_id,
            action="engineer_signoff_approved",
            signoff=signoff,
            previous_state={"status": "pending"},
            new_state={"status": "approved", "discipline": discipline},
            metadata={"project_id": str(project_id), "design_run_id": str(design_run.id)},
        )
        signed.append(_serialize_signoff(signoff, discipline))

    await generate_audit_pack_export(db, project_id, design_run.id)
    await db.commit()
    return {"signed": signed}


async def revoke_signoff(
    db: AsyncSession,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    role_names: set[str],
    signoff_id: uuid.UUID,
    comment: str,
) -> dict[str, Any]:
    if not user_is_engineer(role_names):
        raise SignoffServiceError(403, "signoff_forbidden", "Engineer role is required")

    _project, spec = await _get_project_and_latest_spec(db, project_id)
    signoff_result = await db.execute(
        select(SignOff).where(
            SignOff.id == signoff_id,
            SignOff.project_spec_id == spec.id,
        )
    )
    signoff = signoff_result.scalars().first()
    if signoff is None:
        raise SignoffServiceError(404, "signoff_not_found", "Sign-off not found")

    if signoff.status != "approved":
        raise SignoffServiceError(409, "signoff_not_approved", "Only approved sign-offs can be revoked")

    now = datetime.now(timezone.utc)
    signed_at = _ensure_aware(signoff.signed_at or now)
    if now - signed_at > timedelta(hours=24) and not user_is_admin(role_names):
        raise SignoffServiceError(
            403,
            "revoke_window_closed",
            "Only Admin can revoke after the 24-hour window",
        )

    previous_state = {"status": signoff.status, "notes": signoff.notes}
    discipline = signoff.field_path.replace(SIGNOFF_FIELD_PREFIX, "", 1)
    note_data = decode_signoff_notes(signoff.notes)
    signoff.status = "revoked"
    signoff.notes = encode_signoff_notes(
        discipline=discipline,
        license_number=str(note_data.get("license_number", "")),
        comment=comment,
        event="revoked",
    )
    await _record_signoff_events(
        db,
        actor_id=user_id,
        action="engineer_signoff_revoked",
        signoff=signoff,
        previous_state=previous_state,
        new_state={"status": "revoked", "discipline": discipline},
        metadata={"project_id": str(project_id), "comment": comment},
    )

    design_run = await _get_latest_run_for_spec(db, project_id, spec.id)
    if design_run is not None:
        await generate_audit_pack_export(db, project_id, design_run.id)
    await db.commit()

    return {"revoked": _serialize_signoff(signoff, discipline)}


def has_preliminary_basis(run: DesignRun) -> bool:
    """A frozen draft stays preliminary even when its assumptions have been reviewed."""
    return "preliminary_basis" in run.input_snapshot


async def has_complete_project_signoff(
    db: AsyncSession,
    project_id: uuid.UUID,
    design_run_id: uuid.UUID,
) -> bool:
    _project, spec = await _get_project_and_latest_spec(db, project_id)
    run = await _get_latest_run_for_spec(db, project_id, spec.id)
    if (
        run is None or run.id != design_run_id or run.status != "completed"
        or run.spec_id != spec.id or run.project_id != project_id
    ):
        return False
    if has_preliminary_basis(run):
        return False
    signoffs = await _get_signoffs_for_spec(db, spec.id)
    issued_codes = await _issued_export_codes(db, run.id)
    for discipline in CANONICAL_DISCIPLINES:
        if not _signed_for_run(signoffs.get(discipline), discipline, run, spec.id):
            return False
        if await _validation_blockers(db, run.id, discipline):
            return False
        if _missing_export_codes(issued_codes, discipline):
            return False
    return True


async def has_approved_signoff_for_spec(
    db: AsyncSession,
    spec_id: uuid.UUID,
) -> bool:
    result = await db.execute(
        select(SignOff.id)
        .where(SignOff.project_spec_id == spec_id, SignOff.status == "approved")
        .limit(1)
    )
    return result.scalar_one_or_none() is not None


async def generate_audit_pack_export(
    db: AsyncSession,
    project_id: uuid.UUID,
    design_run_id: uuid.UUID,
) -> Export:
    project_result = await db.execute(select(Project).where(Project.id == project_id))
    project = project_result.scalars().first()
    if project is None:
        raise SignoffServiceError(404, "project_not_found", "Project not found")

    run_result = await db.execute(
        select(DesignRun).where(
            DesignRun.id == design_run_id,
            DesignRun.project_id == project_id,
        )
    )
    design_run = run_result.scalars().first()
    if design_run is None:
        raise SignoffServiceError(404, "design_run_not_found", "Design run not found")

    spec_result = await db.execute(select(ProjectSpec).where(ProjectSpec.id == design_run.spec_id))
    spec = spec_result.scalars().first()
    if spec is None:
        raise SignoffServiceError(404, "spec_not_found", "Spec not found")

    payload = AuditPackInput(
        project_code=project.code,
        project_name=project.name,
        spec_version=spec.version,
        design_run_id=str(design_run.id),
        change_history=await _audit_history(db, project_id),
        signoff_log=await _signoff_history(db, spec.id),
        validation_summary=await _validation_summary(db, design_run.id),
        export_list=await _export_list(db, design_run.id),
    )
    content = AuditPackPDFGenerator().generate(payload)
    export = _add_pdf_export(
        db,
        project_id=project_id,
        design_run_id=design_run.id,
        doc_code="AUDIT-PACK",
        document_name="Audit Pack",
        content=content,
    )
    await _generate_validation_report_export(db, project, design_run)
    await _generate_calc_appendix_export(db, project, design_run)
    await db.flush()
    return export


def _add_pdf_export(
    db: AsyncSession,
    *,
    project_id: uuid.UUID,
    design_run_id: uuid.UUID,
    doc_code: str,
    document_name: str,
    content: bytes,
) -> Export:
    export = Export(
        project_id=project_id,
        design_run_id=design_run_id,
        format="pdf",
        file_path=f"exports/{design_run_id}/{doc_code}.pdf",
        file_size_bytes=len(content),
        content=content,
        export_metadata={
            "document_code": doc_code,
            "document_name": document_name,
            "visibility": ["engineer", "admin"],
        },
    )
    db.add(export)
    return export


async def _generate_validation_report_export(
    db: AsyncSession,
    project: Project,
    design_run: DesignRun,
) -> Export:
    result = await db.execute(
        select(ValidationResult).where(ValidationResult.design_run_id == design_run.id)
    )
    rows = [
        {
            "result": row.result,
            "rule": str(row.validation_rule_id),
            "source": row.source_table,
            "details": row.details,
        }
        for row in result.scalars().all()
    ]
    content = SimpleReviewPDFGenerator().generate(
        title="Validation Report",
        project_name=project.name,
        rows=rows,
    )
    return _add_pdf_export(
        db,
        project_id=project.id,
        design_run_id=design_run.id,
        doc_code="VALIDATION-REPORT",
        document_name="Validation Report",
        content=content,
    )


async def _generate_calc_appendix_export(
    db: AsyncSession,
    project: Project,
    design_run: DesignRun,
) -> Export:
    result = await db.execute(
        select(CalcResult).where(CalcResult.design_run_id == design_run.id)
    )
    rows = [
        {
            "discipline": row.discipline,
            "calculator": row.calculator_name,
            "duration_ms": row.duration_ms,
            "warnings": row.warnings,
        }
        for row in result.scalars().all()
    ]
    content = SimpleReviewPDFGenerator().generate(
        title="Calculation Appendix",
        project_name=project.name,
        rows=rows,
    )
    return _add_pdf_export(
        db,
        project_id=project.id,
        design_run_id=design_run.id,
        doc_code="CALC-APPENDIX",
        document_name="Calculation Appendix",
        content=content,
    )


async def _get_project_and_latest_spec(
    db: AsyncSession,
    project_id: uuid.UUID,
) -> tuple[Project, ProjectSpec]:
    project_result = await db.execute(select(Project).where(Project.id == project_id))
    project = project_result.scalars().first()
    if project is None:
        raise SignoffServiceError(404, "project_not_found", "Project not found")

    spec_result = await db.execute(
        select(ProjectSpec)
        .where(ProjectSpec.project_id == project_id, ProjectSpec.is_latest.is_(True))
        .order_by(ProjectSpec.version.desc())
        .limit(1)
    )
    spec = spec_result.scalars().first()
    if spec is None:
        raise SignoffServiceError(409, "missing_latest_spec", "Project has no latest spec")
    return project, spec


async def _get_latest_run_for_spec(
    db: AsyncSession,
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
) -> DesignRun | None:
    result = await db.execute(
        select(DesignRun)
        .where(DesignRun.project_id == project_id, DesignRun.spec_id == spec_id)
        .order_by(DesignRun.created_at.desc(), DesignRun.id.desc())
        .limit(1)
    )
    return result.scalars().first()


async def _get_signoffs_for_spec(
    db: AsyncSession,
    spec_id: uuid.UUID,
) -> dict[str, SignOff]:
    result = await db.execute(
        select(SignOff)
        .where(SignOff.project_spec_id == spec_id)
        .order_by(SignOff.created_at.desc())
    )
    signoffs: dict[str, SignOff] = {}
    for signoff in result.scalars().all():
        if not signoff.field_path.startswith(SIGNOFF_FIELD_PREFIX):
            continue
        discipline = signoff.field_path.replace(SIGNOFF_FIELD_PREFIX, "", 1)
        signoffs.setdefault(discipline, signoff)
    return signoffs


async def _validation_blockers(
    db: AsyncSession,
    design_run_id: uuid.UUID | None,
    discipline: str,
) -> list[dict[str, Any]]:
    if design_run_id is None:
        return []
    result = await db.execute(
        select(ValidationResult).where(
            ValidationResult.design_run_id == design_run_id,
            ValidationResult.result.in_(("fail", "error")),
        )
    )
    blockers: list[dict[str, Any]] = []
    for row in result.scalars().all():
        details = row.details or {}
        row_discipline = _normalize_optional_discipline(
            str(details.get("discipline") or details.get("target_discipline") or "")
        )
        if row_discipline is None or row_discipline == discipline:
            blockers.append(
                {
                    "validation_result_id": str(row.id),
                    "result": row.result,
                    "details": details,
                }
            )
    return blockers


async def _issued_export_codes(db: AsyncSession, design_run_id: uuid.UUID | None) -> set[str]:
    """Required codes that have a verified file in DB or R2 without reading file bodies."""
    if design_run_id is None:
        return set()
    from sqlalchemy import BigInteger, String, cast, or_

    code = Export.export_metadata["document_code"].astext
    storage = Export.export_metadata["_storage"]
    required = sorted({name for codes in DISCIPLINE_REQUIRED_EXPORTS.values() for name in codes})
    r2_verified = (
        (storage["state"].astext == "verified")
        & (storage["backend"].astext.in_(("r2", "dual")))
        & (storage["export_id"].astext == cast(Export.id, String))
        & (storage["design_run_id"].astext == cast(Export.design_run_id, String))
        & (storage["project_id"].astext == cast(Export.project_id, String))
        & (func.length(storage["sha256"].astext) == 64)
        & (Export.file_size_bytes.is_not(None))
        & (Export.file_size_bytes > 0)
        & (cast(storage["size_bytes"].astext, BigInteger) == Export.file_size_bytes)
    )
    result = await db.execute(
        select(code).distinct().where(
            Export.design_run_id == design_run_id,
            code.in_(required),
            or_(func.octet_length(Export.content) > 0, r2_verified),
        )
    )
    return set(result.scalars().all())


def _missing_export_codes(issued_codes: set[str], discipline: str) -> list[str]:
    return [code for code in DISCIPLINE_REQUIRED_EXPORTS[discipline] if code not in issued_codes]


async def _upsert_discipline_signoff(
    db: AsyncSession,
    spec: ProjectSpec,
    design_run_id: uuid.UUID,
    user_id: uuid.UUID,
    discipline: str,
    license_number: str,
    comment: str,
) -> SignOff:
    field_path = discipline_field_path(discipline)
    result = await db.execute(
        select(SignOff).where(
            SignOff.project_spec_id == spec.id,
            SignOff.field_path == field_path,
            SignOff.role_at_signing == "Design Engineer",
        )
    )
    signoff = result.scalars().first()
    if signoff is None:
        signoff = SignOff(
            project_spec_id=spec.id,
            field_path=field_path,
            role_at_signing="Design Engineer",
        )
        db.add(signoff)
    signoff.signed_by = user_id
    signoff.status = "approved"
    signoff.signed_at = datetime.now(timezone.utc)
    signoff.notes = encode_signoff_notes(
        discipline=discipline,
        license_number=license_number,
        comment=comment,
        event="approved",
        design_run_id=design_run_id,
    )
    await db.flush()
    return signoff


async def _record_signoff_events(
    db: AsyncSession,
    *,
    actor_id: uuid.UUID,
    action: str,
    signoff: SignOff,
    previous_state: dict[str, Any],
    new_state: dict[str, Any],
    metadata: dict[str, Any],
) -> None:
    state_blob = json.dumps(
        {
            "previous_state": previous_state,
            "new_state": new_state,
            "metadata": metadata,
        },
        sort_keys=True,
        default=str,
    )
    signature_hash = hashlib.sha256(state_blob.encode("utf-8")).hexdigest()
    db.add(
        AuditEvent(
            actor_id=actor_id,
            action=action,
            entity_type="bim.sign_offs",
            entity_id=str(signoff.id),
            changes={"previous": previous_state, "new": new_state},
            event_metadata=metadata,
        )
    )
    db.add(
        LiabilityEvent(
            actor_id=actor_id,
            action=action,
            entity_type="bim.sign_offs",
            entity_id=str(signoff.id),
            previous_state=previous_state,
            new_state=new_state,
            signature_hash=signature_hash,
            legal_reference="Thai licensed engineer discipline sign-off",
            event_metadata=metadata,
        )
    )
    await db.flush()


def _serialize_signoff(signoff: SignOff, discipline: str) -> dict[str, Any]:
    notes = decode_signoff_notes(signoff.notes)
    return {
        "id": str(signoff.id),
        "discipline": discipline,
        "status": signoff.status,
        "design_run_id": notes.get("design_run_id"),
        "signed_by": str(signoff.signed_by) if signoff.signed_by else None,
        "signed_at": signoff.signed_at.isoformat() if signoff.signed_at else None,
        "license_number": notes.get("license_number"),
        "comment": notes.get("comment"),
    }


def _regional_review_fields(
    run: DesignRun | None, project_id: uuid.UUID, spec_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """Show the exact draft inputs frozen on this project revision, never today's rates."""
    if run is None or run.status != "completed" or run.spec_id != spec_id or run.project_id != project_id:
        return []

    def record(value: Any) -> dict[str, Any]:
        return value if isinstance(value, dict) else {}

    snapshot = record(run.input_snapshot)
    basis = record(snapshot.get("preliminary_basis"))
    region = record(basis.get("region"))
    if not region or not basis.get("edition") or not basis.get("sha256") or basis.get("status") != "REFERENCE_ONLY":
        return []
    fields: list[dict[str, Any]] = []
    civil = record(snapshot.get("civil"))
    for name, value, unit in (
        ("region", region.get("label_th"), ""),
        ("material_factor", region.get("material_factor"), "×"),
        ("labor_factor", region.get("labor_factor"), "×"),
        ("panel_profile", basis.get("panel_profile"), ""),
        ("foundation_mode", civil.get("foundation_mode"), ""),
        ("regional_bearing_kpa", civil.get("regional_bearing_kpa"), "kPa"),
    ):
        if value is not None:
            fields.append({
                "key": f"regional.{name}", "value": value, "unit": unit, "status": "engineer_only",
                "source": "regional_preliminary", "standard": basis["edition"], "source_ref": basis["sha256"],
            })

    mep = record(snapshot.get("mep_design_basis"))
    rules = record(record(mep.get("effective_rules")).get("electrical"))
    profile = record(mep.get("standard_profile"))
    overrides = record(record(profile.get("rules")).get("electrical"))
    phase = record(snapshot.get("electrical")).get("phases")
    if isinstance(phase, dict):
        phase = phase.get("value")
    for field, unit in (
        ("phases", "เฟส"), ("voltage_ln", "V"), ("voltage_ll", "V"), ("power_factor", ""),
        ("branch_conductor_count_1ph", "เส้น"), ("branch_conductor_count_3ph", "เส้น"),
    ):
        number = phase if field == "phases" else rules.get(field)
        if type(number) not in (int, float):
            continue
        source = "standard_profile" if field in overrides else "system_default"
        fields.append({
            "key": f"run_electrical.{field}", "value": number, "unit": unit, "status": "engineer_only",
            "source": "run_input" if field == "phases" else source,
            "standard": profile.get("name") if field in overrides else None,
            "source_ref": mep.get("design_basis_hash"),
        })
    return fields


def _engineer_only_defaults(spec_json: dict[str, Any]) -> list[dict[str, Any]]:
    """Prefer the compiled field over its legacy default at the same path."""
    legacy = spec_json.get("engineer_defaults")
    fields = {key: {"key": key, "value": value, "status": "engineer_only"}
              for key, value in legacy.items()} if isinstance(legacy, dict) else {}
    for section, entries in spec_json.items():
        if section == "engineer_defaults" or not isinstance(entries, dict):
            continue
        for name, entry in entries.items():
            if not isinstance(entry, dict) or entry.get("is_engineer_only") is not True:
                continue
            key = f"{section}.{name}"
            metadata = {k: entry[k] for k in ("unit", "standard", "source_article", "source", "source_ref") if k in entry}
            fields[key] = {"key": key, "value": entry.get("value"),
                           "status": entry.get("status") or "preliminary", **metadata}
    return [fields[key] for key in sorted(fields)]


def _normalize_optional_discipline(value: str) -> str | None:
    if not value:
        return None
    try:
        return normalize_discipline(value)
    except SignoffServiceError:
        return None


def _ensure_aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


async def _audit_history(db: AsyncSession, project_id: uuid.UUID) -> list[dict[str, Any]]:
    result = await db.execute(
        select(AuditEvent)
        .order_by(AuditEvent.occurred_at.desc())
        .limit(40)
    )
    rows: list[dict[str, Any]] = []
    for row in result.scalars().all():
        metadata = row.event_metadata or {}
        if metadata.get("project_id") != str(project_id):
            continue
        rows.append(
            {
                "time": row.occurred_at.isoformat(),
                "action": row.action,
                "entity": row.entity_type or "",
                "entity_id": row.entity_id or "",
            }
        )
    return rows


async def _signoff_history(db: AsyncSession, spec_id: uuid.UUID) -> list[dict[str, Any]]:
    result = await db.execute(
        select(SignOff).where(SignOff.project_spec_id == spec_id).order_by(SignOff.updated_at.desc())
    )
    return [
        _serialize_signoff(
            row,
            row.field_path.replace(SIGNOFF_FIELD_PREFIX, "", 1)
            if row.field_path.startswith(SIGNOFF_FIELD_PREFIX)
            else row.field_path,
        )
        for row in result.scalars().all()
    ]


async def _validation_summary(db: AsyncSession, design_run_id: uuid.UUID) -> dict[str, int]:
    result = await db.execute(
        select(ValidationResult).where(ValidationResult.design_run_id == design_run_id)
    )
    summary: dict[str, int] = {}
    for row in result.scalars().all():
        summary[row.result] = summary.get(row.result, 0) + 1
    return summary


async def _export_list(db: AsyncSession, design_run_id: uuid.UUID) -> list[dict[str, Any]]:
    result = await db.execute(
        select(
            Export.export_metadata["document_code"].astext.label("code"),
            Export.format, Export.file_size_bytes, Export.exported_at,
        ).where(Export.design_run_id == design_run_id).order_by(Export.exported_at.desc())
    )
    return [
        {
            "code": row.code or "",
            "format": row.format,
            "size": row.file_size_bytes or 0,
            "time": row.exported_at.isoformat() if row.exported_at else "",
        }
        for row in result.all()
    ]
