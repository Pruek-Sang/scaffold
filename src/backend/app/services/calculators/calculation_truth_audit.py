"""Independent manifest-level truth audit for downstream engineering artifacts."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Callable

from app.services.calculators.electrical_document import (
    verify_electrical_evidence_manifest,
)
from app.services.calculators.evidence_contract import (
    QUANTITY_EVIDENCE_SCHEMA_V2,
    authority_review_items,
    verify_evidence_contract,
)
from app.services.calculators.quantity_evidence import (
    verify_quantity_evidence_manifest,
)
from app.services.calculators.sanitary_document import (
    verify_sanitary_evidence_manifest,
)
from app.services.calculators.structural_document import (
    verify_structural_evidence_manifest,
)


SCHEMA = "scaffold.calculation_truth_audit/1"


@dataclass(frozen=True)
class DisciplineCalculationAudit:
    discipline: str
    manifest_schema: str
    manifest_hash: str
    design_basis_hash: str
    formula_count: int
    independent_recompute_status: str
    formula_contract_status: str
    authority_status: str
    errors: tuple[str, ...]
    authority_review_items: tuple[dict[str, str], ...]


def build_calculation_truth_audit(calc_results: dict[str, Any]) -> dict[str, Any]:
    """Audit calculator manifests without accepting renderer-owned values."""

    audit_specs: tuple[
        tuple[str, str, Callable[[dict[str, Any]], list[str]]], ...
    ] = (
        ("electrical", "calculation_evidence_manifest", verify_electrical_evidence_manifest),
        ("sanitary", "calculation_evidence_manifest", verify_sanitary_evidence_manifest),
        ("structural", "calculation_evidence_manifest", verify_structural_evidence_manifest),
        ("boq", "quantity_evidence_manifest", verify_quantity_evidence_manifest),
    )
    source_keys = {
        "electrical": "electrical",
        "sanitary": "sanitary",
        "structural": "civil",
        "boq": "boq",
    }

    results: list[DisciplineCalculationAudit] = []
    all_errors: list[str] = []
    basis_hashes: dict[str, str] = {}
    for discipline, manifest_key, verifier in audit_specs:
        source = calc_results.get(source_keys[discipline])
        manifest = source.get(manifest_key) if isinstance(source, dict) else None
        if not isinstance(manifest, dict):
            error = f"{discipline} evidence manifest is missing"
            all_errors.append(error)
            results.append(
                DisciplineCalculationAudit(
                    discipline=discipline,
                    manifest_schema="",
                    manifest_hash="",
                    design_basis_hash="",
                    formula_count=0,
                    independent_recompute_status="FAIL",
                    formula_contract_status="FAIL",
                    authority_status="UNVERIFIED",
                    errors=(error,),
                    authority_review_items=(),
                )
            )
            continue

        domain_errors = verifier(manifest)
        accepted_schemas = (
            {QUANTITY_EVIDENCE_SCHEMA_V2} if discipline == "boq" else None
        )
        contract_errors = verify_evidence_contract(
            manifest,
            accepted_schemas=accepted_schemas,
        )
        errors = tuple(dict.fromkeys([*domain_errors, *contract_errors]))
        all_errors.extend(f"{discipline}: {error}" for error in errors)
        basis_hash = str(manifest.get("design_basis_hash") or "")
        if basis_hash:
            basis_hashes[discipline] = basis_hash
        else:
            missing_basis = f"{discipline}: design_basis_hash is missing"
            all_errors.append(missing_basis)
            errors = (*errors, "design_basis_hash is missing")
        review_items = tuple(authority_review_items(manifest))
        results.append(
            DisciplineCalculationAudit(
                discipline=discipline,
                manifest_schema=str(manifest.get("schema") or ""),
                manifest_hash=str(manifest.get("manifest_hash") or ""),
                design_basis_hash=basis_hash,
                formula_count=len(
                    [row for row in manifest.get("entries", []) if isinstance(row, dict)]
                ),
                independent_recompute_status="PASS" if not domain_errors else "FAIL",
                formula_contract_status="PASS" if not contract_errors else "FAIL",
                authority_status="NEEDS_REVIEW" if review_items else "VERIFIED",
                errors=errors,
                authority_review_items=review_items,
            )
        )

    distinct_basis_hashes = set(basis_hashes.values())
    if len(distinct_basis_hashes) > 1:
        all_errors.append(
            "design_basis_hash differs across electrical, sanitary, structural and BOQ manifests"
        )
    authority_pending = any(row.authority_review_items for row in results)
    truth_status = "FAIL" if all_errors else "PASS"
    final_status = (
        "FAIL"
        if all_errors
        else "NEEDS_REVIEW"
        if authority_pending
        else "PASS"
    )
    return {
        "schema": SCHEMA,
        "truth_status": truth_status,
        "authority_status": "NEEDS_REVIEW" if authority_pending else "VERIFIED",
        "final_status": final_status,
        "design_basis_hash": (
            next(iter(distinct_basis_hashes))
            if len(distinct_basis_hashes) == 1
            else ""
        ),
        "disciplines": [asdict(row) for row in results],
        "errors": list(dict.fromkeys(all_errors)),
        "units_and_rounding_note": (
            "Unit maps and rounding profiles are verified against the versioned "
            "formula registry before any renderer consumes the values."
        ),
    }
