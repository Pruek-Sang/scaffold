"""Final Phase 28I acceptance aggregator.

Semantic markers remain useful anti-omission evidence, but they can never stand
in for truth, drafting, native AutoCAD, or human editability evidence.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import re
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from itertools import pairwise
from typing import Any, cast

import ezdxf
from ezdxf import bbox
from ezdxf.entities import DXFGraphic, Hatch, LWPolyline, MText, Text
from ezdxf.lldxf.const import STD_SCALES, VSF_NON_RECTANGULAR_CLIPPING, VSF_PERSPECTIVE_MODE
from ezdxf.math import Matrix44
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from shapely.geometry import LineString as ShapeLine, Point as ShapePoint, Polygon as ShapePolygon, box as shape_box, shape
from shapely.ops import unary_union

from app.services.generators.cad_label_width import label_extents, scale_bar_ticks_aligned
from app.services.generators.drawing_conventions import (
    APPID_SCAFFOLD,
    SCALE_BAR_MODEL_LENGTH_M,
    SCALE_BAR_SEGMENTS,
    WET_ROOM_CONTEXT_MARGIN_MM,
)
from app.services.generators.drawing_set_model import drawing_set_semantic_hash
from app.services.generators.sanitary_installation_evidence import (
    CODES as INSTALLATION_CODES, gap_fixtures, installation_points, pending,
)
from app.services.calculators.floor_plate_source import read_floor_plate_region_mm
from app.services.calculators.foundation_source import FOOTING_TOP_BELOW_SLAB_M
from app.services.generators.elevation_pdf_dimension_proof import (
    verify_elevation_pdf_dimension_ink as _verify_elevation_pdf_dimension_ink,
)
from app.services.generators.cad_font_readback import (
    PROFILE_MEMBER, CadFontReadbackError, verify_cad_font_members,
    cad_font_profile_required,
)


class CadProofError(ValueError):
    """Required CAD acceptance proof is missing or violates its data contract."""


def expected_sheet_paper_contract(sheet: Mapping[str, Any]) -> tuple[tuple[float, float], str] | None:
    """Reader-owned standard sizes for explicitly approved source sheet scopes."""
    policy = sheet.get("viewport_policy")
    policy = policy if isinstance(policy, Mapping) else {}
    name = policy.get("paper_format", "A3")
    if name == "A3":
        return (420., 297.), "ISO_full_bleed_A3_(420.00_x_297.00_MM)"
    if (name == "A1" and sheet.get("model_kind") == "roof_plan"
            and policy.get("oversize_fallback") == "hip_six_eave_schedule"
            and policy.get("preferred_scale") == 100
            and tuple(policy.get("allowed_scales") or ()) == (100,)
            and tuple(policy.get("allowed_twists_deg") or ()) == (0,)
            and policy.get("drawing_zone_width_mm") == 821. and policy.get("drawing_zone_height_mm") == 507.
            and all(sheet.get(k) == "1:100" for k in ("scale", "viewport_scale") if k in sheet)
            and sheet.get("viewport_crop_mode") is None):
        return (841., 594.), "ISO_full_bleed_A1_(841.00_x_594.00_MM)"
    if (name == "A0" and sheet.get("model_kind") in {"roof_plan", "building_elevations", "building_section"}
            and policy.get("oversize_fallback") == "declared_multi_level_roof"
            and policy.get("preferred_scale") == 100
            and tuple(policy.get("allowed_scales") or ()) == (100,)
            and tuple(policy.get("allowed_twists_deg") or ()) == (0,)
            and all(sheet.get(key) == "1:100" for key in ("scale", "viewport_scale") if key in sheet)
            and sheet.get("viewport_crop_mode") is None):
        return (1189., 841.), "ISO_full_bleed_A0_(1189.00_x_841.00_MM)"
    scale_fields = [sheet[key] for key in ("scale", "viewport_scale") if key in sheet]
    floor = sheet.get("floor_number")
    full_floor_rcp = (sheet.get("model_kind") == "lighting_rcp"
                      and sheet.get("rcp_annotation_mode") == "full_detail"
                      and type(floor) is int and floor > 0
                      and all(key in sheet and sheet[key] is None for key in (
                          "viewport_crop_mode", "viewport_crop_source_id", "viewport_crop_bounds_mm"))
                      and policy.get("oversize_fallback") == "full_floor_rcp_detail"
                      and policy.get("preferred_scale") == 50
                      and tuple(policy.get("allowed_scales") or ()) == (50,)
                      and bool(scale_fields) and all(value == "1:50" for value in scale_fields))
    rcp_overview = (sheet.get("model_kind") == "lighting_rcp"
                    and sheet.get("rcp_annotation_mode") == "linked_overview"
                    and type(floor) is int and floor > 0
                    and all(key in sheet and sheet[key] is None for key in (
                        "viewport_crop_mode", "viewport_crop_source_id", "viewport_crop_bounds_mm"))
                    and bool(sheet.get("rcp_detail_sheet_ids"))
                    and policy.get("oversize_fallback") == "rcp_linked_overview"
                    and policy.get("preferred_scale") == 50
                    and tuple(policy.get("allowed_scales") or ()) == ()
                    and tuple(policy.get("allowed_twists_deg") or ()) == (0,))
    source_id = sheet.get("viewport_crop_source_id")
    crop = sheet.get("viewport_crop_bounds_mm")
    power_zone_context = (sheet.get("model_kind") == "power_plan"
        and sheet.get("power_annotation_mode") in {"full", "full_detail"}
        and type(floor) is int and floor > 0
        and sheet.get("viewport_crop_mode") == "source_plan_zone"
        and isinstance(source_id, str) and re.fullmatch(fr"F{floor}-POWER-Z0*[1-9][0-9]*", source_id) is not None
        and isinstance(crop, (list, tuple)) and len(crop) == 4
        and all(type(value) in (int, float) and math.isfinite(value) for value in crop)
        and crop[0] < crop[2] and crop[1] < crop[3]
        and policy.get("oversize_fallback") == "power_zone_stair_context"
        and policy.get("preferred_scale") == 50
        and tuple(policy.get("allowed_scales") or ()) == (50,)
        and tuple(policy.get("allowed_twists_deg") or ()) == (0,)
        and bool(scale_fields) and all(value == "1:50" for value in scale_fields))
    room_rcp = (sheet.get("model_kind") == "lighting_rcp"
                and sheet.get("rcp_annotation_mode") == "full_detail"
                and type(floor) is int and floor > 0
                and sheet.get("viewport_crop_mode") == "source_rcp_room"
                and isinstance(source_id, str) and bool(source_id.strip())
                and isinstance(crop, (list, tuple)) and len(crop) == 4
                and all(type(value) in (int, float) and math.isfinite(value) for value in crop)
                and crop[0] < crop[2] and crop[1] < crop[3]
                and policy.get("oversize_fallback") == "rcp_room_detail"
                and policy.get("preferred_scale") == 50
                and tuple(policy.get("allowed_scales") or ()) == (50,)
                and tuple(policy.get("allowed_twists_deg") or ()) == (0,)
                and bool(scale_fields) and all(value == "1:50" for value in scale_fields))
    if (full_floor_rcp or rcp_overview or room_rcp or power_zone_context) and name in ("A2", "A1", "A0"):
        sizes = {"A2": (594., 420.), "A1": (841., 594.), "A0": (1189., 841.)}
        width, height = sizes[name]
        return (width, height), f"ISO_full_bleed_{name}_({width:.2f}_x_{height:.2f}_MM)"
    if name == "A2":
        power_overview = (sheet.get("model_kind") == "power_plan"
                          and sheet.get("power_annotation_mode") == "linked_overview"
                          and not sheet.get("viewport_crop_mode")
                          and policy.get("preferred_scale") == 100
                          and tuple(policy.get("allowed_scales") or ()) == (100,))
        source_id = sheet.get("viewport_crop_source_id")
        full_wet_room = (sheet.get("model_kind") == "wet_room_detail"
                         and sheet.get("viewport_crop_mode") == "source_wet_room"
                         and isinstance(source_id, str) and bool(source_id.strip())
                         and "viewport_crop_bounds_mm" in sheet
                         and sheet["viewport_crop_bounds_mm"] is None
                         and policy.get("oversize_fallback") == "one_wet_room_per_detail"
                         and policy.get("preferred_scale") == 25
                         and tuple(policy.get("allowed_scales") or ()) == (25,)
                         and bool(scale_fields) and all(value == "1:25" for value in scale_fields))
        if "requested_scale" in sheet or "display_scale" in sheet:
            # The printed diagram remains NTS while the viewport uses a finite fit.
            viewport_scale = sheet.get("viewport_scale")
            sld_declares_nts = (sheet.get("requested_scale") == sheet.get("display_scale") == "NTS"
                               and sheet.get("scale", "NTS") == "NTS"
                               and isinstance(viewport_scale, str)
                               and re.fullmatch(r"1:[1-9][0-9]*", viewport_scale) is not None
                               and sheet.get("viewport_twist_deg") == 0)
        else:
            sld_declares_nts = bool(scale_fields) and all(value == "NTS" for value in scale_fields)
        sld_summary = (sheet.get("model_kind") == "electrical_single_line_diagram"
                       and sld_declares_nts
                       and sheet.get("viewport_crop") is None
                       and all(key in sheet and sheet[key] is None for key in (
                           "viewport_crop_mode", "viewport_crop_source_id", "viewport_crop_bounds_mm"))
                       and policy.get("oversize_fallback") == "fail_closed"
                       and policy.get("preferred_scale") is None
                       and tuple(policy.get("allowed_scales") or ()) == ()
                       and tuple(policy.get("allowed_twists_deg") or ()) == (0,))
        if power_overview or full_wet_room or sld_summary:
            return (594., 420.), "ISO_full_bleed_A2_(594.00_x_420.00_MM)"
    return None


SCHEMA = "scaffold.cad_acceptance_verdict/1"
MINIMUM_DRAFTING_SCORE = 80.0
REQUIRED_TRUTH_SCORE = 100.0
DISCIPLINE_TRUTH_SCHEMA = "scaffold.cad_discipline_truth/1"
_FORBIDDEN_PROXY_ENTITY_TYPES = {
    "DWFUNDERLAY",
    "IMAGE",
    "OLEFRAME",
    "PDFUNDERLAY",
    "UNDERLAY",
}
_VISIBLE_UUID_PATTERN = re.compile(
    r"(?<![0-9A-F])(?:[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12})(?![0-9A-F])",
    re.IGNORECASE,
)
_VISIBLE_DIGEST_PATTERN = re.compile(r"(?<![0-9A-F])[0-9A-F]{16,}(?![0-9A-F])", re.IGNORECASE)
_EXPECTED_ID_KEYS = {
    "architecture": {"rooms": "room_id", "openings": "opening_id"},
    "electrical": {"circuits": "circuit_id"},
    "sanitary": {"fixtures": "fixture_id", "routes": "route_id"},
}
_ALLOWED_SOURCE_LAYER_PREFIXES = {
    # The architectural package carries the site/civil context sheet.  C-*
    # source layers are therefore allowed only when their projected entities
    # are still tagged with the architecture discipline and source sheet.
    "architecture": ("A-", "C-", "X-"),
    "electrical": ("A-", "E-", "X-"),
    # The v2 discipline package renders plumbing on P-* and structural on S-*.
    # ``source_layer`` preserves legacy floor-DXF provenance (S-* plumbing and
    # C-* structural) during the one-release transition, so both source and
    # target prefixes are legitimate lineage values here.
    "sanitary": ("A-", "P-", "S-", "X-"),
    "structural": ("A-", "S-", "C-", "X-"),
}
_REQUIRED_TITLEBLOCK_ATTRIBUTES = {
    "PROJECT_CODE",
    "PROJECT_NAME",
    "SHEET_NUMBER",
    "DRAWING_TITLE",
    "SCALE",
    "AUDIT_TAG",
    "DESIGN_RUN_ID",
    "EXPORT_ID",
    "SOURCE_STATUS",
    "LOD_STATUS",
}
_REQUIRED_CONTRACT_XDATA = {
    "cad_sheet_id",
    "discipline",
    "drawing_model_hash",
    "project_id",
    "spec_id",
    "design_run_id",
    "export_id",
    "spec_version",
    "formula_manifest",
    "standards_versions",
}
_ELECTRICAL_EXACT_FIELDS: dict[str, str] = {
    "circuit_id": "text",
    "circuit_no": "int",
    "description": "text",
    "load_type": "text",
    "phase": "text",
    "poles": "int",
    "load_va": "float",
    "demand_load_va": "float",
    "current_a": "float",
    "breaker_type": "text",
    "breaker_a": "float",
    "ic_ka": "float",
    "wire_size_mm2": "float",
    "conductor_count": "int",
    "ground_wire_mm2": "float",
    "wire_label": "text",
    "conduit_label": "text",
    "conduit_size_mm": "float",
    "route_length_m": "optional_float",
    "voltage_drop_pct": "optional_float",
    "demand_factor": "float",
    "rcd_type": "text",
    "requires_rcd": "bool",
    "source_status": "text",
}
_SANITARY_FIXTURE_EXACT_FIELDS: dict[str, str] = {
    "fixture_id": "text",
    "fixture_type": "text",
    "room_id": "text",
    "drain_size_mm": "float",
    "supply_size_mm": "float",
    "vent_size_mm": "float",
    "dfu": "float",
    "wsfu": "float",
    "slope_label": "text",
    "source_status": "text",
}
_SANITARY_ROUTE_EXACT_FIELDS: dict[str, str] = {
    "route_id": "text",
    "route_type": "text",
    "diameter_mm": "float",
    "slope_percent": "optional_float",
    "fixture_id": "optional_text",
    "material": "text",
    "direction_label": "text",
    "floor_number": "optional_int",
    "start_floor_number": "optional_int",
    "end_floor_number": "optional_int",
    "source_status": "text",
}


@dataclass(frozen=True)
class CadGateResult:
    gate: str
    verdict: str
    score: float | None = None
    reasons: tuple[str, ...] = ()
    evidence_refs: tuple[str, ...] = ()

    @classmethod
    def pass_(
        cls,
        gate: str,
        *,
        score: float | None = None,
        evidence_refs: Sequence[str] = (),
    ) -> CadGateResult:
        return cls(
            gate=gate,
            verdict="PASS",
            score=score,
            evidence_refs=tuple(evidence_refs),
        )

    @classmethod
    def fail(
        cls,
        gate: str,
        *reasons: str,
        score: float | None = None,
        evidence_refs: Sequence[str] = (),
    ) -> CadGateResult:
        return cls(
            gate=gate,
            verdict="FAIL",
            score=score,
            reasons=tuple(reason for reason in reasons if reason),
            evidence_refs=tuple(evidence_refs),
        )

    @classmethod
    def needs_evidence(
        cls,
        gate: str,
        *reasons: str,
        score: float | None = None,
    ) -> CadGateResult:
        return cls(
            gate=gate,
            verdict="NEEDS_EVIDENCE",
            score=score,
            reasons=tuple(reason for reason in reasons if reason),
        )


@dataclass(frozen=True)
class CadDraftingSheetResult:
    sheet_id: str
    score: float
    category_scores: Mapping[str, float]
    evidence_refs: tuple[str, ...] = ()


@dataclass(frozen=True)
class CadAcceptanceVerdict:
    schema: str
    verdict: str
    semantic_presence_score: float | None
    gate_results: tuple[CadGateResult, ...]
    drafting_sheets: tuple[CadDraftingSheetResult, ...]
    blocking_gates: tuple[str, ...]
    failure_reasons: tuple[str, ...]
    unverified_items: tuple[str, ...]

    def to_payload(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "verdict": self.verdict,
            "semantic_presence_score": self.semantic_presence_score,
            "gate_results": [asdict(result) for result in self.gate_results],
            "drafting_sheets": [
                {
                    "sheet_id": sheet.sheet_id,
                    "score": sheet.score,
                    "category_scores": dict(sheet.category_scores),
                    "evidence_refs": list(sheet.evidence_refs),
                }
                for sheet in self.drafting_sheets
            ],
            "blocking_gates": list(self.blocking_gates),
            "failure_reasons": list(self.failure_reasons),
            "unverified_items": list(self.unverified_items),
        }


def _drafting_gate(
    sheets: tuple[CadDraftingSheetResult, ...],
) -> CadGateResult:
    if not sheets:
        return CadGateResult.needs_evidence(
            "drafting",
            "No rendered-sheet drafting evidence was supplied.",
        )
    failures: list[str] = []
    for sheet in sheets:
        if sheet.score < MINIMUM_DRAFTING_SCORE:
            failures.append(
                f"{sheet.sheet_id}: sheet score {sheet.score:g} is below 80"
            )
        if not sheet.category_scores:
            failures.append(f"{sheet.sheet_id}: category scores are missing")
            continue
        for category, score in sorted(sheet.category_scores.items()):
            if score < MINIMUM_DRAFTING_SCORE:
                failures.append(
                    f"{sheet.sheet_id}: {category} score {score:g} is below 80"
                )
    if failures:
        return CadGateResult.fail(
            "drafting",
            *failures,
            score=min(sheet.score for sheet in sheets),
        )
    return CadGateResult.pass_(
        "drafting",
        score=min(sheet.score for sheet in sheets),
        evidence_refs=tuple(
            reference
            for sheet in sheets
            for reference in sheet.evidence_refs
        ),
    )


def aggregate_cad_acceptance(
    *,
    semantic_presence: CadGateResult | None,
    truth: CadGateResult | None,
    drafting_sheets: Sequence[CadDraftingSheetResult],
    native: CadGateResult | None,
    human: CadGateResult | None,
    hard_failures: Sequence[str] = (),
) -> CadAcceptanceVerdict:
    """Aggregate independent gates without averaging away a hard failure."""

    sheets = tuple(drafting_sheets)
    drafting = _drafting_gate(sheets)
    required: tuple[tuple[str, CadGateResult | None], ...] = (
        ("truth", truth),
        ("drafting", drafting),
        ("native", native),
        ("human", human),
    )
    results: list[CadGateResult] = []
    blocking: list[str] = []
    failures = [reason for reason in hard_failures if reason]
    unverified: list[str] = []

    if semantic_presence is not None:
        results.append(semantic_presence)

    for gate_name, result in required:
        if result is None:
            result = CadGateResult.needs_evidence(
                gate_name,
                f"{gate_name} evidence is missing",
            )
        if (gate_name == "truth" and result.verdict == "PASS"
                and (result.score is None or result.score < REQUIRED_TRUTH_SCORE)):
            result = CadGateResult.fail(
                "truth",
                "Truth gate must prove 100% exact parity.",
                score=result.score,
                evidence_refs=result.evidence_refs,
            )
        results.append(result)
        if result.verdict != "PASS":
            blocking.append(gate_name)
            if result.verdict == "FAIL":
                failures.extend(result.reasons or (f"{gate_name} gate failed",))
            else:
                unverified.extend(
                    result.reasons or (f"{gate_name} evidence is missing",)
                )

    if hard_failures:
        blocking.append("hard_failures")

    verdict = "FAIL" if failures else "NEEDS_EVIDENCE" if blocking else "PASS"
    semantic_score = semantic_presence.score if semantic_presence is not None else None
    return CadAcceptanceVerdict(
        schema=SCHEMA,
        verdict=verdict,
        semantic_presence_score=semantic_score,
        gate_results=tuple(results),
        drafting_sheets=sheets,
        blocking_gates=tuple(dict.fromkeys(blocking)),
        failure_reasons=tuple(failures),
        unverified_items=tuple(unverified),
    )


def _json_mapping(bundle: Mapping[str, bytes], path: str) -> Mapping[str, Any]:
    content = bundle.get(path)
    if content is None:
        raise ValueError(f"Required CAD proof is missing: {path}")
    try:
        payload = json.loads(content)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"CAD proof is not valid JSON: {path}") from exc
    if not isinstance(payload, Mapping):
        raise CadProofError(f"CAD proof must be an object: {path}")
    return payload


def _proof_bytes(
    archive: zipfile.ZipFile,
    *,
    path: str,
    expected_sha256: str,
) -> bytes:
    if not path or path not in archive.namelist():
        raise ValueError(f"Required CAD proof is missing: {path or '<empty path>'}")
    content = archive.read(path)
    actual_sha256 = hashlib.sha256(content).hexdigest()
    if not expected_sha256 or actual_sha256 != expected_sha256:
        raise ValueError(
            f"CAD proof hash mismatch for {path}: "
            f"expected {expected_sha256 or '<missing>'}, got {actual_sha256}"
        )
    return content


def _proof_json(content: bytes, *, path: str) -> Mapping[str, Any]:
    try:
        payload = json.loads(content)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"CAD proof is not valid JSON: {path}") from exc
    if not isinstance(payload, Mapping):
        raise CadProofError(f"CAD proof must be an object: {path}")
    return payload


def _semantic_ids(
    rows: Sequence[object],
    *keys: str,
) -> list[str]:
    values: set[str] = set()
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        value = next((row.get(key) for key in keys if row.get(key)), None)
        if value is not None:
            values.add(str(value))
    return sorted(values)


def _point_rows(value: object) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return points
    for point in value:
        if (
            isinstance(point, Sequence)
            and not isinstance(point, (str, bytes))
            and len(point) >= 2
        ):
            try:
                points.append((float(point[0]), float(point[1])))
            except (TypeError, ValueError):
                continue
    return points


def _bounds(points: Sequence[tuple[float, float]]) -> dict[str, float] | None:
    if not points:
        return None
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    min_x = min(xs)
    min_y = min(ys)
    max_x = max(xs)
    max_y = max(ys)
    return {
        "min_x": min_x,
        "min_y": min_y,
        "max_x": max_x,
        "max_y": max_y,
        "width": max_x - min_x,
        "depth": max_y - min_y,
    }


def _wet_core_side(floor: Mapping[str, Any]) -> str:
    rooms = floor.get("rooms")
    room_rows = rooms if isinstance(rooms, list) else []
    reference_bounds = _bounds(_point_rows(floor.get("footprint")))
    if reference_bounds is None:
        # Some valid DrawingSets do not claim a first-class footprint. Room
        # polygons are still source-bound geometry and provide an honest frame
        # for checking whether the requested wet-core variant was materialized.
        reference_bounds = _bounds(
            [
                point
                for room in room_rows
                if isinstance(room, Mapping)
                for point in _point_rows(room.get("boundary_vertices"))
            ]
        )
    if reference_bounds is None:
        return "unknown"
    center_x = (reference_bounds["min_x"] + reference_bounds["max_x"]) / 2.0
    room_sides: set[str] = set()
    for room in room_rows:
        if not isinstance(room, Mapping):
            continue
        room_type = str(room.get("room_type") or room.get("type") or "").lower()
        if room_type not in {"bathroom", "toilet", "wc", "restroom"}:
            continue
        room_bounds = _bounds(_point_rows(room.get("boundary_vertices")))
        if room_bounds is None:
            room_sides.add("unknown")
            continue
        room_center_x = (room_bounds["min_x"] + room_bounds["max_x"]) / 2.0
        if room_center_x < center_x - 1.0:
            room_sides.add("left")
        elif room_center_x > center_x + 1.0:
            room_sides.add("right")
        else:
            room_sides.add("center")
    if not room_sides:
        return "none"
    if len(room_sides) == 1:
        return next(iter(room_sides))
    return "mixed"


def extract_cad_package_truth_facts(package_bytes: bytes) -> dict[str, Any]:
    """Recompute spatial/count facts from the exact CAD ZIP proof bytes.

    This is an acceptance oracle, not a renderer. It rejects proof hash,
    lineage, model-hash, ID-set, and count drift before returning facts used by
    live variation tests.
    """

    try:
        archive = zipfile.ZipFile(io.BytesIO(package_bytes))
    except (OSError, zipfile.BadZipFile) as exc:
        raise ValueError("CAD package is not a readable ZIP archive") from exc
    with archive:
        if "manifest.json" not in archive.namelist():
            raise ValueError("CAD package is missing manifest.json")
        manifest = _proof_json(archive.read("manifest.json"), path="manifest.json")
        drawing_manifest = manifest.get("drawing_set")
        package_manifest = manifest.get("cad_package_contract")
        if not isinstance(drawing_manifest, Mapping) or not isinstance(
            package_manifest, Mapping
        ):
            raise CadProofError("CAD manifest is missing drawing/package proof bindings")

        drawing_paths = drawing_manifest.get("proofs")
        drawing_hashes = drawing_manifest.get("proof_hashes")
        package_paths = package_manifest.get("proofs")
        package_hashes = package_manifest.get("proof_hashes")
        if not all(
            isinstance(value, Mapping)
            for value in (drawing_paths, drawing_hashes, package_paths, package_hashes)
        ):
            raise ValueError("CAD manifest proof paths/hashes are incomplete")
        drawing_paths = cast(Mapping[str, Any], drawing_paths)
        drawing_hashes = cast(Mapping[str, Any], drawing_hashes)
        package_paths = cast(Mapping[str, Any], package_paths)
        package_hashes = cast(Mapping[str, Any], package_hashes)

        proof_specs = {
            "drawing_model": (
                str(drawing_paths.get("model") or ""),
                str(drawing_hashes.get("model") or ""),
            ),
            "package_contract": (
                str(package_paths.get("package_contract") or ""),
                str(package_hashes.get("package_contract") or ""),
            ),
            "truth_manifest": (
                str(package_paths.get("truth_manifest") or ""),
                str(package_hashes.get("truth_manifest") or ""),
            ),
        }
        proof_payloads: dict[str, Mapping[str, Any]] = {}
        proof_sha256: dict[str, str] = {}
        for name, (path, expected_sha256) in proof_specs.items():
            content = _proof_bytes(
                archive,
                path=path,
                expected_sha256=expected_sha256,
            )
            proof_payloads[name] = _proof_json(content, path=path)
            proof_sha256[name] = hashlib.sha256(content).hexdigest()

    drawing_model = proof_payloads["drawing_model"]
    package_contract = proof_payloads["package_contract"]
    truth_manifest = proof_payloads["truth_manifest"]
    model_hashes = {
        str(drawing_manifest.get("model_hash") or ""),
        str(drawing_model.get("model_hash") or ""),
        str(package_contract.get("drawing_model_hash") or ""),
        str(truth_manifest.get("drawing_model_hash") or ""),
    }
    if len(model_hashes) != 1 or "" in model_hashes:
        raise ValueError(f"CAD drawing model hash drift: {sorted(model_hashes)}")
    drawing_model_hash = next(iter(model_hashes))

    expected_lineage = {
        key: str(manifest.get(key) or "")
        for key in ("project_id", "spec_id", "design_run_id", "export_id")
    }
    for proof_name, payload in proof_payloads.items():
        lineage = payload.get("lineage")
        if not isinstance(lineage, Mapping):
            raise CadProofError(f"{proof_name} is missing lineage")
        actual_lineage = {key: str(lineage.get(key) or "") for key in expected_lineage}
        if actual_lineage != expected_lineage:
            raise ValueError(
                f"CAD lineage drift in {proof_name}: "
                f"expected {expected_lineage}, got {actual_lineage}"
            )

    composition = drawing_model.get("composition")
    if not isinstance(composition, Mapping):
        raise CadProofError("DrawingSet proof is missing composition")
    floors_value = composition.get("floors")
    floors = [row for row in floors_value if isinstance(row, Mapping)] if isinstance(floors_value, list) else []
    floor_numbers = sorted({int(row.get("floor_number") or 0) for row in floors})
    declared_floor_counts = {
        int(manifest.get("floor_count") or 0),
        int(composition.get("floor_count") or 0),
        len(floor_numbers),
    }
    if len(declared_floor_counts) != 1 or 0 in declared_floor_counts:
        raise ValueError(
            f"CAD floor-count drift: {sorted(declared_floor_counts)}"
        )

    floor_rooms: list[Mapping[str, Any]] = [
        room
        for floor in floors
        for room in _rows(floor.get("rooms"))
    ]
    floor_openings: list[Mapping[str, Any]] = [
        opening
        for floor in floors
        for opening in _rows(floor.get("openings"))
    ]
    collections = {
        "rooms": _semantic_ids(floor_rooms, "id"),
        "openings": _semantic_ids(floor_openings, "id"),
        "circuits": _semantic_ids(
            _rows(composition.get("devices")),
            "circuit_id",
        ),
        "fixtures": _semantic_ids(
            _rows(composition.get("fixtures")),
            "fixture_id",
            "plumbing_fixture_id",
            "id",
        ),
        "routes": _semantic_ids(
            _rows(composition.get("routes")),
            "source_route_id",
            "route_id",
        ),
    }
    truth_id_sets = truth_manifest.get("exact_id_sets")
    truth_counts = truth_manifest.get("exact_counts")
    if not isinstance(truth_id_sets, Mapping) or not isinstance(
        truth_counts, Mapping
    ):
        raise CadProofError("CAD truth manifest is missing exact IDs/counts")
    for collection_name, ids in collections.items():
        expected_ids = sorted(str(value) for value in truth_id_sets.get(collection_name, []))
        if ids != expected_ids:
            raise ValueError(
                f"CAD {collection_name} ID drift: expected {expected_ids}, got {ids}"
            )
        if int(truth_counts.get(collection_name, -1)) != len(ids):
            raise ValueError(
                f"CAD {collection_name} count drift: "
                f"expected {truth_counts.get(collection_name)}, got {len(ids)}"
            )

    coordinate = package_contract.get("coordinate_system")
    if not isinstance(coordinate, Mapping):
        raise CadProofError("CAD package contract is missing coordinate_system")
    file_rows = package_contract.get("files")
    target_files = sorted(
        str(row.get("file_name"))
        for row in file_rows if isinstance(row, Mapping) and row.get("file_name")
    ) if isinstance(file_rows, list) else []
    manifest_targets = sorted(
        str(value) for value in package_manifest.get("target_files", [])
    )
    if target_files != manifest_targets:
        raise ValueError(
            f"CAD discipline target drift: expected {manifest_targets}, got {target_files}"
        )

    floor_geometry = [
        {
            "floor_number": int(floor.get("floor_number") or 0),
            "footprint": floor.get("footprint") or [],
            "rooms": [
                {
                    "id": str(room.get("id") or ""),
                    "room_type": str(room.get("room_type") or room.get("type") or ""),
                    "boundary_vertices": room.get("boundary_vertices") or [],
                }
                for room in _rows(floor.get("rooms"))
            ],
        }
        for floor in sorted(floors, key=lambda row: int(row.get("floor_number") or 0))
    ]
    floor_geometry_hash = hashlib.sha256(
        json.dumps(
            floor_geometry,
            sort_keys=True,
            ensure_ascii=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    site_boundary = composition.get("site_boundary")
    site_vertices = (
        _point_rows(site_boundary.get("vertices"))
        if isinstance(site_boundary, Mapping)
        else []
    )
    site_bounds = _bounds(site_vertices)
    spatial_contract_hash = hashlib.sha256(
        json.dumps(
            {
                "coordinate_system": dict(coordinate),
                "floor_geometry": floor_geometry,
                "site_boundary": site_vertices,
            },
            sort_keys=True,
            ensure_ascii=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    bathroom_count = sum(
        str(room.get("room_type") or room.get("type") or "").lower()
        in {"bathroom", "toilet", "wc", "restroom"}
        for room in floor_rooms
    )
    return {
        "schema": "scaffold.cad_package_truth_facts/1",
        "package_sha256": hashlib.sha256(package_bytes).hexdigest(),
        "proof_sha256": proof_sha256,
        "drawing_model_hash": drawing_model_hash,
        "floor_geometry_hash": floor_geometry_hash,
        "spatial_contract_hash": spatial_contract_hash,
        "coordinate_contract": dict(coordinate),
        "floor_count": len(floor_numbers),
        "floor_numbers": floor_numbers,
        "room_count": len(collections["rooms"]),
        "bathroom_count": bathroom_count,
        "wet_core_side_by_floor": {
            str(int(floor.get("floor_number") or 0)): _wet_core_side(floor)
            for floor in floors
        },
        "site_boundary_bbox_mm": site_bounds,
        "target_files": target_files,
        "exact_counts": {key: len(value) for key, value in collections.items()},
        "source_status": str(drawing_model.get("source_status") or ""),
    }


def _xdata_mapping(entity: Any) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        tags = entity.get_xdata(APPID_SCAFFOLD)
    except (AttributeError, ezdxf.DXFValueError):
        return values
    for tag in tags:
        if int(getattr(tag, "code", 0)) != 1000:
            continue
        value = str(getattr(tag, "value", ""))
        delimiter = "=" if "=" in value else ":" if ":" in value else None
        if delimiter is None:
            continue
        key, raw = value.split(delimiter, 1)
        if key and raw:
            values[key] = raw
    return values


def _xdata_markers(entity: Any) -> set[str]:
    try:
        tags = entity.get_xdata(APPID_SCAFFOLD)
    except (AttributeError, ezdxf.DXFValueError):
        return set()
    return {
        str(tag.value)
        for tag in tags
        if int(getattr(tag, "code", 0)) == 1000
        and "=" not in str(tag.value)
        and ":" not in str(tag.value)
    }


def _layout_text(layout: Any) -> tuple[str, ...]:
    values: list[str] = []
    for entity in layout:
        if entity.dxftype() == "TEXT":
            values.append(str(entity.dxf.get("text", "")))
        elif entity.dxftype() == "MTEXT":
            values.append(str(entity.text))
    return tuple(values)


def paper_project_label(value: str) -> str:
    """Abbreviate generated keys only in the printed project name and code."""
    value = _VISIBLE_UUID_PATTERN.sub(lambda match: match[0][:8].upper(), value)
    return _VISIBLE_DIGEST_PATTERN.sub(
        lambda match: match[0][:8].upper() if len(match[0]) in (32, 40, 64) else match[0], value,
    )


def _visible_layout_identity_values(layout: Any) -> tuple[str, ...]:
    """Return human-visible paper-space strings, excluding hidden attributes.

    Full lineage remains required in title-block attributes and XDATA, but it
    must not leak into the plotted sheet where a reviewer needs readable
    drafting identifiers rather than database keys.
    """

    values: list[str] = []
    for entity in layout:
        if int(entity.dxf.get("invisible", 0)):
            continue
        if entity.dxftype() == "TEXT":
            values.append(str(entity.dxf.get("text", "")))
        elif entity.dxftype() == "MTEXT":
            values.append(str(entity.text))
        elif entity.dxftype() == "INSERT":
            for attribute in entity.attribs:
                if int(attribute.dxf.get("invisible", 0)):
                    continue
                values.append(str(attribute.dxf.get("text", "")))
    return tuple(values)


def _expected_file_contracts(
    package_contract: Mapping[str, Any],
) -> dict[str, Mapping[str, Any]]:
    contracts: dict[str, Mapping[str, Any]] = {}
    for row in package_contract.get("files", []):
        if not isinstance(row, Mapping):
            continue
        file_name = str(row.get("file_name") or "")
        if file_name:
            contracts[file_name] = row
    return contracts


def _manifest_file_rows(manifest: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    package = manifest.get("cad_package_contract")
    if not isinstance(package, Mapping):
        return {}
    rows: dict[str, Mapping[str, Any]] = {}
    for row in package.get("discipline_files", []):
        if not isinstance(row, Mapping):
            continue
        file_name = str(row.get("file_name") or "")
        if file_name:
            rows[file_name] = row
    return rows


def _record_check(
    checks: list[dict[str, Any]],
    errors: list[str],
    *,
    name: str,
    passed: bool,
    error: str,
    evidence: Mapping[str, Any] | None = None,
) -> None:
    checks.append(
        {
            "check": name,
            "pass": passed,
            "evidence": dict(evidence or {}),
        }
    )
    if not passed:
        errors.append(error)


def _verify_package_support_files(
    *,
    package_contract: Mapping[str, Any],
    package_meta: Mapping[str, Any],
    proof_paths: Mapping[str, Any],
    lineage: Mapping[str, str],
    drawing_model_hash: str,
    bundle: Mapping[str, bytes],
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    schema = package_contract.get("schema")
    _record_check(checks, errors, name="cad_package_contract_schema",
                  passed=schema in {"scaffold.cad_package_contract/1", "scaffold.cad_package_contract/2"}
                  and package_meta.get("schema") == schema,
                  error="CAD package contract schema is unknown or differs from manifest")
    requires_font = schema == "scaffold.cad_package_contract/2" or cad_font_profile_required(package_meta, bundle)
    if requires_font:
        font_evidence: dict[str, object] = {}
        font_error = ""
        try:
            font_evidence = verify_cad_font_members(bundle)
        except CadFontReadbackError as error:
            font_error = str(error)
        declared = package_meta.get("font_profile")
        body = bundle.get(PROFILE_MEMBER)
        linked = (isinstance(declared, Mapping) and declared.get("proof") == PROFILE_MEMBER
                  and declared.get("profile_id") == "sarabun-regular-1.000"
                  and body is not None and declared.get("sha256") == hashlib.sha256(body).hexdigest())
        _record_check(checks, errors, name="canonical_cad_font_readback",
                      passed=bool(font_evidence) and linked,
                      error=font_error or "CAD font profile is missing or not linked to delivered bytes",
                      evidence={"font_readback": font_evidence, "manifest_linked": linked})
    required = {
        str(value)
        for value in package_contract.get("required_package_files", [])
        if str(value)
    }
    missing = sorted(required - set(bundle))
    _record_check(
        checks,
        errors,
        name="required_package_file_set",
        passed=bool(required) and not missing,
        error=f"CAD package is missing required support files: {missing}",
        evidence={"required": sorted(required), "missing": missing},
    )

    standards_root = bundle.get("standards-report.json")
    standards_proof = bundle.get(str(proof_paths.get("standards_report") or ""))
    _record_check(
        checks,
        errors,
        name="standards_report_root_proof_identity",
        passed=standards_root is not None and standards_root == standards_proof,
        error="Root standards-report.json differs from the hashed standards proof",
    )

    trace_content = bundle.get("cross-artifact-trace.json")
    trace_ok = False
    trace_evidence: dict[str, Any] = {}
    if trace_content is not None:
        try:
            trace = json.loads(trace_content)
            declared_hash = str(trace.pop("trace_hash", ""))
            recomputed_hash = hashlib.sha256(
                json.dumps(
                    trace,
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=True,
                ).encode("utf-8")
            ).hexdigest()
            entries = trace.get("entries")
            trace_lineage = trace.get("lineage")
            trace_ok = (
                trace.get("schema") == "scaffold.cad_cross_artifact_trace/1"
                and isinstance(trace_lineage, Mapping)
                and all(str(trace_lineage.get(key) or "") == value for key, value in lineage.items())
                and trace.get("drawing_model_hash") == drawing_model_hash
                and isinstance(entries, list)
                and bool(entries)
                and all(
                    isinstance(entry, Mapping)
                    and entry.get("semantic_id")
                    and entry.get("cad_targets")
                    for entry in entries
                )
                and declared_hash == recomputed_hash
            )
            trace_evidence = {
                "entry_count": len(entries) if isinstance(entries, list) else 0,
                "declared_hash": declared_hash,
                "recomputed_hash": recomputed_hash,
                "status": trace.get("status"),
            }
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            trace_evidence = {"parse_error": str(exc)}
    _record_check(
        checks,
        errors,
        name="cad_cross_artifact_trace_integrity",
        passed=trace_ok,
        error="CAD cross-artifact trace is missing, unlinked, empty, or hash-invalid",
        evidence=trace_evidence,
    )

    gap_pdf = bundle.get("assumptions-and-gaps.pdf")
    gap_pdf_ok = False
    gap_pdf_evidence: dict[str, Any] = {}
    if gap_pdf is not None:
        try:
            reader = PdfReader(io.BytesIO(gap_pdf))
            extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
            gap_pdf_ok = (
                bool(reader.pages)
                and "NOT FOR CONSTRUCTION" in extracted
                and lineage["design_run_id"] in extracted
                and drawing_model_hash in extracted
            )
            gap_pdf_evidence = {
                "page_count": len(reader.pages),
                "text_chars": len(extracted),
            }
        except (PyPdfError, ValueError, TypeError, OSError, KeyError, IndexError, OverflowError) as exc:
            gap_pdf_evidence = {"parse_error": str(exc)}
    _record_check(
        checks,
        errors,
        name="assumptions_and_gaps_pdf_integrity",
        passed=gap_pdf_ok,
        error="Assumptions/gaps PDF is missing, unreadable, or lacks package lineage/watermark",
        evidence=gap_pdf_evidence,
    )

    support_manifest = package_meta.get("support_files")
    support_rows = (
        support_manifest.get("files")
        if isinstance(support_manifest, Mapping)
        else None
    )
    support_ok = isinstance(support_rows, list) and bool(support_rows)
    support_evidence: list[dict[str, Any]] = []
    if isinstance(support_rows, list):
        for row in support_rows:
            if not isinstance(row, Mapping):
                support_ok = False
                continue
            path = str(row.get("package_path") or "")
            content = bundle.get(path)
            actual_sha = hashlib.sha256(content).hexdigest() if content is not None else ""
            signature_ok = bool(
                content
                and (
                    (path.endswith(".dws") and content.startswith(b"AC10"))
                    or (
                        path.endswith(".ctb")
                        and content.startswith(b"PIAFILEVERSION_2.0,CTBVER1")
                    )
                )
            )
            row_ok = (
                content is not None
                and actual_sha == str(row.get("sha256") or "")
                and len(content) == int(row.get("bytes") or 0)
                and signature_ok
            )
            support_ok = support_ok and row_ok
            support_evidence.append(
                {
                    "path": path,
                    "sha256": actual_sha,
                    "bytes": len(content) if content is not None else 0,
                    "pass": row_ok,
                }
            )
    _record_check(
        checks,
        errors,
        name="native_cad_support_assets",
        passed=support_ok,
        error="DWS/CTB support assets are missing, hash-invalid, or not native formats",
        evidence={"files": support_evidence},
    )


def _exact_semantic_ids(document: Any, key: str) -> set[str]:
    return {
        value
        for entity in document.modelspace()
        if (value := _xdata_mapping(entity).get(key))
    }


def _rows(value: Any) -> list[Mapping[str, Any]]:
    if not isinstance(value, list):
        return []
    return [row for row in value if isinstance(row, Mapping)]


def _expected_by_semantic_id(
    rows: Sequence[Mapping[str, Any]],
    id_key: str,
    field_names: Sequence[str],
) -> tuple[dict[str, Mapping[str, Any]], list[str]]:
    expected: dict[str, Mapping[str, Any]] = {}
    conflicts: list[str] = []
    for row in rows:
        semantic_id = str(row.get(id_key) or "")
        if not semantic_id:
            continue
        previous = expected.get(semantic_id)
        if previous is not None and any(
            previous.get(field_name) != row.get(field_name)
            for field_name in field_names
        ):
            conflicts.append(semantic_id)
            continue
        expected[semantic_id] = row
    return expected, sorted(set(conflicts))


def _typed_equal(expected: Any, actual: str | None, kind: str) -> bool:
    optional = kind.startswith("optional_")
    base_kind = kind.removeprefix("optional_")
    if expected is None or (optional and expected == ""):
        return actual in (None, "")
    if actual is None:
        return False
    try:
        if base_kind == "float":
            return abs(float(expected) - float(actual)) <= 1e-6
        if base_kind == "int":
            return int(expected) == int(actual)
        if base_kind == "bool":
            normalized = str(actual).strip().lower()
            if normalized not in {"true", "false"}:
                return False
            return bool(expected) is (normalized == "true")
    except (TypeError, ValueError):
        return False
    return str(expected) == actual


def _actual_field_name(expected_field: str) -> str:
    return {
        "route_type": "type",
    }.get(expected_field, expected_field)


def _verify_exact_entity_fields(
    *,
    document: Any,
    file_name: str,
    composition_rows: Sequence[Mapping[str, Any]],
    marker: str | Sequence[str],
    id_key: str,
    field_types: Mapping[str, str],
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    markers = {marker} if isinstance(marker, str) else set(marker)
    marker_label = "/".join(sorted(markers))
    expected, conflicts = _expected_by_semantic_id(
        composition_rows,
        id_key,
        tuple(field_types),
    )
    _record_check(
        checks,
        errors,
        name=f"{file_name}:{id_key}:source_model_consistency",
        passed=not conflicts,
        error=f"{file_name} source model has conflicting rows for {id_key}: {conflicts}",
        evidence={"conflicting_ids": conflicts},
    )
    actual: dict[str, list[dict[str, str]]] = {}
    for entity in document.modelspace():
        if not (_xdata_markers(entity) & markers):
            continue
        data = _xdata_mapping(entity)
        semantic_id = data.get(id_key)
        if semantic_id:
            actual.setdefault(semantic_id, []).append(data)

    _record_check(
        checks,
        errors,
        name=f"{file_name}:{id_key}:exact_field_entity_set",
        passed=set(actual) == set(expected),
        error=(
            f"{file_name} {marker_label} entity set differs: "
            f"missing={sorted(set(expected) - set(actual))}, "
            f"unexpected={sorted(set(actual) - set(expected))}"
        ),
        evidence={
            "expected_ids": sorted(expected),
            "actual_ids": sorted(actual),
        },
    )
    mismatches: list[dict[str, Any]] = []
    for semantic_id in sorted(set(expected) & set(actual)):
        expected_row = expected[semantic_id]
        for entity_index, data in enumerate(actual[semantic_id]):
            for field_name, kind in field_types.items():
                expected_value = expected_row.get(field_name)
                actual_value = data.get(_actual_field_name(field_name))
                if not _typed_equal(expected_value, actual_value, kind):
                    mismatches.append(
                        {
                            "id": semantic_id,
                            "entity_index": entity_index,
                            "field": field_name,
                            "expected": expected_value,
                            "actual": actual_value,
                        }
                    )
    _record_check(
        checks,
        errors,
        name=f"{file_name}:{id_key}:exact_fields",
        passed=not mismatches,
        error=f"{file_name} exact {marker_label} fields differ: {mismatches[:8]}",
        evidence={
            "semantic_id_count": len(expected),
            "entity_copy_count": sum(map(len, actual.values())),
            "mismatches": mismatches[:20],
        },
    )


def _rotate_to_wcs(
    x: float,
    y: float,
    building_rotation_deg: float,
) -> tuple[float, float]:
    """Apply a clockwise north-bearing to source-local plan coordinates."""

    angle = math.radians(-building_rotation_deg)
    cosine = math.cos(angle)
    sine = math.sin(angle)
    return (
        x * cosine - y * sine,
        x * sine + y * cosine,
    )


def _verify_structural_footings(
    *, document: Any, file_name: str, composition: Mapping[str, Any],
    building_rotation_deg: float, tolerance_mm: float,
    checks: list[dict[str, Any]], errors: list[str],
) -> None:
    """Compare real closed ink to source-corner geometry, independently of DXF drawing."""
    civil_v2 = composition.get("structural_v2")
    group = civil_v2 if isinstance(civil_v2, Mapping) else composition.get("footings")
    if group is civil_v2 and isinstance(civil_v2, Mapping):
        building_rotation_deg = 0.0
    sources = _rows(group.get("footings")) if isinstance(group, Mapping) else []
    source_ids = [str(row.get("id") or row.get("footing_id") or "") for row in sources]
    contours: dict[str, list[Any]] = {}
    labels: dict[str, list[Any]] = {}
    for entity in document.modelspace():
        markers = _xdata_markers(entity)
        for marker, collection in (("STRUCTURAL_FOOTING_SOURCE", contours),
                                   ("STRUCTURAL_FOOTING_LABEL", labels)):
            if marker in markers:
                collection.setdefault(_xdata_mapping(entity).get("footing_id", ""), []).append(entity)
    drawable = [row for row in sources if all(
        isinstance(row.get(key), (int, float)) and not isinstance(row[key], bool)
        and math.isfinite(row[key]) for key in ("x_mm", "y_mm", "width_mm", "length_mm"))
        and row["width_mm"] > 0 and row["length_mm"] > 0]
    expected_ids = {str(row.get("id") or row.get("footing_id") or "") for row in drawable}
    identity_ok = (len(source_ids) == len(set(source_ids)) and all(source_ids)
                   and set(contours) == expected_ids and set(labels) == expected_ids
                   and all(len(values) == 1 for values in (*contours.values(), *labels.values())))
    _record_check(checks, errors, name=f"{file_name}:structural_footing_identity",
        passed=identity_ok, error=f"{file_name} footing source/contour/label IDs missing, duplicated or unexpected",
        evidence={"source_ids": source_ids, "expected_drawable_ids": sorted(expected_ids),
                  "contours": {key: len(value) for key, value in contours.items()},
                  "labels": {key: len(value) for key, value in labels.items()}})
    for row in drawable:
        identity = str(row.get("id") or row.get("footing_id") or "")
        x, y, width, length = (float(row[key]) for key in ("x_mm", "y_mm", "width_mm", "length_mm"))
        expected = [_rotate_to_wcs(px, py, building_rotation_deg) for px, py in
                    ((x, y), (x+width, y), (x+width, y+length), (x, y+length))]
        candidates = contours.get(identity, [])
        parts = _plan_symbol_parts(candidates[0]) if len(candidates) == 1 else ()
        entity = parts[0] if len(parts) == 1 else None
        actual = [(float(p[0]), float(p[1])) for p in entity.get_points("xy")] if (
            entity is not None and entity.dxftype() == "LWPOLYLINE") else []
        corner_error = None
        if len(actual) == 4:
            # Accept both windings and any start vertex, not a crossing corner permutation.
            corner_error = min(max(max(abs(a-b) for a, b in zip(point, target, strict=True))
                for point, target in zip(order[start:]+order[:start], expected, strict=True))
                for order in (actual, list(reversed(actual))) for start in range(4))
        closed_straight = bool(entity is not None and entity.dxftype() == "LWPOLYLINE"
                               and entity.closed and not entity.has_arc)
        _record_check(checks, errors, name=f"{file_name}:structural_footing_contour:{identity}",
            passed=closed_straight and corner_error is not None and corner_error <= tolerance_mm,
            error=f"{file_name} footing {identity} contour differs from source corner geometry: {actual} != {expected}",
            evidence={"actual_corners_mm": actual, "expected_corners_mm": expected,
                      "maximum_corner_error_mm": corner_error, "closed_straight": closed_straight})
        expected_center = _rotate_to_wcs(x+width/2, y+length/2, building_rotation_deg)
        candidates = labels.get(identity, [])
        label = candidates[0] if len(candidates) == 1 else None
        actual_center = tuple(label.dxf.insert)[:2] if label is not None and label.dxftype() == "TEXT" else None
        _record_check(checks, errors, name=f"{file_name}:structural_footing_label:{identity}",
            passed=actual_center is not None and all(abs(a-b) <= tolerance_mm for a, b in
                                                    zip(actual_center, expected_center, strict=True))
            and (not isinstance(civil_v2, Mapping) or (label is not None and label.dxf.text == identity)),
            error=f"{file_name} footing {identity} label anchor differs from source center",
            evidence={"actual_anchor_mm": actual_center, "expected_anchor_mm": expected_center})

    if isinstance(civil_v2, Mapping):
        _verify_pile_centres(document, file_name, civil_v2, tolerance_mm, checks, errors)
        _verify_civil_v2_column_and_beam_outlines(
            document=document, file_name=file_name, source=civil_v2,
            tolerance_mm=tolerance_mm, checks=checks, errors=errors,
        )


_PLAN_SYMBOL_MARKERS = frozenset({
    "OPENING", "STRUCTURAL_COLUMN_SOURCE", "STRUCTURAL_FOOTING_SOURCE", "ARCH_DETAIL",
    "RCP_LIGHT", "RCP_SWITCH", "GRID", "WCS_NORTH",
})


def _plan_symbol_parts(entity: Any) -> tuple[Any, ...]:
    """Read plan symbol ink in WCS without exploding or modifying shared block definitions."""
    if entity.dxftype() != "INSERT" or _PLAN_SYMBOL_MARKERS.isdisjoint(_xdata_markers(entity)):
        return (entity,)
    if entity.block() is None:
        return ()
    tags = list(entity.get_xdata(APPID_SCAFFOLD))
    parts = tuple(entity.virtual_entities())
    if "GRID" in _xdata_markers(entity):
        # The visible axis name is a property of the grid head.
        parts += tuple(attribute.copy() for attribute in entity.attribs if not attribute.is_invisible)
    for part in parts:
        if part.dxf.layer == "0":
            part.dxf.layer = entity.dxf.layer
        role = list(part.get_xdata(APPID_SCAFFOLD)) if part.has_xdata(APPID_SCAFFOLD) else []
        part.set_xdata(APPID_SCAFFOLD, [*tags, *(tag for tag in role if tag not in tags)])
    return parts


def _verify_pile_centres(
    document: Any, file_name: str, source: Mapping[str, Any], tolerance_mm: float,
    checks: list[dict[str, Any]], errors: list[str],
) -> None:
    """Check both visible diagonals against each projected centre, including their parent cap."""
    expected = {(str(cap["id"]), str(pile["id"])): (pile, float(cap["pile_size_mm"]) / 2)
                for cap in _rows(source.get("footings")) for pile in _rows(cap.get("pile_centres"))}
    actual: dict[tuple[str, str], list[Any]] = {}
    for entity in document.modelspace():
        if "STRUCTURAL_PILE_CENTRE" in _xdata_markers(entity):
            tags = _xdata_mapping(entity)
            actual.setdefault((tags.get("footing_id", ""), tags.get("pile_id", "")), []).append(entity)
    if not expected and not actual:
        return
    invalid = set(expected).symmetric_difference(actual)
    for key, (pile, half) in expected.items():
        strokes = actual.get(key, [])
        x, y = float(pile["x_mm"]), float(pile["y_mm"])
        signs = set()
        for line in strokes:
            if (line.dxftype() != "LINE" or line.dxf.layer != "S-FOOT" or line.dxf.get("invisible", 0)
                    or _xdata_mapping(line).get("cad_sheet_id") != "S-101"):
                continue
            a, b = sorted((line.dxf.start, line.dxf.end), key=lambda point: point.x)
            sign = 1 if b.y > a.y else -1
            if (math.dist(a, (x - half, y - sign * half, 0.0)) <= tolerance_mm
                    and math.dist(b, (x + half, y + sign * half, 0.0)) <= tolerance_mm):
                signs.add(sign)
        if len(strokes) != 2 or signs != {-1, 1}:
            invalid.add(key)
    _record_check(checks, errors, name=f"{file_name}:civil_v2_pile_centres",
                  passed=not invalid, error=f"{file_name}: Civil V2 pile centre marks differ from source",
                  evidence={"expected": len(expected), "rendered": len(actual),
                            "mismatches": [list(key) for key in sorted(invalid)]})


def _verify_civil_v2_column_and_beam_outlines(
    *, document: Any, file_name: str, source: Mapping[str, Any],
    tolerance_mm: float, checks: list[dict[str, Any]], errors: list[str],
) -> None:
    for collection, layer, marker, id_key in (
        ("columns", "S-COLS", "STRUCTURAL_COLUMN_SOURCE", "column_id"),
        ("beams", "S-BEAM", "STRUCTURAL_BEAM_SOURCE", "beam_id"),
        ("ring_beams", "S-BEAM-ROOF", "STRUCTURAL_RING_SOURCE", "beam_id"),
    ):
        actual: dict[str, list[Any]] = {}
        labels: dict[str, list[Any]] = {}
        roof = collection == "ring_beams"
        for entity in document.modelspace():
            markers = _xdata_markers(entity)
            if marker in markers:
                actual.setdefault(_xdata_mapping(entity).get(id_key, ""), []).append(entity)
            if roof and "STRUCTURAL_RING_LABEL" in markers:
                labels.setdefault(_xdata_mapping(entity).get(id_key, ""), []).append(entity)
        if roof and collection not in source and not actual and not labels:
            continue
        rows = _rows(source.get(collection))
        identities = [str(row[id_key]) for row in rows]
        _record_check(checks, errors, name=f"{file_name}:civil_v2_{collection}_identities",
                      passed=(set(actual) == set(identities) and len(set(identities)) == len(identities)
                              and (not roof or set(labels) == set(identities))),
                      error=f"{file_name}: Civil V2 {collection} identities differ from the frozen source",
                      evidence={"source_count": len(identities), "rendered_count": len(actual)})
        for row, identity in zip(rows, identities, strict=True):
            entities = actual.get(identity, [])
            error = None
            valid = False
            if len(entities) == 1:
                ref = entities[0]
                parts = _plan_symbol_parts(ref) if collection == "columns" else (ref,)
                entity = parts[0] if len(parts) == 1 else None
                floor = row.get("floor_number", source["ground_floor"])
                is_upper = floor != source["ground_floor"]
                expected_layer = f"{layer}-F{floor}" if is_upper else layer
                expected_sheet = "S-110" if roof else f"S-{100 + floor:03d}" if is_upper else "S-101"
                tags = _xdata_mapping(ref)
                valid = (entity is not None and entity.dxftype() == "LWPOLYLINE"
                         and entity.closed and not entity.has_arc
                         and ref.dxf.layer == entity.dxf.layer == expected_layer
                         and tags.get("cad_sheet_id") == expected_sheet
                         and (not is_upper or tags.get("floor_number") == str(floor)))
                if valid and roof:
                    captions = labels.get(identity, [])
                    label = captions[0] if len(captions) == 1 else None
                    valid = (label is not None and label.dxftype() == "TEXT"
                             and label.dxf.text == row["code"] == tags.get("beam_code")
                             and tags.get("top_z_mm") == str(row["top_z_mm"])
                             and tags.get("depth_mm") == str(row["depth_mm"])
                             and label.dxf.layer == "S-ANNO-ROOF"
                             and _xdata_mapping(label).get("cad_sheet_id") == expected_sheet
                             and label.dxf.height > 0 and not _annotation_ink_hidden(document, label)
                             and not _annotation_ink_hidden(document, ref))
                if valid and ref.dxftype() == "INSERT":
                    valid = (ref.mcount == 1 and not _annotation_ink_hidden(document, ref)
                             and not _annotation_ink_hidden(document, entity))
                if valid and entity is not None:
                    xy = [(float(p.x), float(p.y)) for p in entity.vertices_in_wcs()]
                    if collection == "columns":
                        cx, cy = float(row["x_mm"]), float(row["y_mm"])
                        width, depth = float(row["section_width_mm"]), float(row["section_depth_mm"])
                        expected = [(cx + sx * width / 2.0, cy + sy * depth / 2.0)
                                    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                    else:
                        x1, y1, x2, y2, width = (float(row[key]) for key in
                                                ("start_x_mm", "start_y_mm", "end_x_mm", "end_y_mm", "width_mm"))
                        length = math.hypot(x2 - x1, y2 - y1)
                        ux, uy = (y2 - y1) / length, (x1 - x2) / length
                        expected = [(x + sign * width * ux / 2.0, y + sign * width * uy / 2.0)
                                    for x, y in ((x1, y1), (x2, y2)) for sign in (-1, 1)]
                    if len(xy) == 4:
                        error = max(min(math.dist(target, point) for point in xy) for target in expected)
            _record_check(checks, errors, name=f"{file_name}:civil_v2_{collection}:{identity}",
                          passed=valid and error is not None and error <= tolerance_mm,
                          error=f"{file_name}: Civil V2 {collection} member {identity} differs from its outline"
                                + (" or roof label" if roof else ""),
                          evidence={"maximum_corner_error_mm": error, "entities": len(entities)})


def _verify_device_coordinates(
    *,
    document: Any,
    file_name: str,
    devices: Sequence[Mapping[str, Any]],
    tolerance_mm: float,
    building_rotation_deg: float,
    checks: list[dict[str, Any]],
    errors: list[str],
    contract: Mapping[str, Any] | None = None,
    composition: Mapping[str, Any] | None = None,
) -> None:
    expected: dict[str, set[tuple[float, float]]] = {}
    expected_devices: dict[str, tuple[float, float]] = {}
    expected_panels: dict[str, Mapping[str, Any]] = {}
    for row in devices:
        circuit_id = str(row.get("circuit_id") or "")
        is_panel = row.get("device_type") == "distribution_panel"
        if not circuit_id and not is_panel:
            continue
        position = _rotate_to_wcs(float(row.get("x_mm") or 0.0), float(row.get("y_mm") or 0.0), building_rotation_deg)
        if circuit_id:
            expected.setdefault(circuit_id, set()).add(position)
        device_id = str(row.get("id") or row.get("device_id") or "")
        if device_id:
            expected_devices[device_id] = position
            if is_panel:
                expected_panels[device_id] = row
    actual: dict[str, set[tuple[float, float]]] = {}
    actual_devices: dict[str, set[tuple[float, float]]] = {}
    actual_panels: set[str] = set()
    actual_panel_views: set[tuple[str, str]] = set()
    panel_errors: list[str] = []
    for entity in document.modelspace():
        markers = _xdata_markers(entity)
        if entity.dxftype() == "INSERT" and "DEVICE" in markers:
            point = entity.dxf.insert
        elif markers & {"RCP_LIGHT", "RCP_SWITCH"} and entity.dxftype() in {"CIRCLE", "INSERT"}:
            point = entity.dxf.center if entity.dxftype() == "CIRCLE" else entity.dxf.insert
        else:
            continue
        data = _xdata_mapping(entity)
        circuit_id = str(data.get("circuit_id") or "")
        is_panel = data.get("type") == "distribution_panel"
        if not circuit_id and not is_panel:
            continue
        position = (float(point.x), float(point.y))
        if circuit_id:
            actual.setdefault(circuit_id, set()).add(position)
        device_id = str(data.get("device_id") or "")
        if device_id:
            actual_devices.setdefault(device_id, set()).add(position)
        if is_panel:
            source = expected_panels.get(device_id)
            sheet = data.get("cad_sheet_id") or ""
            detail = re.fullmatch(r"E-201-Z(\d{2})", sheet)
            valid_layer = entity.dxf.layer == (
                f"E-POWER-F1-PWRZONE{detail.group(1)}" if detail else "E-POWER-F1-PWR"
            )
            view = (device_id, sheet)
            if (source is None or view in actual_panel_views or circuit_id or source.get("floor_number") != 1
                    or (sheet != "E-201" and detail is None) or not valid_layer
                    or data.get("semantic_type") != "panel_bus"
                    or str(source.get("host_wall_segment_id") or "") != data.get("host_wall_segment_id")):
                panel_errors.append(f"{device_id or 'MISSING'}:{sheet or 'MISSING'}")
            actual_panel_views.add(view)
            if sheet == "E-201":
                actual_panels.add(device_id)
    # Independent views can differ by floating transform roundoff (~1e-12 mm).
    # Normalize only the set cardinality, far below the 1 mm contract; compare
    # every raw per-device coordinate below, including all copies of that ID.
    def unique_position_count(points: set[tuple[float, float]]) -> int:
        return len({(round(x, 6), round(y, 6)) for x, y in points})

    circuit_counts = [{"circuit_id": circuit_id,
                       "expected_unique_positions": unique_position_count(expected[circuit_id]),
                       "actual_unique_positions": unique_position_count(actual.get(circuit_id, set())),
                       "actual_raw_positions": len(actual.get(circuit_id, set()))}
                      for circuit_id in sorted(expected)]
    passed = set(actual) == set(expected) and all(
        unique_position_count(expected[circuit_id]) == unique_position_count(actual[circuit_id])
        and all(
            any(
                abs(source[0] - target[0]) <= tolerance_mm
                and abs(source[1] - target[1]) <= tolerance_mm
                for target in actual[circuit_id]
            )
            for source in expected[circuit_id]
        )
        for circuit_id in expected
    )
    mismatched_devices = [device_id for device_id, source in expected_devices.items()
                          if not actual_devices.get(device_id) or any(
                              abs(source[0] - target[0]) > tolerance_mm
                              or abs(source[1] - target[1]) > tolerance_mm
                              for target in actual_devices[device_id])]
    unexpected_devices = sorted(set(actual_devices) - set(expected_devices)) if expected_devices else []
    if expected_devices:
        passed = passed and not mismatched_devices and not unexpected_devices
    if expected_panels or actual_panels:
        _record_check(
            checks, errors, name=f"{file_name}:electrical_main_panel_source",
            passed=not panel_errors and actual_panels == expected_panels.keys(),
            error=f"{file_name} distribution panel does not match the saved floor-one wall host",
            evidence={"expected": sorted(expected_panels), "actual": sorted(actual_panels),
                      "sheet_views": sorted(actual_panel_views), "invalid": panel_errors},
        )
    _record_check(
        checks,
        errors,
        name=f"{file_name}:electrical_device_coordinate_parity",
        passed=passed,
        error=f"{file_name} electrical device positions differ from DrawingSet by more than {tolerance_mm:g} mm",
        evidence={
            "expected_circuits": len(expected),
            "actual_circuits": len(actual),
            "expected_devices": len(expected_devices),
            "actual_devices": len(actual_devices),
            "mismatched_device_ids": mismatched_devices,
            "unexpected_device_ids": unexpected_devices,
            "circuit_position_counts": circuit_counts,
            "set_cardinality_precision_mm": .000001,
            "tolerance_mm": tolerance_mm,
        },
    )

    if contract is not None:
        _verify_power_zone_coverage(
            document=document, file_name=file_name, devices=devices, contract=contract,
            building_rotation_deg=building_rotation_deg, tolerance_mm=tolerance_mm,
            checks=checks, errors=errors,
            composition=composition,
        )


def _verify_power_zone_coverage(
    *, document: Any, file_name: str, devices: Sequence[Mapping[str, Any]],
    contract: Mapping[str, Any], building_rotation_deg: float, tolerance_mm: float,
    checks: list[dict[str, Any]], errors: list[str],
    composition: Mapping[str, Any] | None = None,
) -> None:
    """Read actual full device views; zone metadata cannot replace plotted ink."""
    devices = [row for row in devices
               if row.get("device_type") not in {"light", "light_fixture", "lighting_fixture", "ceiling_light"}
               and not (isinstance(row.get("properties"), Mapping)
                        and row["properties"].get("render_scope") == "electrical_sld")]
    sheets = [row for row in _rows(contract.get("sheets")) if row.get("model_kind") == "power_plan"]
    zones = [row for row in sheets if row.get("viewport_crop_mode") == "source_plan_zone"]
    _verify_linked_power_overviews(document=document, file_name=file_name, devices=devices,
                                  sheets=sheets, checks=checks, errors=errors,
                                  composition=composition, building_rotation_deg=building_rotation_deg)
    # Independent source-size requirement: deleting every zone declaration
    # cannot disable coverage on a floor that cannot fit the physical1:50 bay.
    for floor_row in _rows((composition or {}).get("floors")):
        floor = floor_row.get("floor_number")
        if not any(row.get("floor_number") == floor for row in devices):
            continue
        points = [point for room in _rows(floor_row.get("rooms"))
                  for point in _point_rows(room.get("boundary_vertices"))]
        if not points:
            continue
        world = [_rotate_to_wcs(x, y, building_rotation_deg) for x, y in points]
        width = max(p[0] for p in world) - min(p[0] for p in world)
        height = max(p[1] for p in world) - min(p[1] for p in world)
        # Reviewer-owned A3 power bay:400x210 minus45mm sides/20+32mm bands,
        #1.05 plotting padding. Do not use the producer's zone placement algorithm.
        required_zone = width * 1.05 > 310 * 50 or height * 1.05 > 158 * 50
        _record_check(checks, errors, name=f"{file_name}:floor_{floor}:power_zone_requirement",
                      passed=not required_zone or any(row.get("floor_number") == floor for row in zones),
                      error=f"{file_name} floor{floor} source requires enlarged1:50 power zones",
                      evidence={"required": required_zone, "source_wcs_width_mm": width,
                                "source_wcs_height_mm": height})
    if not zones:
        return
    invalid_floors = [str(row.get("sheet_id")) for row in zones
                      if not isinstance(row.get("floor_number"), int)
                      or isinstance(row.get("floor_number"), bool)]
    if invalid_floors:
        _record_check(checks, errors, name=f"{file_name}:power_zone_floor_authority",
                      passed=False, error=f"Power zones have invalid source floors: {invalid_floors}")
        return
    groups: dict[tuple[str, str], list[Any]] = {}
    for entity in document.modelspace().query("INSERT"):
        data = _xdata_mapping(entity)
        if "DEVICE" in _xdata_markers(entity) and data.get("device_id"):
            groups.setdefault((data.get("cad_sheet_id", ""), data["device_id"]), []).append(entity)

    def bounds(entity: Any) -> tuple[float, float, float, float] | None:
        extents = bbox.extents([entity], fast=False)
        return ((extents.extmin.x, extents.extmin.y, extents.extmax.x, extents.extmax.y)
                if extents.has_data else None)

    for floor in sorted({int(row["floor_number"]) for row in zones}):
        issues = []
        required = {str(row.get("id") or row.get("device_id")) for row in devices
                    if row.get("floor_number") == floor}
        overviews = [row for row in sheets if row.get("floor_number") == floor
                     and row.get("viewport_crop_mode") is None]
        source_bounds = {}
        if len(overviews) != 1:
            issues.append("requires exactly one whole-floor power overview")
        else:
            overview_id = str(overviews[0]["sheet_id"])
            actual_ids = {identity for sheet_id, identity in groups if sheet_id == overview_id}
            if actual_ids != required:
                issues.append(f"{overview_id}: overview source inventory differs")
            for identity in required:
                rows = groups.get((overview_id, identity), [])
                if len(rows) != 1 or (footprint := bounds(rows[0])) is None:
                    issues.append(f"{overview_id}/{identity}: missing/duplicate/unresolved source footprint")
                elif (failure := _sanitary_part_plot_failure(document, rows[0], overview_id)) is not None:
                    issues.append(f"{overview_id}/{identity}: {failure}")
                else:
                    source_bounds[identity] = footprint
        covered = set()
        for sheet in zones:
            if sheet.get("floor_number") != floor:
                continue
            sheet_id = str(sheet["sheet_id"])
            crop = sheet.get("viewport_crop_bounds_mm")
            try:
                crop = tuple(float(value) for value in crop) if isinstance(crop, (list, tuple)) else None
            except (TypeError, ValueError, OverflowError):
                crop = None
            if (not isinstance(crop, (list, tuple)) or len(crop) != 4
                    or not all(math.isfinite(value) for value in crop)
                    or crop[0] >= crop[2] or crop[1] >= crop[3]
                    or not sheet.get("viewport_crop_source_id")):
                issues.append(f"{sheet_id}: unresolved source crop")
                continue
            corners = [_rotate_to_wcs(float(x), float(y), building_rotation_deg)
                       for x in (crop[0], crop[2]) for y in (crop[1], crop[3])]
            world_crop = (min(p[0] for p in corners), min(p[1] for p in corners),
                          max(p[0] for p in corners), max(p[1] for p in corners))
            expected = {identity for identity, box in source_bounds.items()
                        if world_crop[0] <= box[0] and world_crop[1] <= box[1]
                        and box[2] <= world_crop[2] and box[3] <= world_crop[3]}
            actual = {identity for parent, identity in groups if parent == sheet_id}
            if actual != expected:
                issues.append(f"{sheet_id}: missing={sorted(expected-actual)} unexpected/partial={sorted(actual-expected)}")
            viewports = ([view for view in document.layout(sheet_id).query("VIEWPORT") if view.dxf.id > 1]
                         if sheet_id in document.layouts.names() else [])
            if (len(viewports) != 1 or viewports[0].dxf.height <= 0
                    or abs(viewports[0].dxf.view_height / viewports[0].dxf.height - 50) > 1e-6):
                issues.append(f"{sheet_id}: actual enlarged-zone scale must be1:50")
                continue
            for identity in actual:
                rows = groups[(sheet_id, identity)]
                if len(rows) != 1 or identity not in expected:
                    issues.append(f"{sheet_id}/{identity}: duplicate/unexpected device view")
                    continue
                footprint = bounds(rows[0])
                if footprint is None or any(abs(a-b) > tolerance_mm for a, b in
                    zip(footprint, source_bounds[identity], strict=True)):
                    issues.append(f"{sheet_id}/{identity}: device footprint differs from overview")
                elif (failure := _sanitary_part_plot_failure(document, rows[0], sheet_id)) is not None:
                    issues.append(f"{sheet_id}/{identity}: {failure}")
                else:
                    covered.add(identity)
        _record_check(checks, errors, name=f"{file_name}:floor_{floor}:power_zone_device_coverage",
                      passed=bool(required) and not issues and covered == required,
                      error=f"{file_name} floor{floor} power zone coverage FAIL: {issues}; missing={sorted(required-covered)}",
                      evidence={"required_ids": sorted(required), "covered_ids": sorted(covered),
                                "failures": issues, "tolerance_mm": tolerance_mm})


def _verify_linked_power_overviews(
    *, document: Any, file_name: str, devices: Sequence[Mapping[str, Any]],
    sheets: Sequence[Mapping[str, Any]], checks: list[dict[str, Any]], errors: list[str],
    composition: Mapping[str, Any] | None = None, building_rotation_deg: float = 0.0,
) -> None:
    """A compact overview earns its naming exception from actual enlarged ink."""
    from app.services.generators.cad_rendered_drafting_gate import (
        _active_viewport, _entity_bounds, _entity_text,
        _power_device_annotation_errors, _visible_viewport_entities,
    )

    # Reviewer-owned vocabulary: do not consult the renderer's symbol registry.
    vocabulary = {
        "receptacle": ("outlet", "Receptacle outlet"), "outlet": ("outlet", "Receptacle outlet"),
        "switch": ("switch", "Switch"), "light_switch": ("switch", "Switch"),
        "air_conditioner": ("ac_unit", "Air-conditioning unit"), "ac_unit": ("ac_unit", "Air-conditioning unit"),
        "water_heater": ("water_heater", "Water heater"), "water_pump": ("water_pump", "Water pump"),
        "pump": ("water_pump", "Water pump"),
        "distribution_panel": ("panel_bus", "Panel bus"),
        "ventilation_fan": ("exhaust_fan", "Exhaust fan"),
        "ev_charger": ("ev_charger", "EV charger"), "solar_inverter": ("solar_inverter", "Solar inverter"),
        "electrical_load": ("electrical_load", "Electrical load"),
    }
    known = {str(row.get("sheet_id")): row for row in sheets}
    source_enlarged_floors = set()
    for row in _rows((composition or {}).get("floors")):
        points = [_rotate_to_wcs(x, y, building_rotation_deg)
                  for room in _rows(row.get("rooms"))
                  for x, y in _point_rows(room.get("boundary_vertices"))]
        if points and (1.05*(max(p[0] for p in points)-min(p[0] for p in points)) > 310*50
                       or 1.05*(max(p[1] for p in points)-min(p[1] for p in points)) > 158*50):
            source_enlarged_floors.add(row.get("floor_number"))

    def plotted_paper_ink(entity: Any) -> bool:
        if entity.dxf.layer not in document.layers:
            return False
        layer = document.layers.get(entity.dxf.layer)
        color = entity.dxf.get("true_color", layer.dxf.get("true_color"))
        box = _entity_bounds(entity)
        return (not entity.dxf.get("invisible", 0) and not layer.is_off() and not layer.is_frozen()
                and bool(layer.dxf.get("plot", 1)) and color != 0xFFFFFF
                and entity.transparency < 1 and layer.transparency < 1
                and box is not None and 0 <= box[0] <= box[2] <= float(entity.get_layout().dxf.paper_width)
                and 0 <= box[1] <= box[3] <= float(entity.get_layout().dxf.paper_height))

    def plotted_paper(entity: Any) -> bool:
        height = float(entity.dxf.char_height if entity.dxftype() == "MTEXT" else entity.dxf.height)
        return (plotted_paper_ink(entity) and math.isfinite(height) and height >= 2.5-.001
                and float(entity.dxf.get("rotation", 0)) % 360 == 0)

    for sheet in sheets:
        sheet_id = str(sheet.get("sheet_id"))
        layout = document.layout(sheet_id) if sheet_id in document.layouts.names() else None
        marked = [row for row in layout or ()
                  if _xdata_markers(row) & {"POWER_OVERVIEW_LEGEND", "POWER_OVERVIEW_LINK"}]
        canonical_floor = {"E-201": 1, "E-202": 2}.get(sheet_id)
        overview_view = _active_viewport(layout) if layout is not None else None
        source_rows = [row for row in devices if canonical_floor is not None
                       and row.get("floor_number") == canonical_floor]
        actual_names = {(data.get("device_id"), _entity_text(entity))
                        for entity in layout or () if entity.dxftype() in {"TEXT", "MTEXT"}
                        and (data := _xdata_mapping(entity)).get("device_label_field") == "name"
                        and plotted_paper(entity)}
        full_names_on_overview = bool(source_rows) and all(
            (str(row.get("id") or row.get("device_id")), vocabulary.get(str(row.get("device_type")), (None, None))[1])
            in actual_names for row in source_rows)
        actual_scale = (float(overview_view.dxf.view_height)/float(overview_view.dxf.height)
                        if overview_view is not None and float(overview_view.dxf.height) > 0 else 0.0)
        # A code-only reduced overview needs the approved enlarged proof even
        # after all optional mode/legend declarations have been erased.
        derived_obligation = (bool(source_rows) and not full_names_on_overview
                              and (canonical_floor in source_enlarged_floors or actual_scale > 50+1e-6))
        if sheet.get("power_annotation_mode") != "linked_overview" and not marked and not derived_obligation:
            continue
        issues: list[str] = []
        floor = sheet.get("floor_number")
        if (not isinstance(floor, int) or isinstance(floor, bool) or floor not in (1, 2)
                or sheet_id != f"E-2{floor:02d}" or sheet.get("viewport_crop_mode") is not None):
            issues.append(f"{sheet_id}: linked mode is restricted to E-201/E-202 whole-floor overviews")
        source = {str(row.get("id") or row.get("device_id")): row for row in devices
                  if row.get("floor_number") == floor}
        if not source or len(source) != sum(row.get("floor_number") == floor for row in devices):
            issues.append(f"{sheet_id}: missing/duplicate authoritative source devices")
        names: dict[str, str] = {}
        expected_legends = set()
        for identity, row in source.items():
            definition = vocabulary.get(str(row.get("device_type")))
            reference = str(row.get("label") or "")
            if definition is None or not reference:
                issues.append(f"{sheet_id}/{identity}: unresolved source vocabulary/reference")
                continue
            semantic, name = definition
            names[identity] = name
            expected_legends.add((semantic, f"{reference.split('-')[0]} - {name}"))
        labels = {identity: str(row.get("label") or "") for identity, row in source.items()}
        types = {identity: str(row.get("device_type") or "") for identity, row in source.items()}
        declared = sheet.get("power_detail_sheet_ids")
        if (not isinstance(declared, (list, tuple)) or not declared
                or any(not isinstance(value, str) for value in declared)
                or len(set(declared)) != len(declared)):
            issues.append(f"{sheet_id}: enlarged sheet inventory missing/invalid")
            declared = ()
        legends = [row for row in marked if "POWER_OVERVIEW_LEGEND" in _xdata_markers(row)]
        legend_pairs = [(_xdata_mapping(row).get("semantic_type"), _entity_text(row))
                        for row in legends if row.dxftype() in {"TEXT", "MTEXT"}]
        if len(legend_pairs) != len(legends) or len(legend_pairs) != len(expected_legends) or set(legend_pairs) != expected_legends:
            issues.append(f"{sheet_id}: full English legend differs from source device types/references")
        links = [row for row in marked if "POWER_OVERVIEW_LINK" in _xdata_markers(row)]
        actual_links = [_xdata_mapping(row).get("detail_sheet_id") for row in links]
        if len(actual_links) != len(declared) or set(actual_links) != set(declared):
            issues.append(f"{sheet_id}: actual plotted links differ from enlarged sheet inventory")
        for row in links:
            target = _xdata_mapping(row).get("detail_sheet_id")
            if row.dxftype() not in {"TEXT", "MTEXT"} or _entity_text(row) != f"Detail: {target} (1:50)":
                issues.append(f"{sheet_id}: unreadable/wrong link target {target}")
        for row in marked:
            if row.dxftype() not in {"TEXT", "MTEXT"} or not plotted_paper(row):
                issues.append(f"{sheet_id}: hidden/small/outside-sheet overview legend or link handle={row.dxf.handle}")
        # Inspect all actual sheet text, not just well-tagged legend entities.
        all_text = [row for row in layout or () if row.dxftype() in {"TEXT", "MTEXT"}
                    and _entity_text(row).strip() and plotted_paper(row)]
        for row in marked:
            box = _entity_bounds(row)
            if box is not None and any(other is not row and (other_box := _entity_bounds(other)) is not None
                    and box[0] < other_box[2] and other_box[0] < box[2]
                    and box[1] < other_box[3] and other_box[1] < box[3] for other in all_text):
                issues.append(f"{sheet_id}: legend/link text overlaps other plotted text handle={row.dxf.handle}")
        overview_devices = {_xdata_mapping(row).get("device_id")
                            for row in _visible_viewport_entities(document, overview_view)
                            if row.dxftype() == "INSERT" and "DEVICE" in _xdata_markers(row)}
        if overview_devices != set(source):
            issues.append(f"{sheet_id}: actual whole-floor device inventory differs from source")
        if layout is not None:
            issues.extend(_power_device_annotation_errors(document, sheet, labels, types))
        covered = set()
        for target in declared:
            detail = known.get(target)
            if (detail is None or target not in document.layouts.names()
                    or detail.get("floor_number") != floor or detail.get("viewport_crop_mode") != "source_plan_zone"):
                issues.append(f"{sheet_id}->{target}: missing/wrong-floor/source-backed enlarged sheet")
                continue
            detail_layout = document.layout(target)
            viewport = _active_viewport(detail_layout)
            if (viewport is None or float(viewport.dxf.height) <= 0
                    or not math.isfinite(float(viewport.dxf.view_height))
                    or abs(float(viewport.dxf.view_height)/float(viewport.dxf.height)-50) > 1e-6):
                issues.append(f"{target}: actual enlarged scale is not1:50")
                continue
            symbols = [row for row in _visible_viewport_entities(document, viewport)
                       if row.dxftype() == "INSERT" and "DEVICE" in _xdata_markers(row)]
            for symbol in symbols:
                symbol_identity = _xdata_mapping(symbol).get("device_id")
                ink = [row for row in detail_layout if "POWER_DEVICE_CALLOUT" in _xdata_markers(row)
                       and _xdata_mapping(row).get("device_id") == symbol_identity]
                full = [row for row in ink if row.dxftype() in {"TEXT", "MTEXT"}
                        and _xdata_mapping(row).get("device_label_field") == "name"]
                if any(not plotted_paper_ink(row) for row in ink):
                    issues.append(f"{target}/{symbol_identity}: enlarged reference/leader/target ink is hidden or outside the sheet")
                if (symbol_identity is None or symbol_identity not in source or len(full) != 1
                        or _entity_text(full[0]) != names.get(symbol_identity)
                        or not plotted_paper(full[0])):
                    issues.append(f"{target}/{symbol_identity}: every enlarged device needs its plotted full English name")
                else:
                    covered.add(symbol_identity)
            issues.extend(_power_device_annotation_errors(document, detail, labels, types))
        if covered != set(source):
            issues.append(f"{sheet_id}: missing full-name enlarged coverage {sorted(set(source)-covered)}")
        _record_check(checks, errors, name=f"{file_name}:{sheet_id}:power_linked_overview_proof",
            passed=not issues, error=f"{sheet_id} linked power overview FAIL: {issues}",
            evidence={"required_device_ids": sorted(source), "full_name_device_ids": sorted(covered),
                      "detail_sheet_ids": list(declared), "failures": issues,
                      "source_or_actual_scale_obligation": derived_obligation})


def _sanitary_loop_failures(
    vertices: Sequence[tuple[float, float, float]],
    expected_bounds: tuple[float, float, float, float],
    corner_radius_mm: float,
) -> list[str]:
    """Recover native segments against reviewer-owned sides and circular corners."""
    if not vertices or not all(math.isfinite(value) for point in vertices for value in point):
        return ["nonfinite or empty contour"]
    left, bottom, right, top = expected_bounds
    radius = corner_radius_mm
    # Corner centres are analytical, not generated by the production drawing recipe.
    segments: list[tuple[str, tuple[float, float], tuple[float, float], tuple[float, float] | None]] = [
        ("bottom", (left+radius, bottom), (right-radius, bottom), None),
        ("right", (right, bottom+radius), (right, top-radius), None),
        ("top", (right-radius, top), (left+radius, top), None),
        ("left", (left, top-radius), (left, bottom+radius), None),
    ]
    if radius:
        segments.extend([
            ("quarter_arc[BR]", (right-radius, bottom), (right, bottom+radius), (right-radius, bottom+radius)),
            ("quarter_arc[TR]", (right, top-radius), (right-radius, top), (right-radius, top-radius)),
            ("quarter_arc[TL]", (left+radius, top), (left, top-radius), (left+radius, top-radius)),
            ("quarter_arc[BL]", (left, bottom+radius), (left+radius, bottom), (left+radius, bottom+radius)),
        ])
    issues: list[str] = []
    unused = set(range(len(vertices)))
    for name, expected_start, expected_end, expected_center in segments:
        matches = []
        for index in unused:
            a, b = vertices[index][:2], vertices[(index+1) % len(vertices)][:2]
            direct = math.dist(a, expected_start) <= 1 and math.dist(b, expected_end) <= 1
            reverse = math.dist(a, expected_end) <= 1 and math.dist(b, expected_start) <= 1
            if direct or reverse:
                matches.append(index)
        if len(matches) != 1:
            issues.append(f"{name} missing/displaced/duplicate endpoints; tolerance 1 mm")
            continue
        index = matches[0]
        unused.remove(index)
        ax, ay, bulge = vertices[index]
        bx, by, _ = vertices[(index+1) % len(vertices)]
        if expected_center is None:
            if abs(bulge) > 1e-9:
                issues.append(f"{name} is curved instead of straight")
            continue
        chord = math.hypot(bx-ax, by-ay)
        if abs(bulge) < 1e-12 or chord < 1e-9:
            issues.append(f"{name} missing native quarter-arc")
            continue
        recovered_radius = chord*(1+bulge*bulge)/(4*abs(bulge))
        offset = (1-bulge*bulge)/(4*bulge)
        center = ((ax+bx)/2-(by-ay)*offset, (ay+by)/2+(bx-ax)*offset)
        sweep = 4*math.atan(bulge)
        if math.dist(center, expected_center) > 1 or abs(recovered_radius-radius) > 1:
            issues.append(f"{name} radius/centre mismatch; radius {recovered_radius:g} "
                          f"expected {radius:g} mm, tolerance 1 mm")
        if abs(abs(sweep)-math.pi/2) > 1e-6:
            issues.append(f"{name} sweep {math.degrees(sweep):g} deg is not a quarter-circle")
        sign = math.copysign(1, bulge)
        previous, following = vertices[(index-1) % len(vertices)], vertices[(index+2) % len(vertices)]
        for point, direction in (
            ((ax, ay), (ax-previous[0], ay-previous[1])),
            ((bx, by), (following[0]-bx, following[1]-by)),
        ):
            tangent = (-(point[1]-center[1])*sign, (point[0]-center[0])*sign)
            cross = tangent[0]*direction[1]-tangent[1]*direction[0]
            dot = tangent[0]*direction[0]+tangent[1]*direction[1]
            if math.hypot(*direction) < 1e-9 or abs(math.atan2(cross, dot)) > 1e-6:
                issues.append(f"{name} is not tangent to its adjoining straight side")
                break
    if unused:
        issues.append(f"unexpected/duplicate contour segments {sorted(unused)}")
    return issues


def _sanitary_part_plot_failure(document: Any, entity: Any, sheet_id: str) -> str | None:
    from app.services.generators.cad_rendered_drafting_gate import (
        _entity_bounds,
        _entity_outside_viewport,
    )

    if entity.dxf.get("invisible", 0):
        return "entity is invisible"
    if entity.dxf.layer not in document.layers:
        return "fixture layer is unregistered"
    layer = document.layers.get(entity.dxf.layer)
    if layer.is_off() or layer.is_frozen() or not layer.dxf.plot:
        return "fixture layer is off/frozen/nonplot"
    inherited_color = entity.dxf.get("color", 256) == 256
    true_color = entity.dxf.get("true_color")
    if true_color is None and inherited_color:
        true_color = layer.dxf.get("true_color")
    if true_color == 0xFFFFFF:
        return "fixture part is white on the white sheet"
    if (entity.transparency == 1.0
            or not entity.dxf.hasattr("transparency") and layer.transparency == 1.0):
        return "fixture part is fully transparent"
    if sheet_id not in document.layouts.names():
        return "fixture sheet layout is missing"
    viewports = [row for row in document.layouts.get(sheet_id).query("VIEWPORT") if row.dxf.id > 1]
    if len(viewports) != 1 or viewports[0].dxf.get("status", 0) <= 0:
        return "fixture sheet must have one active model viewport"
    viewport = viewports[0]
    if viewport.dxf.flags & (VSF_PERSPECTIVE_MODE | VSF_NON_RECTANGULAR_CLIPPING):
        return "fixture viewport is not an orthographic rectangular plan"
    if entity.dxf.layer.casefold() in {name.casefold() for name in viewport.frozen_layers}:
        return "fixture layer is viewport-frozen"
    if tuple(viewport.dxf.view_direction_vector) != (0, 0, 1):
        return "fixture viewport is not a top plan view"
    bounds = _entity_bounds(entity)
    if bounds is None or _entity_outside_viewport(bounds, viewport):
        return "fixture part is clipped/outside the viewport"
    return None


def _verify_connected_wet_openings(
    *, document: Any, file_name: str, composition: Mapping[str, Any], contract: Mapping[str, Any],
    building_rotation_deg: float, tolerance_mm: float, checks: list[dict[str, Any]], errors: list[str],
) -> None:
    """Read actual door ink against source topology, independently of crop recipes."""
    floors = {row.get("floor_number"): row for row in _rows(composition.get("floors"))}
    groups: dict[tuple[str, str], list[Any]] = {}
    for entity in document.modelspace():
        data = _xdata_mapping(entity)
        if data.get("opening_id") and data.get("cad_sheet_id") and "OPENING" in _xdata_markers(entity):
            groups.setdefault((data["cad_sheet_id"], data["opening_id"]), []).append(entity)
    for sheet in _rows(contract.get("sheets")):
        if sheet.get("model_kind") not in {"wet_room_detail", "sanitary_plan"}:
            continue
        sheet_id = str(sheet.get("sheet_id"))
        floor = floors.get(sheet.get("floor_number"), {})
        walls = {str(row.get("id")): row for row in _rows(floor.get("wall_segments"))}
        room_id = sheet.get("viewport_crop_source_id") if sheet.get("model_kind") == "wet_room_detail" else None
        focused, outside = [], []
        for opening in _rows(floor.get("openings")):
            if opening.get("opening_type") != "door":
                continue
            if room_id is not None and room_id not in {opening.get("room_id"), opening.get("connects_to_room_id")}:
                continue
            identifier = str(opening.get("id") or "")
            references = groups.get((sheet_id, identifier), [])
            issues: list[str] = []
            try:
                wall = walls[str(opening.get("host_wall_segment_id"))]
                raw = [wall[key] for key in ("start_x_mm", "start_y_mm", "end_x_mm", "end_y_mm")]
                raw.extend((opening["position_along_wall_mm"], opening["width_mm"]))
                if any(isinstance(value, bool) for value in raw):
                    raise ValueError("boolean source geometry")
                x1, y1, x2, y2, offset, width = map(float, raw)
                length = math.hypot(x2-x1, y2-y1)
                if (not all(math.isfinite(value) for value in (x1, y1, x2, y2, offset, width))
                        or length <= 0 or width <= 0 or offset < 0 or offset+width > length+tolerance_mm):
                    raise ValueError("invalid source host/span")
                ux, uy = (x2-x1)/length, (y2-y1)/length
                first = (x1+offset*ux, y1+offset*uy)
                second = (first[0]+width*ux, first[1]+width*uy)
                crop = sheet.get("viewport_crop_bounds_mm")
                if room_id is not None and crop is not None:
                    cx, cy = (first[0]+second[0])/2, (first[1]+second[1])/2
                    if not (crop[0] <= cx <= crop[2] and crop[1] <= cy <= crop[3]):
                        outside.append(identifier)
                        continue
                focused.append(identifier)
                entities = [part for ref in references for part in _plan_symbol_parts(ref)]
                side = str(opening.get("swing_side") or "").lower()
                direction = str(opening.get("swing_direction") or "").lower()
                direction = {"in": "inward", "out": "outward"}.get(direction, direction)
                hinged = side in {"left", "right"} and direction in {"inward", "outward"}
                source_lines = [(first, second)]
                hinge, closed = (first, second) if side == "left" else (second, first)
                sign = -1 if direction == "outward" else 1
                leaf = (hinge[0]-uy*width*sign, hinge[1]+ux*width*sign)
                if hinged:
                    source_lines.append((hinge, leaf))
                expected = {"LINE": 2, "ARC": 1} if hinged else {"LINE": 1}
                counts: dict[str, int] = {}
                for entity in entities:
                    counts[entity.dxftype()] = counts.get(entity.dxftype(), 0)+1
                if counts != expected:
                    issues.append(f"part inventory expected={expected}, actual={counts}")

                def wcs(point: tuple[float, float]) -> tuple[float, float]:
                    return _rotate_to_wcs(*point, building_rotation_deg)

                def near(actual: Any, point: tuple[float, float]) -> bool:
                    return math.hypot(actual.x-point[0], actual.y-point[1]) <= tolerance_mm

                for index, (start, end) in enumerate(source_lines):
                    a, b = wcs(start), wcs(end)
                    matches = sum(entity.dxftype() == "LINE" and (
                        near(entity.dxf.start, a) and near(entity.dxf.end, b)
                        or near(entity.dxf.start, b) and near(entity.dxf.end, a)) for entity in entities)
                    if matches != 1:
                        issues.append(f"source {'threshold' if index == 0 else 'leaf'} geometry missing/duplicate")
                arcs = [entity for entity in entities if entity.dxftype() == "ARC"]
                if hinged and len(arcs) == 1:
                    arc = arcs[0]
                    a, b = wcs(closed), wcs(leaf)
                    sweep = (float(arc.dxf.end_angle)-float(arc.dxf.start_angle)) % 360
                    if (not near(arc.dxf.center, wcs(hinge)) or abs(arc.dxf.radius-width) > tolerance_mm
                            or abs(sweep-90) > math.degrees(tolerance_mm/width)
                            or not (near(arc.start_point, a) and near(arc.end_point, b)
                                    or near(arc.start_point, b) and near(arc.end_point, a))):
                        issues.append("source swing centre/radius/endpoints/sweep differs")
                # A visible child cannot override a hidden or frozen parent reference.
                inserts = [ref for ref in references if ref.dxftype() == "INSERT"]
                for entity in (*inserts, *entities):
                    failure = _sanitary_part_plot_failure(document, entity, sheet_id)
                    if failure:
                        issues.append(f"{entity.dxftype()} not plotted: {failure}")
            except (KeyError, TypeError, ValueError, OverflowError) as exc:
                issues.append(f"source geometry invalid: {exc}")
            _record_check(checks, errors,
                name=f"{file_name}:{sheet_id}:connected_opening:{identifier}", passed=not issues,
                error=f"{file_name} {sheet_id} connected opening {identifier}: {'; '.join(issues)}",
                evidence={"opening_id": identifier, "room_id": opening.get("room_id"),
                          "connects_to_room_id": opening.get("connects_to_room_id"), "issues": issues,
                          "source_path": f"composition.floors.openings[id={identifier}]"})
        _record_check(checks, errors, name=f"{file_name}:{sheet_id}:connected_opening_inventory",
            passed=bool(floor), error=f"{file_name} {sheet_id} connected-opening floor source missing",
            evidence={"focused_opening_ids": sorted(focused), "outside_explicit_zone_ids": sorted(outside),
                      "zone_applicability": "actual source threshold midpoint, not renderer availability"})


def _sanitary_parts(document: Any, failures: list[str] | None = None) -> list[Any]:
    """Read world contours for existing plan, crop and leader checks without exploding the file."""
    from app.services.generators.sanitary_fixture_presentation import FIXTURE_ATTRS

    result: list[Any] = []
    for ref in document.modelspace():
        if ref.dxftype() in {"TEXT", "MTEXT"} or "SANITARY_FIXTURE" not in _xdata_markers(ref):
            continue
        if ref.dxftype() != "INSERT":
            result.append(ref)
            continue
        data = _xdata_mapping(ref)
        sheet = data.get("cad_sheet_id", "")
        label = f"{sheet}/{data.get('fixture_id', '?')}"
        block = ref.block()
        if block is None:
            if failures is not None:
                failures.append(f"{label}: missing fixture definition")
            continue
        if failures is not None:
            defs = list(block.attdefs())
            attrs = {a.dxf.tag: a.dxf.text for a in ref.attribs}
            expected = {tag: data.get(field, "") for tag, field in FIXTURE_ATTRS.items()}
            if (len(defs) != len(expected) or {d.dxf.tag for d in defs} != set(expected)
                    or any(d.is_const for d in defs) or len(ref.attribs) != len(expected)
                    or attrs != expected):
                failures.append(f"{label}: fixture attributes differ from source")
            if (ref.mcount != 1 or tuple(ref.dxf.extrusion) != (0, 0, 1)
                    or any(not math.isclose(float(ref.dxf.get(axis, 1)), 1.0)
                           for axis in ("xscale", "yscale", "zscale"))):
                failures.append(f"{label}: unexpected fixture transform")
            issue = _sanitary_part_plot_failure(document, ref, sheet)
            if issue:
                failures.append(f"{label}: {issue}")
        tags = list(ref.get_xdata(APPID_SCAFFOLD))
        parts = list(ref.virtual_entities())
        if failures is not None and (not parts or len(parts) != len(block) - len(list(block.attdefs()))):
            failures.append(f"{label}: incomplete fixture definition")
        for part in parts:
            local = _xdata_mapping(part)
            if failures is not None:
                if "fixture_id" in local or "source_id" in local:
                    failures.append(f"{label}: shared symbol contains instance IDs")
                if part.dxftype() == "CIRCLE" and part.dxf.center.distance(ref.dxf.insert) > 0.01:
                    failures.append(f"{label}: displaced fixture insertion point")
            if part.dxf.layer == "0":
                part.dxf.layer = ref.dxf.layer
            role = [(1000, "contour_role=" + local["contour_role"])] if "contour_role" in local else []
            part.set_xdata(APPID_SCAFFOLD, [*tags, *role])
            result.append(part)
    return result


def _verify_sanitary_contours(*, document: Any, file_name: str, fixtures: list[Mapping[str, Any]],
                              building_rotation_deg: float, checks: list[dict[str, Any]],
                              errors: list[str]) -> None:
    """Inspect native contours independently of recipe names/declared roles."""
    source = {str(row.get("fixture_id")): row for row in fixtures}
    groups: dict[tuple[str, str], list[Any]] = {}
    failed: list[str] = []
    for entity in _sanitary_parts(document, failed):
        data = _xdata_mapping(entity)
        fixture_id, sheet_id = data.get("fixture_id"), data.get("cad_sheet_id")
        if fixture_id and sheet_id:
            groups.setdefault((sheet_id, fixture_id), []).append(entity)
    for (sheet_id, fixture_id), entities in groups.items():
        def verify_plotted(entity: Any, part: str, sheet: str = sheet_id,
                           identifier: str = fixture_id) -> None:
            issue = _sanitary_part_plot_failure(document, entity, sheet)
            if issue:
                failed.append(f"{sheet}/{identifier}: {part} not plotted: {issue}")

        row = source.get(fixture_id, {})
        presentation = row.get("presentation") or {}
        width, depth = presentation.get("width_mm"), presentation.get("depth_mm")
        circles = [entity for entity in entities if entity.dxftype() == "CIRCLE"]
        if (not width or not depth or not all(math.isfinite(float(value)) and float(value) > 0
                                             for value in (width, depth)) or len(circles) != 1):
            failed.append(f"{sheet_id}/{fixture_id}: unresolved footprint or anchor")
            continue
        origin = circles[0].dxf.center
        verify_plotted(circles[0], "source_connection_reference")
        angle = math.radians(building_rotation_deg - float(row.get("rotation_deg") or 0))
        c, s = math.cos(angle), math.sin(angle)

        def local(point: Any, origin_xy: tuple[float, float] = (origin.x, origin.y),
                  rotation: tuple[float, float] = (c, s),
                  dimensions: tuple[float, float] = (float(width), float(depth))) -> tuple[float, float]:
            dx, dy = float(point[0]) - origin_xy[0], float(point[1]) - origin_xy[1]
            return ((dx * rotation[0] - dy * rotation[1]) / dimensions[0],
                    (dx * rotation[1] + dy * rotation[0]) / dimensions[1])

        loops = [entity for entity in entities if entity.dxftype() == "LWPOLYLINE" and entity.closed]
        lines = [entity for entity in entities if entity.dxftype() == "LINE"]

        def bounds(entity: Any) -> tuple[float, float, float, float]:
            points = [local(p) for p in entity.get_points()]
            return (min(p[0] for p in points), min(p[1] for p in points),
                    max(p[0] for p in points), max(p[1] for p in points))

        all_points = [local(p) for entity in loops for p in entity.get_points()]
        footprint_ok = bool(all_points) and all(abs(x) <= .502 and abs(y) <= .502 for x, y in all_points)
        if all_points:
            footprint_ok = footprint_ok and all(
                abs(extent - expected) * dimension <= 1.0
                for extent, expected, dimension in (
                    (min(p[0] for p in all_points), -.5, float(width)),
                    (max(p[0] for p in all_points), .5, float(width)),
                    (min(p[1] for p in all_points), -.5, float(depth)),
                    (max(p[1] for p in all_points), .5, float(depth)),
                )
            )
        kind = str(row.get("fixture_type") or "")
        contour_parts: list[tuple[str, tuple[float, float, float, float], bool]] = []
        if kind in {"water_closet", "toilet", "wc"}:
            contour_parts = [("bowl_outer", (-.5, -.5, .5, .25), True),
                             ("seat_inner", (-.36, -.38, .36, .15), True),
                             ("cistern", (-.5, .25, .5, .5), False)]
        elif kind in {"lavatory", "basin", "kitchen_sink", "sink"}:
            contour_parts = [("rim_outer", (-.5, -.5, .5, .5), True),
                             ("bowl_inner", (-.36, -.35, .36, .27), True)]
        elif kind in {"shower", "shower_tray"}:
            contour_parts = [("tray", (-.5, -.5, .5, .5), False)]
        elif kind in {"floor_drain", "fd"}:
            contour_parts = [("grating_frame", (-.5, -.5, .5, .5), False)]
        else:
            failed.append(f"{sheet_id}/{fixture_id}: unsupported source fixture type {kind}")
        remaining_loops = [entity for entity in entities if entity.dxftype() == "LWPOLYLINE"]
        for part, target_bounds, rounded in contour_parts:
            matches = [entity for entity in remaining_loops if len(entity)
                       and all(abs(actual-expected)*dimension <= 1
                               for actual, expected, dimension in zip(bounds(entity), target_bounds,
                                  (float(width), float(depth), float(width), float(depth)), strict=True))]
            if len(matches) != 1:
                failed.append(f"{sheet_id}/{fixture_id}: {part} missing/displaced/duplicate contour; tolerance 1 mm")
                continue
            entity = matches[0]
            remaining_loops.remove(entity)
            verify_plotted(entity, part)
            if not entity.closed or abs(entity.dxf.elevation-origin.z) > 1 or tuple(entity.dxf.extrusion) != (0, 0, 1):
                failed.append(f"{sheet_id}/{fixture_id}: {part} is open or off-plane")
            physical_bounds = (target_bounds[0]*float(width), target_bounds[1]*float(depth),
                               target_bounds[2]*float(width), target_bounds[3]*float(depth))
            radius = .49*min(physical_bounds[2]-physical_bounds[0], physical_bounds[3]-physical_bounds[1]) if rounded else 0.
            vertices = [(*local(point), float(point[4])) for point in entity.get_points()]
            physical_vertices = [(x*float(width), y*float(depth), bulge) for x, y, bulge in vertices]
            for issue in _sanitary_loop_failures(physical_vertices, physical_bounds, radius):
                failed.append(f"{sheet_id}/{fixture_id}: {part} {issue}")
        if remaining_loops:
            failed.append(f"{sheet_id}/{fixture_id}: unexpected/duplicate contour handles "
                          f"{[entity.dxf.handle for entity in remaining_loops]}")
        arcs = [entity for entity in entities if entity.dxftype() == "ARC"]
        if kind in {"shower", "shower_tray"}:
            if len(arcs) != 1:
                failed.append(f"{sheet_id}/{fixture_id}: shower_head missing/duplicate ARC")
            else:
                head = arcs[0]
                verify_plotted(head, "shower_head")
                expected_radius = .10*min(float(width), float(depth))
                head_center = local(head.dxf.center)
                if (math.hypot(head_center[0]*float(width), (head_center[1]-.29)*float(depth)) > 1
                        or abs(float(head.dxf.radius)-expected_radius) > 1):
                    failed.append(f"{sheet_id}/{fixture_id}: shower_head radius/centre mismatch; tolerance 1 mm")
                if abs(head.dxf.center.z-origin.z) > 1 or tuple(head.dxf.extrusion) != (0, 0, 1):
                    failed.append(f"{sheet_id}/{fixture_id}: shower_head off-plane")
                local_start = math.radians(float(head.dxf.start_angle))+angle
                sweep = math.radians((float(head.dxf.end_angle)-float(head.dxf.start_angle)) % 360)
                if abs(math.remainder(local_start-math.pi, 2*math.pi)) > 1e-6 or abs(sweep-math.pi) > 1e-6:
                    failed.append(f"{sheet_id}/{fixture_id}: shower_head orientation/sweep mismatch; tolerance 1e-6 rad")
        elif arcs:
            failed.append(f"{sheet_id}/{fixture_id}: unexpected ARC handles {[entity.dxf.handle for entity in arcs]}")
        # Reviewer-owned local landmarks, independent of renderer role tags.
        # Match each stroke once so duplicates cannot replace a missing detail.
        required_strokes: list[tuple[str, tuple[float, float], tuple[float, float]]] = []
        if kind in {"water_closet", "toilet", "wc"}:
            required_strokes = [("flush_mark", (.25, .40), (.38, .40))]
        elif kind in {"lavatory", "basin", "kitchen_sink", "sink"}:
            required_strokes = [("tap_stem", (0, .44), (0, .28)),
                                ("tap_handle", (-.08, .36), (.08, .36))]
            if kind in {"kitchen_sink", "sink"}:
                required_strokes.append(("sink_rim_mark", (-.43, -.22), (-.43, .22)))
        elif kind in {"shower", "shower_tray"}:
            required_strokes = [("shower_arm", (0, .5), (0, .29))]
            required_strokes.extend((f"spray_notation[{index}]", (x, .18), (x, .11))
                                    for index, x in enumerate((-.06, 0, .06)))
        elif kind in {"floor_drain", "fd"}:
            for index, value in enumerate((-.25, .25)):
                required_strokes.extend([
                    (f"grating_vertical[{index}]", (value, -.5), (value, .5)),
                    (f"grating_horizontal[{index}]", (-.5, value), (.5, value)),
                ])

        def near(actual: tuple[float, float], expected: tuple[float, float],
                 dimensions: tuple[float, float] = (float(width), float(depth))) -> bool:
            return math.hypot((actual[0] - expected[0]) * dimensions[0],
                              (actual[1] - expected[1]) * dimensions[1]) <= 1.0

        remaining_lines = list(lines)
        for part, start, end in required_strokes:
            matches = [entity for entity in remaining_lines if (
                near(local(entity.dxf.start), start) and near(local(entity.dxf.end), end)
            ) or (
                near(local(entity.dxf.start), end) and near(local(entity.dxf.end), start)
            )]
            if not matches:
                failed.append(f"{sheet_id}/{fixture_id}: {part} missing/displaced; tolerance 1 mm")
            else:
                verify_plotted(matches[0], part)
                if len(matches) > 1:
                    failed.append(f"{sheet_id}/{fixture_id}: {part} duplicated native strokes")
                if any(abs(point.z-origin.z) > 1 for point in (matches[0].dxf.start, matches[0].dxf.end)):
                    failed.append(f"{sheet_id}/{fixture_id}: {part} off-plane; tolerance 1 mm")
                remaining_lines.remove(matches[0])
        if remaining_lines:
            failed.append(f"{sheet_id}/{fixture_id}: unexpected/duplicate native stroke handles "
                          f"{[entity.dxf.handle for entity in remaining_lines]}")
        if not footprint_ok:
            failed.append(f"{sheet_id}/{fixture_id}: {kind} contour/footprint mismatch")
    _record_check(checks, errors, name=f"{file_name}:sanitary_fixture_native_contours",
                  passed=bool(groups) and not failed,
                  error=(f"{file_name} sanitary fixtures are missing recognizable native contours: "
                         + "; ".join(failed[:12])),
                  evidence={"inspected_views": len(groups), "failures": failed})


def _sanitary_source_footprint(
    fixture: Mapping[str, Any], *, building_rotation_deg: float = 0.0,
) -> tuple[float, float, float, float]:
    """Analytical outer-contour extrema, not renderer bounds or placement output."""
    presentation = fixture.get("presentation")
    if not isinstance(presentation, Mapping):
        raise ValueError("fixture footprint profile is unresolved")
    if presentation.get("recipe_id") not in {None, "SCAFFOLD-SAN-CONTOUR/1"}:
        raise ValueError("unsupported fixture contour profile")
    values = [fixture.get("x_mm"), fixture.get("y_mm"), presentation.get("width_mm"),
              presentation.get("depth_mm"), fixture.get("rotation_deg", 0), building_rotation_deg]
    if any(value is None or isinstance(value, bool) or not math.isfinite(float(value)) for value in values):
        raise ValueError("fixture footprint/anchor/rotation is unresolved or nonfinite")
    x, y, width, depth, rotation, bearing = (float(value) for value in values if value is not None)
    if width <= 0 or depth <= 0:
        raise ValueError("fixture footprint dimensions must be positive")
    kind = str(fixture.get("fixture_type") or "")
    if kind in {"water_closet", "toilet", "wc"}:
        contours = [(-width/2, -depth/2, width/2, depth/4, .49*min(width, .75*depth)),
                    (-width/2, depth/4, width/2, depth/2, 0.0)]
    elif kind in {"lavatory", "basin", "kitchen_sink", "sink"}:
        contours = [(-width/2, -depth/2, width/2, depth/2, .49*min(width, depth))]
    elif kind in {"shower", "shower_tray", "floor_drain", "fd"}:
        contours = [(-width/2, -depth/2, width/2, depth/2, 0.0)]
    else:
        raise ValueError(f"unsupported fixture footprint type {kind}")
    origin = _rotate_to_wcs(x, y, bearing)
    angle = math.radians(rotation-bearing)
    c, s = math.cos(angle), math.sin(angle)
    extents = []
    for left, bottom, right, top, radius in contours:
        # A rounded rectangle is an inner rectangle plus a disk. Its rotated
        # support function gives exact arc extrema without flattening curves.
        cx, cy = (left+right)/2, (bottom+top)/2
        dx = abs(c)*((right-left)/2-radius) + abs(s)*((top-bottom)/2-radius) + radius
        dy = abs(s)*((right-left)/2-radius) + abs(c)*((top-bottom)/2-radius) + radius
        ox, oy = origin[0] + c*cx-s*cy, origin[1] + s*cx+c*cy
        extents.append((ox-dx, oy-dy, ox+dx, oy+dy))
    return (min(row[0] for row in extents), min(row[1] for row in extents),
            max(row[2] for row in extents), max(row[3] for row in extents))


def _verify_fixture_coordinates(
    *,
    document: Any,
    file_name: str,
    fixtures: Sequence[Mapping[str, Any]],
    contract: Mapping[str, Any],
    tolerance_mm: float,
    building_rotation_deg: float,
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    plan_sheets = [
        row
        for row in _rows(contract.get("sheets"))
        if row.get("model_kind")
        in {"sanitary_plan", "sanitary_plan_zone", "wet_room_detail"}
    ]
    sheet_ids = {str(sheet["sheet_id"]) for sheet in plan_sheets}
    source_by_id = {str(row["fixture_id"]): row for row in fixtures if row.get("fixture_id")}
    footprints, source_issues = {}, []
    for identifier, row in source_by_id.items():
        try:
            footprints[identifier] = _sanitary_source_footprint(row)
        except (ValueError, TypeError, OverflowError) as exc:
            source_issues.append(f"{identifier}: {exc}")

    def contained(bounds: tuple[float, float, float, float], crop: Sequence[float]) -> bool:
        return (float(crop[0])-1e-6 <= bounds[0] and float(crop[1])-1e-6 <= bounds[1]
                and bounds[2] <= float(crop[2])+1e-6 and bounds[3] <= float(crop[3])+1e-6)

    expected: dict[tuple[str, str], tuple[float, float]] = {}
    for sheet in plan_sheets:
        for row in fixtures:
            if (
                not row.get("fixture_id")
                or row.get("floor_number") != sheet.get("floor_number")
            ):
                continue
            model_kind = str(sheet.get("model_kind") or "")
            if model_kind == "wet_room_detail" and (
                row.get("room_id") != sheet.get("viewport_crop_source_id")
            ):
                continue
            if model_kind in {"sanitary_plan_zone", "wet_room_detail"}:
                crop = sheet.get("viewport_crop_bounds_mm")
                if crop is None and model_kind == "wet_room_detail":
                    pass
                elif (not isinstance(crop, list) or len(crop) != 4
                      or not all(math.isfinite(float(value)) for value in crop)):
                    source_issues.append(f"{sheet['sheet_id']}: unresolved crop bounds")
                    continue
                if crop is not None:
                    footprint = footprints.get(str(row["fixture_id"]))
                    if footprint is None or not contained(footprint, crop):
                        continue
            expected[(str(sheet["sheet_id"]), str(row["fixture_id"]))] = (
                _rotate_to_wcs(
                    float(row.get("x_mm") or 0.0),
                    float(row.get("y_mm") or 0.0),
                    building_rotation_deg,
                )
            )
    actual: dict[tuple[str, str], list[tuple[float, float]]] = {}
    parts = _sanitary_parts(document)
    for entity in parts:
        if entity.dxftype() != "CIRCLE":
            continue
        data = _xdata_mapping(entity)
        fixture_id = data.get("fixture_id")
        sheet_id = data.get("cad_sheet_id", "")
        if not fixture_id or sheet_id not in sheet_ids:
            continue
        center = entity.dxf.center
        actual.setdefault((sheet_id, fixture_id), []).append((float(center.x), float(center.y)))
    passed = not source_issues and set(actual) == set(expected) and all(
        len(points) == 1 and all(
            abs(point[0] - expected[fixture_id][0]) <= tolerance_mm
            and abs(point[1] - expected[fixture_id][1]) <= tolerance_mm
            for point in points
        )
        for fixture_id, points in actual.items()
    )
    _record_check(
        checks,
        errors,
        name=f"{file_name}:sanitary_fixture_coordinate_parity",
        passed=passed,
        error=f"{file_name} sanitary fixture positions differ from DrawingSet by more than {tolerance_mm:g} mm",
        evidence={
            "expected_fixtures": len(expected),
            "actual_fixtures": len(actual),
            "tolerance_mm": tolerance_mm,
            "source_issues": source_issues,
            "missing_views": sorted(set(expected)-set(actual)),
            "unexpected_views": sorted(set(actual)-set(expected)),
        },
    )

    sheet_by_id = {str(sheet["sheet_id"]): sheet for sheet in plan_sheets}
    groups: dict[tuple[str, str], list[Any]] = {}
    for entity in parts:
        data = _xdata_mapping(entity)
        key = data.get("cad_sheet_id", ""), data.get("fixture_id", "")
        if key[0] in sheet_by_id and key[1] in source_by_id:
            groups.setdefault(key, []).append(entity)
    complete_views: set[tuple[str, str]] = set()
    incomplete_views = []
    for key, entities in groups.items():
        identifier = key[1]
        if key not in expected or len(actual.get(key, [])) != 1 or identifier not in footprints:
            incomplete_views.append(f"{key[0]}/{identifier}: unexpected or unresolved fixture view")
            continue
        bounds = bbox.extents(entities)
        required = _sanitary_source_footprint(source_by_id[identifier], building_rotation_deg=building_rotation_deg)
        plotted = all(_sanitary_part_plot_failure(document, entity, key[0]) is None for entity in entities)
        same_extent = bounds.has_data and all(abs(a-b) <= tolerance_mm for a, b in zip(
            (bounds.extmin.x, bounds.extmin.y, bounds.extmax.x, bounds.extmax.y), required, strict=True))
        if plotted and same_extent:
            complete_views.add(key)
        else:
            incomplete_views.append(f"{key[0]}/{identifier}: fixture extent displaced, hidden or clipped")

    wet_room_sheets = [
        sheet for sheet in plan_sheets if sheet.get("model_kind") == "wet_room_detail"
    ]
    source_fixture_ids = set(source_by_id)
    covered_fixture_ids = {
        fixture_id
        for (sheet_id, fixture_id) in complete_views
        if any(
            str(sheet.get("sheet_id")) == sheet_id
            for sheet in wet_room_sheets
        )
    }
    _record_check(
        checks,
        errors,
        name=f"{file_name}:wet_room_detail_fixture_coverage",
        passed=covered_fixture_ids == source_fixture_ids,
        error=f"{file_name} wet-room detail crops do not cover every source fixture",
        evidence={
            "source_fixture_count": len(source_fixture_ids),
            "covered_fixture_count": len(covered_fixture_ids),
        },
    )
    overview_ids = {identifier for sheet_id, identifier in complete_views
                    if sheet_by_id[sheet_id].get("model_kind") == "sanitary_plan"}
    zone_ids = {identifier for sheet_id, identifier in complete_views
                if sheet_by_id[sheet_id].get("model_kind") == "sanitary_plan_zone"}
    zone_required = {identifier for identifier, row in source_by_id.items()
                     if any(sheet.get("model_kind") == "sanitary_plan_zone"
                            and sheet.get("floor_number") == row.get("floor_number") for sheet in plan_sheets)}
    _record_check(checks, errors, name=f"{file_name}:full_fixture_view_coverage",
                  passed=(not source_issues and not incomplete_views and overview_ids == source_fixture_ids
                          and covered_fixture_ids == source_fixture_ids and zone_required <= zone_ids),
                  error=f"{file_name} full source fixtures are missing, displaced, hidden or clipped in required overview/zone/detail views",
                  evidence={"source_fixture_count": len(source_fixture_ids),
                            "covered_fixture_count": len({identifier for _, identifier in complete_views}),
                            "missing_overview_ids": sorted(source_fixture_ids-overview_ids),
                            "missing_zone_ids": sorted(zone_required-zone_ids),
                            "missing_detail_ids": sorted(source_fixture_ids-covered_fixture_ids),
                            "complete_views": sorted(complete_views), "incomplete_views": incomplete_views,
                            "source_issues": source_issues, "tolerance_mm": tolerance_mm})


def _verify_route_coordinates(
    *,
    document: Any,
    file_name: str,
    routes: Sequence[Mapping[str, Any]],
    contract: Mapping[str, Any],
    tolerance_mm: float,
    building_rotation_deg: float,
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    expected: dict[str, list[tuple[float, float]]] = {}
    expected_risers: dict[str, Mapping[str, Any]] = {}

    def is_vertical_riser(row: Mapping[str, Any]) -> bool:
        if str(row.get("direction_label") or "").strip().casefold() != "vertical riser":
            return False
        start_floor = row.get("start_floor_number")
        end_floor = row.get("end_floor_number")
        if start_floor is None or end_floor is None:
            return False
        try:
            return int(start_floor) != int(end_floor)
        except (TypeError, ValueError):
            return False

    for row in routes:
        route_id = str(row.get("source_route_id") or row.get("route_id") or "")
        if not route_id:
            continue
        if is_vertical_riser(row):
            expected_risers[route_id] = row
            continue
        if row.get("floor_number") is None:
            continue
        vertices = _rows(row.get("vertices"))
        points = [
            _rotate_to_wcs(
                float(vertex.get("x_mm") or 0.0),
                float(vertex.get("y_mm") or 0.0),
                building_rotation_deg,
            )
            for vertex in vertices
        ]
        if len(points) >= 2:
            expected[route_id] = points

    plan_sheet_ids = {
        str(row["sheet_id"])
        for row in _rows(contract.get("sheets"))
        if row.get("model_kind")
        in {"sanitary_plan", "sanitary_plan_zone", "wet_room_detail"}
    }
    actual: dict[str, list[list[tuple[float, float]]]] = {}
    for entity in document.modelspace().query("LWPOLYLINE"):
        if "ROUTE" not in _xdata_markers(entity):
            continue
        entity_data = _xdata_mapping(entity)
        # Plan and detail copies share WCS; diagrammatic risers do not.
        # Select by the external sheet contract, not an entity's own claim.
        if entity_data.get("cad_sheet_id") not in plan_sheet_ids:
            continue
        route_id = str(entity_data.get("route_id") or "")
        if not route_id:
            continue
        actual.setdefault(route_id, []).append(
            [(float(point[0]), float(point[1])) for point in entity.get_points("xy")]
        )

    def points_equal(
        source: Sequence[tuple[float, float]],
        target: Sequence[tuple[float, float]],
    ) -> bool:
        return len(source) == len(target) and all(
            abs(a[0] - b[0]) <= tolerance_mm
            and abs(a[1] - b[1]) <= tolerance_mm
            for a, b in zip(source, target, strict=True)
        )

    passed = set(actual) == set(expected) and all(
        all(points_equal(expected[route_id], candidate) for candidate in candidates)
        for route_id, candidates in actual.items()
    )
    _record_check(
        checks,
        errors,
        name=f"{file_name}:sanitary_route_coordinate_parity",
        passed=passed,
        error=f"{file_name} sanitary plan route vertices differ from DrawingSet by more than {tolerance_mm:g} mm",
        evidence={
            "expected_plan_routes": len(expected),
            "actual_plan_routes": len(actual),
            "tolerance_mm": tolerance_mm,
        },
    )

    # A vertical riser has no two-dimensional plan path. It is intentionally
    # excluded from plan-coordinate parity and must instead appear exactly once
    # as a source-linked line on the dedicated P-401 schematic.
    riser_sheet_ids = {
        str(row["sheet_id"])
        for row in _rows(contract.get("sheets"))
        if row.get("model_kind") == "sanitary_riser_diagram"
    }
    actual_risers: dict[str, list[Mapping[str, str]]] = {}
    for entity in document.modelspace().query("LINE"):
        if "SANITARY_RISER" not in _xdata_markers(entity):
            continue
        entity_data = _xdata_mapping(entity)
        if entity_data.get("cad_sheet_id") not in riser_sheet_ids:
            continue
        route_id = str(entity_data.get("route_id") or "")
        if route_id:
            actual_risers.setdefault(route_id, []).append(entity_data)

    def riser_matches_source(
        source: Mapping[str, Any],
        rendered: Mapping[str, str],
    ) -> bool:
        return (
            rendered.get("direction") == "vertical riser"
            and rendered.get("direction_label", "").strip().casefold()
            == "vertical riser"
            and _typed_equal(source.get("route_type"), rendered.get("type"), "text")
            and _typed_equal(source.get("diameter_mm"), rendered.get("diameter_mm"), "float")
            and _typed_equal(
                source.get("start_floor_number"),
                rendered.get("start_floor_number"),
                "int",
            )
            and _typed_equal(
                source.get("end_floor_number"),
                rendered.get("end_floor_number"),
                "int",
            )
            and _typed_equal(source.get("source_status"), rendered.get("source_status"), "text")
        )

    riser_coverage_ok = (
        set(actual_risers) == set(expected_risers)
        and all(
            len(actual_risers[route_id]) == 1
            and riser_matches_source(expected_risers[route_id], actual_risers[route_id][0])
            for route_id in expected_risers
        )
    )
    _record_check(
        checks,
        errors,
        name=f"{file_name}:sanitary_riser_route_coverage",
        passed=riser_coverage_ok,
        error=(
            f"{file_name} sanitary riser route coverage differs from DrawingSet "
            "or is missing its source-linked schematic line"
        ),
        evidence={
            "expected_riser_routes": len(expected_risers),
            "actual_riser_routes": len(actual_risers),
            "riser_sheet_ids": sorted(riser_sheet_ids),
        },
    )


def _parse_document(content: bytes, file_name: str) -> Any:
    try:
        return ezdxf.read(io.StringIO(content.decode("utf-8", errors="strict")))
    except (UnicodeDecodeError, ezdxf.DXFError) as exc:
        raise ValueError(f"DXF parse failed for {file_name}: {exc}") from exc


def _plan_sheet_by_floor(
    contract: Mapping[str, Any],
    model_kind: str,
) -> dict[int, str]:
    return {
        int(row["floor_number"]): str(row["sheet_id"])
        for row in contract.get("sheets", [])
        if isinstance(row, Mapping)
        and row.get("model_kind") == model_kind
        and row.get("viewport_crop_mode") is None
        and isinstance(row.get("floor_number"), int)
        and not isinstance(row.get("floor_number"), bool)
    }


def _plan_source_geometry(
    document: Any,
    sheet_id: str,
    *,
    exclude_decorative_fixture_types: frozenset[tuple[str, str]] = frozenset(),
    plotted_viewport: Any | None = None,
    source_crop_bounds_mm: tuple[float, float, float, float] | None = None,
    building_rotation_deg: float = 0.0,
) -> dict[tuple[str, str, str, str], list[tuple[float, float, float, float]]]:
    signatures: dict[
        tuple[str, str, str, str],
        list[tuple[float, float, float, float]],
    ] = {}
    geometry_types = {
        "ARC",
        "CIRCLE",
        "ELLIPSE",
        "INSERT",
        "LINE",
        "LWPOLYLINE",
        "POLYLINE",
        "SPLINE",
    }
    entities = tuple(document.modelspace())
    if plotted_viewport is not None:
        from app.services.generators.cad_rendered_drafting_gate import _plotted_model_entities

        entities = tuple(_plotted_model_entities(document, plotted_viewport, entities))
    sheet_parts = (part for ref in entities if _xdata_mapping(ref).get("cad_sheet_id") == sheet_id
                   for part in _plan_symbol_parts(ref))
    for entity in sheet_parts:
        data = _xdata_mapping(entity)
        identity = next(
            (
                (key, data[key])
                for key in ("room_id", "wall_id", "opening_id")
                if data.get(key)
            ),
            None,
        )
        source_layer = data.get("source_layer", "")
        if (
            source_layer == "A-FIXT"
            and data.get("quantity_source") == "false"
            and (data.get("room_id", ""), data.get("presentation_fixture_type", ""))
            in exclude_decorative_fixture_types
        ):
            continue
        if (
            identity is None
            or not source_layer.startswith("A-")
            or entity.dxftype() not in geometry_types
        ):
            continue
        if source_crop_bounds_mm is not None:
            # Crop authority uses source axes. Undo WCS rotation on a copy;
            # rotating a WCS bounding box invents extent at oblique bearings.
            source_entity = entity.copy()
            source_entity.transform(Matrix44.z_rotate(math.radians(building_rotation_deg)))
            source_extents = bbox.extents([source_entity], fast=True)
            if not source_extents.has_data or (
                source_extents.extmax.x < source_crop_bounds_mm[0]
                or source_extents.extmin.x > source_crop_bounds_mm[2]
                or source_extents.extmax.y < source_crop_bounds_mm[1]
                or source_extents.extmin.y > source_crop_bounds_mm[3]
            ):
                continue
        extents = bbox.extents([entity], fast=True)
        if not extents.has_data:
            continue
        key = (entity.dxftype(), source_layer, identity[0], identity[1])
        signatures.setdefault(key, []).append(
            (
                float(extents.extmin.x),
                float(extents.extmin.y),
                float(extents.extmax.x),
                float(extents.extmax.y),
            )
        )
    for values in signatures.values():
        values.sort()
    return signatures


def _geometry_maps_equal(
    source: Mapping[tuple[str, str, str, str], Sequence[tuple[float, float, float, float]]],
    target: Mapping[tuple[str, str, str, str], Sequence[tuple[float, float, float, float]]],
    tolerance_mm: float,
) -> bool:
    if set(source) != set(target):
        return False
    return all(
        len(source[key]) == len(target[key])
        and all(
            all(abs(left - right) <= tolerance_mm for left, right in zip(a, b, strict=True))
            for a, b in zip(source[key], target[key], strict=True)
        )
        for key in source
    )


def _verify_elevation_dimensions(
    *, document: Any, entities: list[Any], floors: list[Any], direction: str,
    axis: int, reverse: bool, view_min: float, view_max: float, ground: Any,
    file_name: str, tolerance_mm: float, checks: list[dict[str, Any]], errors: list[str],
) -> None:
    """Derive measurements from raw source,not producer dimension records/tags."""
    levels = sorted((float(floor["level_z_mm"]), str(floor["floor_id"])) for floor in floors)
    points: list[tuple[float, str]] = []
    tops: list[tuple[float, str]] = []
    for floor in floors:
        for wall in _rows(floor.get("wall_segments")):
            identity = str(wall["id"])
            for endpoint in ("start", "end"):
                coordinate = float(wall[f"{endpoint}_{'x' if axis == 0 else 'y'}_mm"])
                points.append((view_max-coordinate if reverse else coordinate-view_min, identity))
            tops.append((float(floor["level_z_mm"])+float(wall["height_mm"]), identity))
    if not points or not levels:
        return
    low, high = min(p[0] for p in points), max(p[0] for p in points)
    base, top = levels[0][0], max(row[0] for row in tops)
    prefix = f"elevation-{direction}"
    wall_ids = tuple(sorted({identity for x, identity in points if x in (low, high)}))
    height_ids = tuple(sorted({levels[0][1], *(identity for z, identity in tops if z == top)}))
    expected = {
        prefix+"-wall-span": ("wall_span", (low, base), (high, base), wall_ids),
        prefix+"-wall-height": ("wall_height", (low, base), (low, top), height_ids),
    }
    for (a, aid), (b, bid) in zip(levels, levels[1:]):
        expected[f"{prefix}-ffl-{aid}-{bid}"] = ("ffl_interval", (low, a), (low, b), (aid, bid))
    rows = [e for e in entities if "ELEVATION_DIMENSION" in _xdata_markers(e)
            and _xdata_mapping(e).get("direction") == direction]
    identities = [_xdata_mapping(e).get("dim_id", "") for e in rows]
    issues = []
    if len(identities) != len(set(identities)) or set(identities) != set(expected):
        issues.append(f"dimension inventory missing={sorted(set(expected)-set(identities))}, "
                      f"unexpected={sorted(set(identities)-set(expected))}, duplicate={len(identities)-len(set(identities))}")
    for entity in rows:
        tags = _xdata_mapping(entity)
        identity = tags.get("dim_id", "")
        if identity not in expected:
            continue
        kind, first, second, owners = expected[identity]
        if entity.dxftype() != "DIMENSION" or ground is None:
            issues.append(f"{identity}: missing datum or editable DIMENSION")
            continue
        if (_annotation_ink_hidden(document, entity) or not _section_entity_is_plotted(document, entity)
                or entity.dxf.layer != "A-DIMS"):
            issues.append(f"{identity}: dimension hidden,nonplot,frozen or outside view")
        native_owners = tuple(str(tag.value).split("=", 1)[1] for tag in entity.get_xdata(APPID_SCAFFOLD)
                              if tag.code == 1000 and str(tag.value).startswith("source_id="))
        mixed_owner_encoding = bool(native_owners and "source_ids" in tags)
        if not native_owners:
            native_owners = tuple(tags.get("source_ids", "").split("|"))
        if (tags.get("dimension_kind") != kind or tags.get("sheet_layout") != f"ELEV-{direction}"
                or native_owners != owners or mixed_owner_encoding):
            issues.append(f"{identity}: source ownership/kind/view differs")
        actual = [(float(p.x)-ground.dxf.start.x, float(p.y)-ground.dxf.start.y)
                  for p in (entity.dxf.defpoint2, entity.dxf.defpoint3)]
        measurement = math.dist(first, second)
        if (any(math.dist(a, b) > tolerance_mm for a, b in zip(actual, (first, second)))
                or abs(float(entity.get_measurement())-measurement) > tolerance_mm
                or any(abs(p.z) > tolerance_mm for p in (entity.dxf.defpoint2, entity.dxf.defpoint3))):
            issues.append(f"{identity}: definition endpoints/measurement differ from source {measurement:g}mm")
        style = entity.get_dim_style()
        settings = style.dxf.all_existing_dxf_attribs()
        settings.update(entity.get_acad_dstyle(style))
        scale = float(settings.get("dimscale", 0))
        if (scale not in (50, 75, 100, 150, 200, 250, 500)
                or entity.dxf.dimstyle != f"SCAFFOLD-DIM-ELEV-1-{scale:g}"
                or float(settings.get("dimtxt", 0)) != 2.5 or float(settings.get("dimasz", 0)) != 3
                or float(settings.get("dimgap", 0)) < 1 or settings.get("dimtad", 1) != 1
                or settings.get("dimblk", "") or settings.get("dimlunit", 2) != 2
                or float(settings.get("dimlfac", 1)) != 1 or settings.get("dimpost", "")
                or entity.dxf.get("text", "<>") not in ("", "<>") or entity.dimtype not in (0, 1)):
            issues.append(f"{identity}: invalid ELEV scale/style/manual numerical override")
        layout_name = tags.get("cad_sheet_id") or ("A-401" if "A-401" in document.layouts else f"ELEV-{direction}")
        if layout_name in document.layouts:
            viewports = [v for v in document.layout(layout_name).query("VIEWPORT")
                         if v.dxf.id > 1 and v.dxf.status > 0]
            if len(viewports) != 1 or abs(viewports[0].dxf.view_height/viewports[0].dxf.height-scale) > 1e-6:
                issues.append(f"{identity}: DIMSTYLE differs from actual viewport scale")
            if any(entity.dxf.layer.casefold() in {name.casefold() for name in vp.frozen_layers}
                   for vp in viewports):
                issues.append(f"{identity}: dimension layer frozen in actual viewport")
        if not entity.dxf.get("geometry") or entity.dxf.geometry not in document.blocks:
            issues.append(f"{identity}: missing actual numerical cache")
            continue
        labels = [p for p in entity.virtual_entities() if p.dxftype() in {"MTEXT", "TEXT"}]
        if len(labels) != 1:
            issues.append(f"{identity}: expected one actual numerical glyph label")
            continue
        label = labels[0]
        text = label.plain_text().strip()
        height = label.dxf.get("char_height" if label.dxftype() == "MTEXT" else "height", 0)
        if (text != f"{measurement:.0f}" or scale <= 0 or abs(float(height)/scale-2.5) > 1e-6
                or _annotation_ink_hidden(document, label)):
            issues.append(f"{identity}: actual numerical glyph/text/height differs")
        horizontal = kind == "wall_span"
        lane_policy = _xdata_mapping(entity).get("dimension_lane_policy")
        span_lanes = {"readable_wall_span": 10, "below_entry_steps": 20}
        if lane_policy not in {None, *span_lanes} or (lane_policy and not horizontal):
            issues.append(f"{identity}: unknown dimension lane policy {lane_policy!r}")
        horizontal_lane = span_lanes.get(str(lane_policy), 8)
        offset = (0., -horizontal_lane*scale) if horizontal else (
            -16*scale if kind == "wall_height" else -8*scale, 0.)
        normal = (0., 1.) if horizontal else (-1., 0.)
        gap = (1.25+float(settings.get("dimgap", 0)))*scale
        expected_insert = (ground.dxf.start.x+(first[0]+second[0])/2+offset[0]+normal[0]*gap,
                           ground.dxf.start.y+(first[1]+second[1])/2+offset[1]+normal[1]*gap)
        expected_line = (ground.dxf.start.x+first[0]+offset[0], ground.dxf.start.y+first[1]+offset[1])
        if (math.dist(tuple(entity.dxf.defpoint)[:2], expected_line) > tolerance_mm
                or math.dist(tuple(label.dxf.insert)[:2], expected_insert) > tolerance_mm
                or math.dist(tuple(entity.dxf.text_midpoint)[:2], expected_insert) > tolerance_mm):
            issues.append(f"{identity}: actual dimension line/numerical cache position differs")
    _record_check(checks, errors, name=f"{file_name}:elevation_dimensions:{direction}",
        passed=not issues, error=f"{file_name} {direction} dimensions: {'; '.join(issues)}",
        evidence={"policy": "scaffold.elevation_dimension_truth/1", "expected": len(expected),
                  "actual": len(rows), "issues": issues})


def _verify_elevation_joinery(
    *, entities: list[Any], direction: str, ground: Any,
    apertures: Mapping[str, Any], openings: Mapping[str, Any], file_name: str,
    tolerance_mm: float, checks: list[dict[str, Any]], errors: list[str],
    visible_regions: Mapping[str, Any] | None = None,
    validated_unframed_ids: frozenset[str] = frozenset(),
) -> None:
    """Recompute profile dimensions and inspect real contours/paths, not tags alone."""
    markers = {"ELEVATION_FRAME_INNER", "ELEVATION_PANE", "ELEVATION_LEAF",
               "ELEVATION_GLAZING", "ELEVATION_RECESS_TONE"}
    actual = [entity for entity in entities if _xdata_markers(entity) & markers
              and _xdata_mapping(entity).get("direction") == direction]
    issues: list[str] = []
    missing = []
    unframed = []
    expected_count = 0
    known = set(apertures)
    from app.services.generators.terrace_projection import visible_arcs

    circles = [row for row in entities if "ELEVATION_CIRCULAR_INFILL" in _xdata_markers(row)
               and _xdata_mapping(row).get("direction") == direction]
    if any(_xdata_mapping(row).get("opening_id") not in known for row in circles):
        issues.append("circular insert exists on unrelated facade/source")
    if any(_xdata_mapping(entity).get("opening_id") not in known for entity in actual):
        issues.append("joinery exists on unrelated facade/source")
    for identity, (floor_id, wall_id, corners) in apertures.items():
        opening = openings[identity]
        profile = (opening.get("properties") or {}).get("assembly_profile")
        rows = [entity for entity in actual if _xdata_mapping(entity).get("opening_id") == identity]
        inserts = [row for row in circles if _xdata_mapping(row).get("opening_id") == identity]
        if opening.get("opening_subtype") == "fixed_circular_infill" and ground is not None:
            left, bottom = corners[0]
            right, top = corners[2]
            cx, cy = (left + right) / 2, (bottom + top) / 2
            host = visible_regions[wall_id] if visible_regions is not None else shape_box(left, bottom, right, top)
            outer = min(right - left, top - bottom) / 2
            radii = {"outer": outer}
            if isinstance(profile, Mapping) and isinstance(profile.get("frame_face_mm"), (float, int)):
                radii["inner"] = outer - profile["frame_face_mm"]
            for edge, radius in radii.items():
                if radius <= 0:
                    issues.append(f"{identity}: invalid circular frame dimension")
                    continue
                for start, end in visible_arcs(cx, cy, radius, host):
                    expected_count += 1
                    kind = "CIRCLE" if (start, end) == (0., 360.) else "ARC"
                    match = next((row for row in inserts
                        if row.dxftype() == kind and _xdata_mapping(row).get("edge") == edge
                        and _xdata_mapping(row).get("wall_id") == wall_id
                        and _xdata_mapping(row).get("floor_id") == floor_id
                        and math.dist(tuple(row.dxf.center), (cx + ground.dxf.start.x, cy + ground.dxf.start.y, 0.)) <= tolerance_mm
                        and math.dist(tuple(row.dxf.extrusion), (0., 0., 1.)) <= 1e-9
                        and abs(row.dxf.radius - radius) <= tolerance_mm
                        and (kind == "CIRCLE" or (abs(row.dxf.start_angle - start) < 1e-6
                                                  and abs(row.dxf.end_angle - end) < 1e-6))
                        and not _annotation_ink_hidden(ground.doc, row) and _section_entity_is_plotted(ground.doc, row)), None)
                    if match is None:
                        issues.append(f"{identity}: missing or displaced circular {edge} {kind}")
                    else:
                        inserts.remove(match)
        if inserts:
            issues.append(f"{identity}: unexpected circular insert")
        if profile is None:
            if identity in validated_unframed_ids:
                unframed.append(identity)
            else:
                missing.append(identity)
            if rows:
                issues.append(f"{identity}: invented joinery without source profile")
            continue
        if not isinstance(profile, Mapping):
            issues.append(f"{identity}: invalid assembly source mapping")
            continue
        digest = hashlib.sha256(json.dumps({key: value for key, value in profile.items()
                                           if key != "checksum"}, sort_keys=True,
                                          separators=(",", ":"), allow_nan=False).encode()).hexdigest()
        if (digest != profile.get("checksum") or profile.get("schema") != "scaffold.opening_assembly/1"
                or profile.get("units") != "mm" or profile.get("opening_type") != opening["opening_type"]):
            issues.append(f"{identity}: invalid assembly source/checksum")
            continue
        left, bottom = corners[0]
        right, top = corners[2]
        frame, sash, mullion = (float(profile[key]) for key in ("frame_face_mm", "sash_face_mm", "mullion_face_mm"))
        count = profile["panel_count"]
        if (type(count) is not int or not 1 <= count <= 8 or type(profile["glazed"]) is not bool
                or any(isinstance(profile[key], bool) for key in ("frame_face_mm", "sash_face_mm", "mullion_face_mm"))
                or not all(math.isfinite(value) and value > 0 for value in (frame, sash, mullion))):
            issues.append(f"{identity}: invalid assembly dimensions")
            continue
        width = (right - left - 2 * frame - (count - 1) * mullion) / count
        if width <= 2 * sash or top - bottom <= 2 * (frame + sash):
            issues.append(f"{identity}: assembly does not fit aperture")
            continue
        expected: list[tuple[str, list[tuple[float, float]]]] = []

        def rectangle(marker: str, bounds: tuple[float, ...],
                      parts: list[tuple[str, list[tuple[float, float]]]] = expected) -> None:
            x0, y0, x1, y1 = bounds
            parts.append((marker, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]))

        circular = opening.get("opening_subtype") == "fixed_circular_infill"
        if not circular:
            rectangle("ELEVATION_FRAME_INNER", (left + frame, bottom + frame, right - frame, top - frame))
        for index in range(count):
            x0 = left + frame + index * (width + mullion) + sash
            x1 = x0 + width - 2 * sash
            y0, y1 = bottom + frame + sash, top - frame - sash
            if not circular:
                rectangle("ELEVATION_PANE" if profile["glazed"] else "ELEVATION_LEAF", (x0, y0, x1, y1))
            if profile["glazed"]:
                for fraction in (.3, .6):
                    ax, ay = x0 + (x1 - x0) * fraction, y0 + (y1 - y0) * .3
                    length = min(min(x1 - x0, y1 - y0) * .4, x1 - ax, y1 - ay)
                    expected.append(("ELEVATION_GLAZING", [(ax, ay), (ax + length, ay + length)]))
        if not circular:
            rectangle("ELEVATION_RECESS_TONE", (left, bottom, left + frame / 2, top))
            rectangle("ELEVATION_RECESS_TONE", (left + frame / 2, top - frame / 2, right, top))
        if visible_regions is not None:
            clipped_expected: list[tuple[str, list[tuple[float, float]]]] = []
            for marker, points in expected:
                geometry = ShapeLine(points) if marker == "ELEVATION_GLAZING" else ShapePolygon(points)
                clipped = geometry.intersection(visible_regions[wall_id])
                if marker == "ELEVATION_GLAZING":
                    pieces = list(clipped.geoms) if hasattr(clipped, "geoms") else [clipped]
                    clipped_expected.extend((marker, list(part.coords)) for part in pieces
                        if part.geom_type == "LineString" and part.length > 1e-6)
                else:
                    clipped_expected.extend((marker, ring) for ring, _hole in _reader_region_rings(clipped))
            expected = clipped_expected
        expected_count += len(expected)
        if ground is None:
            issues.append(f"{identity}: missing facade datum")
            continue
        remaining = list(expected)
        for entity in rows:
            tags = _xdata_mapping(entity)
            role = next((marker for marker in markers if marker in _xdata_markers(entity)), "")
            if ground is not None and (_annotation_ink_hidden(ground.doc, entity)
                                       or not _section_entity_is_plotted(ground.doc, entity)):
                issues.append(f"{identity}: source joinery is hidden or outside plotted viewport")
            if (tags.get("profile_checksum") != digest or tags.get("profile_id") != profile.get("profile_id")
                    or tags.get("floor_id") != floor_id or tags.get("wall_id") != wall_id
                    or tags.get("source_status") != profile.get("source_status")
                    or tags.get("recipe") != "scaffold.opening_facade_notation/1"):
                issues.append(f"{identity}: profile/recipe/host lineage differs")
            if math.dist(tuple(entity.dxf.get("extrusion", (0, 0, 1))), (0, 0, 1)) > 1e-9:
                issues.append(f"{identity}: noncanonical detail plane")
            if role == "ELEVATION_GLAZING" and entity.dxftype() == "LINE":
                points = [(p.x, p.y) for p in (entity.dxf.start, entity.dxf.end)]
                point_groups = [points]
                if any(abs(p.z) > tolerance_mm for p in (entity.dxf.start, entity.dxf.end)):
                    issues.append(f"{identity}: off-plane glazing")
                gray = 217
            elif role == "ELEVATION_RECESS_TONE" and entity.dxftype() == "HATCH":
                paths = list(entity.paths)
                if not paths or any(not hasattr(path, "vertices") for path in paths) or not entity.dxf.solid_fill:
                    issues.append(f"{identity}: invalid editable tone boundary")
                    continue
                point_groups = [[(p[0], p[1]) for p in path.vertices] for path in paths]
                if (any(not path.is_closed or any(abs(p[2]) > 1e-9 for p in path.vertices) for path in paths)
                        or abs(entity.dxf.elevation.z) > tolerance_mm):
                    issues.append(f"{identity}: curved/open/off-plane tone")
                gray = 191
            elif entity.dxftype() == "LWPOLYLINE" and entity.closed and role not in {"ELEVATION_GLAZING", "ELEVATION_RECESS_TONE"}:
                points = list(entity.get_points("xy"))
                point_groups = [points]
                if any(abs(p[2]) > 1e-9 for p in entity.get_points("xyb")) or abs(entity.dxf.elevation) > tolerance_mm:
                    issues.append(f"{identity}: curved/off-plane frame")
                gray = None
            else:
                issues.append(f"{identity}: wrong primitive for {role}")
                continue
            if gray is not None and entity.dxf.get("true_color") != ((gray << 16) | (gray << 8) | gray):
                issues.append(f"{identity}: notation/tone intensity differs")
            for points in point_groups:
                points = [(float(x) - ground.dxf.start.x, float(y) - ground.dxf.start.y) for x, y in points]
                match = next((i for i, (marker, target) in enumerate(remaining)
                              if marker == role and len(points) == len(target)
                              and any(all(math.dist(a, b) <= tolerance_mm for a, b in zip(points, ordered))
                                      for base in (target, list(reversed(target)))
                                      for ordered in [base[j:]+base[:j] for j in range(len(base))])), None)
                if match is None:
                    issues.append(f"{identity}: wrong, duplicate or displaced {role} geometry")
                else:
                    remaining.pop(match)
        if remaining:
            issues.append(f"{identity}: missing actual detail {','.join(row[0] for row in remaining)}")
    if missing and not any("ELEVATION_DETAIL_GAP" in _xdata_markers(entity)
                           and _xdata_mapping(entity).get("direction") == direction
                           and entity.dxftype() == "TEXT"
                           and "Opening assembly missing" in entity.dxf.text for entity in entities):
        issues.append("missing profiles have no visible gap note")
    if not missing and any("ELEVATION_DETAIL_GAP" in _xdata_markers(entity)
                           and _xdata_mapping(entity).get("direction") == direction for entity in entities):
        issues.append("false opening assembly gap without unresolved source")
    _record_check(checks, errors, name=f"{file_name}:elevation_joinery:{direction}",
        passed=not issues, error=f"{file_name} {direction} joinery: {'; '.join(issues)}",
        evidence={"policy": "scaffold.elevation_joinery_truth/1", "issues": issues,
                  "source_profile_gaps": missing, "expected_primitives": expected_count,
                  "source_unframed_openings": sorted(unframed),
                  "actual_primitives": len(actual) + len(circles), "detail_completeness": "NEEDS_EVIDENCE" if missing else "SOURCE_DETAIL_CHECKED"})


def _verify_elevation_roof(
    *, entities: list[Any], direction: str, ground: Any, document: Any,
    composition: Mapping[str, Any], axis: int, reverse: bool, view_min: float, view_max: float,
    file_name: str, tolerance_mm: float, checks: list[dict[str, Any]], errors: list[str],
) -> None:
    """Independent source projection and actual hatch grammar, not recipe output."""
    from ezdxf.math import Vec2, convex_hull_2d

    from app.services.generators.geometry_loader import validate_frozen_roof_geometry
    from app.services.generators.roof_material_presentation import irregular_roof_outline

    eye = {"SOUTH": (0, -1), "NORTH": (0, 1), "WEST": (-1, 0), "EAST": (1, 0)}[direction]
    outlines = [entity for entity in entities if "ELEVATION_ROOF_PROFILE" in _xdata_markers(entity)
                and _xdata_mapping(entity).get("direction") == direction]
    covers = [entity for entity in entities if "ELEVATION_ROOF_COVERING" in _xdata_markers(entity)
              and _xdata_mapping(entity).get("direction") == direction]
    expected_edges: set[tuple[str, tuple[tuple[float, float], ...]]] = set()
    expected_faces = {}
    expected_fascia = {}
    source_gaps = []
    material_patterns = {"concrete_tile": "SCAFFOLD_TILE_COURSES", "clay_tile": "SCAFFOLD_TILE_COURSES",
                         "metal_sheet": "SCAFFOLD_METAL_SEAMS", "standing_seam_metal_sheet": "SCAFFOLD_METAL_SEAMS",
                         "metal_sheet_solar_ready": "SCAFFOLD_METAL_SEAMS"}
    issues = []
    for plane in _rows((composition.get("roof") or {}).get("planes")):
        identity = str(plane.get("id", plane.get("label", "roof")))
        solved = (plane.get("properties") or {}).get("solved_geometry")
        if solved is None:
            source_gaps.append(f"{identity}: frozen roof geometry missing")
            continue
        solved = validate_frozen_roof_geometry(solved, plane["vertices"])
        def project(p: Sequence[float]) -> tuple[float, float]:
            return view_max - p[axis] if reverse else p[axis] - view_min, float(p[2])
        trim = (plane.get("properties") or {}).get("edge_trim")
        if trim is None:
            source_gaps.append(f"{identity}: fascia source missing")
            if not any("ELEVATION_FASCIA_GAP" in _xdata_markers(entity)
                       and _xdata_mapping(entity).get("direction") == direction
                       and _xdata_mapping(entity).get("roof_plane_id") == identity
                       and entity.dxftype() == "TEXT" and entity.dxf.text.strip() for entity in entities):
                issues.append("missing fascia source has no visible gap note")
        else:
            from app.services.calculators.roof_geometry import DECLARED_ROOF_SOLVERS, validate_roof_edge_trim
            validate_roof_edge_trim(trim, solved)
            boundary = solved["boundary_mm"]
            centre = [sum(p[i] for p in boundary)/len(boundary) for i in (0, 1)]
            for kind in ("eaves", "verges"):
                for index, (a, b) in enumerate(solved[kind], 1):
                    normal = (a[1]-b[1], b[0]-a[0])
                    if (solved["solver_id"] in DECLARED_ROOF_SOLVERS
                            or sum(normal[i]*((a[i]+b[i])/2-centre[i]) for i in (0, 1)) < 0):
                        normal = tuple(-v for v in normal)
                    if sum(normal[i]*eye[i] for i in (0, 1)) <= 1e-9:
                        continue
                    drop = trim["fascia_drop_mm"]
                    vertices = [a, b, [b[0], b[1], b[2]-drop], [a[0], a[1], a[2]-drop]]
                    expected_fascia[(identity, f"{kind.upper()}-{index}")] = (
                        [project(point) for point in vertices], trim["checksum"], trim["source_status"])
        edges = irregular_roof_outline(solved, project)
        if edges is None:
            all_points = sorted({project(point) for face in solved["faces"] for point in face["vertices_mm"]})
            hull = [tuple(p) for p in convex_hull_2d(all_points)] if len(all_points) >= 3 else all_points
            edges = list(zip(hull, hull[1:] + hull[:1]))
        for face in solved["faces"]:
            nx, ny, nz = face["normal"]
            if nx * eye[0] + ny * eye[1] <= 1e-9:
                continue
            polygon = [project(point) for point in face["vertices_mm"]]
            area = sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(polygon, polygon[1:]+polygon[:1])) / 2
            if abs(area) <= 1e-6:
                continue
            edges.extend(zip(polygon, polygon[1:] + polygon[:1]))
            material = str(plane.get("material") or "").strip().casefold()
            if material not in material_patterns:
                source_gaps.append(f"{identity}: covering profile missing")
                if not any("ELEVATION_ROOF_MATERIAL_GAP" in _xdata_markers(entity)
                           and _xdata_mapping(entity).get("direction") == direction
                           and _xdata_mapping(entity).get("roof_plane_id") == identity
                           and entity.dxftype() == "TEXT" and entity.dxf.text.strip()
                           for entity in entities):
                    issues.append("missing covering profile has no visible gap note")
                continue
            horizontal = math.hypot(nx, ny)
            sign = -1 if reverse else 1
            fall = Vec2(sign * (nx, ny)[axis] / horizontal, -horizontal / nz).normalize()
            course = Vec2(sign * (-ny, nx)[axis] / horizontal, 0).normalize()
            expected_faces[(identity, str(face["id"]))] = (polygon, fall, course, material,
                                                         material_patterns[material], solved["geometry_sha256"])
        expected_edges.update((identity, tuple(sorted((a, b)))) for a, b in edges if math.dist(a, b) > 1e-7)
    fascia = [entity for entity in entities if "ELEVATION_FASCIA" in _xdata_markers(entity)
              and _xdata_mapping(entity).get("direction") == direction]
    keys = [(_xdata_mapping(entity).get("roof_plane_id"), _xdata_mapping(entity).get("edge_id")) for entity in fascia]
    if len(keys) != len(expected_fascia) or set(keys) != set(expected_fascia):
        issues.append("fascia inventory differs from visible source outer edges")
    for entity, key in zip(fascia, keys):
        if key not in expected_fascia or ground is None:
            continue
        polygon, checksum, status = expected_fascia[key]
        tags = _xdata_mapping(entity)
        if (entity.dxftype() != "LWPOLYLINE" or not entity.closed or len(entity) != 4
                or tuple(entity.dxf.extrusion) != (0, 0, 1) or abs(entity.dxf.elevation) > tolerance_mm
                or entity.dxf.layer != "A-ROOF-EDGE" or entity.dxf.true_color != 0x262626):
            issues.append("fascia is not a readable editable planar contour")
            continue
        points = list(entity.get_points("xyb"))
        actual = [(x-ground.dxf.start.x, y-ground.dxf.start.y) for x, y, _ in points]
        if (any(abs(p[2]) > 1e-9 for p in points)
                or any(math.dist(a, b) > tolerance_mm for a, b in zip(actual, polygon))
                or tags.get("trim_checksum") != checksum or tags.get("source_status") != status):
            issues.append("fascia dimensions, placement or source lineage drift")
    actual_edges = []
    for entity in outlines:
        if entity.dxftype() != "LWPOLYLINE" or entity.closed or len(entity) != 2 or ground is None:
            issues.append("roof outline is not an editable two-point source edge")
            continue
        points = [(float(x)-ground.dxf.start.x, float(y)-ground.dxf.start.y) for x, y in entity.get_points("xy")]
        if any(abs(p[2]) > 1e-9 for p in entity.get_points("xyb")) or abs(entity.dxf.elevation) > tolerance_mm:
            issues.append("curved or off-plane roof outline")
        actual_edges.append((_xdata_mapping(entity).get("roof_plane_id"), tuple(sorted(points))))
    unmatched = list(expected_edges)
    for actual_plane_id, edge in actual_edges:
        match = next((i for i, (key, target) in enumerate(unmatched)
                      if key == actual_plane_id and all(math.dist(a, b) <= tolerance_mm for a, b in zip(edge, target))), None)
        if match is None:
            issues.append("unexpected, duplicate or displaced roof silhouette/visible edge")
        else:
            unmatched.pop(match)
    if unmatched:
        issues.append("missing source roof silhouette/visible edges")
    viewport = next((row for row in document.layouts.get("A-401").query("VIEWPORT") if row.dxf.id > 1), None)
    scale = viewport.dxf.view_height / viewport.dxf.height if viewport is not None else 0
    actual_keys = [(_xdata_mapping(entity).get("roof_plane_id"), _xdata_mapping(entity).get("face_id")) for entity in covers]
    if len(actual_keys) != len(expected_faces) or set(actual_keys) != set(expected_faces):
        issues.append("covering inventory differs from observer-facing source faces")
    for entity, key in zip(covers, actual_keys):
        if key not in expected_faces or ground is None:
            continue
        polygon, fall, course, material, pattern, digest = expected_faces[key]
        tags = _xdata_mapping(entity)
        if tags.get("material") != material or tags.get("geometry_sha256") != digest or tags.get("recipe") != "scaffold.roof_covering_notation/1":
            issues.append("covering source/material/recipe differs")
        if entity.dxftype() != "HATCH" or entity.dxf.solid_fill or entity.dxf.pattern_name != pattern:
            issues.append("missing editable material-specific hatch pattern")
            continue
        if (tuple(entity.dxf.extrusion) != (0, 0, 1) or abs(entity.dxf.elevation.z) > tolerance_mm
                or entity.dxf.true_color != 0x8C8C8C):
            issues.append("off-plane or unreadable roof covering")
        paths = list(entity.paths)
        if len(paths) != 1 or not hasattr(paths[0], "vertices") or not paths[0].is_closed:
            issues.append("invalid clipped roof face boundary")
            continue
        vertices = [(float(p[0])-ground.dxf.start.x, float(p[1])-ground.dxf.start.y) for p in paths[0].vertices]
        if (len(vertices) != len(polygon) or any(abs(p[2]) > 1e-9 for p in paths[0].vertices)
                or not any(all(math.dist(a, b) <= tolerance_mm for a, b in zip(vertices, ordered))
                           for ordered in [polygon[j:]+polygon[:j] for j in range(len(polygon))])):
            issues.append("covering boundary extends outside or differs from source face")
        origin = Vec2(polygon[0]) + Vec2(ground.dxf.start)
        spacing = scale * (3 if pattern == "SCAFFOLD_METAL_SEAMS" else 2)
        angle = math.degrees(math.atan2(fall.y, fall.x))
        definitions = [(angle, origin, course * spacing, [])] if pattern == "SCAFFOLD_METAL_SEAMS" else [
            (math.degrees(math.atan2(course.y, course.x)), origin, fall * spacing, []),
            (angle, origin, course * (2*spacing), [spacing, -spacing]),
            (angle, origin + course * spacing + fall * spacing, course * (2*spacing), [spacing, -spacing])]
        lines = entity.pattern.lines if entity.pattern is not None else []
        if len(lines) != len(definitions) or scale <= 0:
            issues.append("covering course/joint definitions missing")
            continue
        for line, (expected_angle, base, offset, dashes) in zip(lines, definitions):
            if (abs((line.angle - expected_angle + 180) % 360 - 180) > 1e-6
                    or line.base_point.distance(base) > tolerance_mm or line.offset.distance(offset) > tolerance_mm
                    or len(line.dash_length_items) != len(dashes)
                    or any(abs(a-b) > tolerance_mm for a, b in zip(line.dash_length_items, dashes))):
                issues.append("wrong roof material axes, paper density, joints or stable pattern origin")
    if not expected_edges and not outlines and not any("ELEVATION_ROOF_GAP" in _xdata_markers(entity)
                                                     and _xdata_mapping(entity).get("direction") == direction
                                                     and entity.dxftype() == "TEXT" and entity.dxf.text.strip()
                                                     for entity in entities):
        issues.append("unresolved roof has no visible gap note")
    _record_check(checks, errors, name=f"{file_name}:elevation_roof:{direction}", passed=not issues,
        error=f"{file_name} {direction} roof: {'; '.join(issues)}",
        evidence={"policy": "scaffold.elevation_roof_truth/1", "issues": issues, "source_gaps": source_gaps,
                  "expected_edges": len(expected_edges), "actual_edges": len(actual_edges),
                  "expected_visible_faces": len(expected_faces), "actual_coverings": len(covers),
                  "expected_fascia_faces": len(expected_fascia), "actual_fascia_faces": len(fascia)})


@dataclass(frozen=True)
class _WallHeadSource:
    floor_id: str
    upper_floor_id: str
    slab_hash: str
    footprint: Any
    bottom: float
    top: float


def _read_wall_head_source(
    floor: Mapping[str, Any], wall: Mapping[str, Any], floors_by_id: Mapping[str, Any], tolerance_mm: float,
) -> _WallHeadSource:
    """Reconstruct the physical slab contact from the packaged source geometry."""
    head = wall["wall_head_assembly"]
    floor_id, wall_id = str(floor["floor_id"]), str(wall["id"])
    upper_id = str(head["upper_floor_id"])
    upper = floors_by_id[upper_id]
    slab = upper["floor_plate_source"]
    slab_hash = slab["profile_sha256"]
    slab_region = read_floor_plate_region_mm(slab, floor_id=upper_id, floor_number=int(upper["floor_number"]))
    bottom = float(floor["level_z_mm"]) + float(wall["height_mm"])
    top = float(upper["level_z_mm"]) - float(upper["slab_thickness_mm"])
    ax, ay, bx, by, thickness = (float(wall[key]) for key in
        ("start_x_mm", "start_y_mm", "end_x_mm", "end_y_mm", "thickness_mm"))
    length = math.hypot(bx-ax, by-ay)
    if length <= .01 or thickness <= 0 or not all(math.isfinite(v) for v in (length, thickness, bottom, top)):
        raise ValueError("invalid frozen wall-head contact dimensions")
    nx, ny = (ay-by)*thickness/(2*length), (bx-ax)*thickness/(2*length)
    strip = ShapePolygon([(ax+nx, ay+ny), (bx+nx, by+ny), (bx-nx, by-ny), (ax-nx, ay-ny)])
    physical = slab_region.intersection(strip)
    published = shape(head["footprint_mm"])
    opening_ids = sorted(str(row["id"]) for row in _rows(floor.get("openings"))
                         if str(row.get("host_wall_segment_id")) == wall_id)
    if (head.get("wall_id") != wall_id or head.get("floor_id") != floor_id
            or str(head.get("room_id")) != str(wall.get("room_id"))
            or wall.get("is_structural") is not False or head.get("supports_gravity") is not False
            or head.get("status") != "PRELIMINARY" or head.get("engineer_review") != "PENDING"
            or int(upper["floor_number"]) != int(floor["floor_number"]) + 1
            or head.get("slab_profile_sha256") != slab_hash or head.get("opening_ids") != opening_ids
            or top <= bottom or not math.isfinite(float(head["top_z_mm"]))
            or not math.isfinite(float(head["bottom_z_mm"]))
            or abs(float(head["top_z_mm"]) - top) > tolerance_mm
            or abs(float(head["bottom_z_mm"]) - bottom) > tolerance_mm
            or not published.is_valid or physical.area <= 1e-6
            or strip.difference(slab_region).area <= 1e-6
            or published.symmetric_difference(physical).area > 1e-5):
        raise ValueError("wall-head source differs from slab contact, wall or opening inventory")
    return _WallHeadSource(floor_id, upper_id, slab_hash, physical, bottom, top)


def _verify_elevation_storeys(
    *, entities: list[Any], floors: list[Mapping[str, Any]], direction: str,
    axis: int, reverse: bool, view_min: float, view_max: float, ground: Any,
    expected_walls: Mapping[str, Any], wall_heads: Mapping[str, _WallHeadSource],
    file_name: str, tolerance_mm: float,
    checks: list[dict[str, Any]], errors: list[str],
) -> None:
    """Measure slab edges and declared source gaps without calling a renderer."""
    selected_floors = {value[0] for value in expected_walls.values()}
    source_floors = [floor for floor in floors if str(floor.get("floor_id")) in selected_floors]
    expected = {}
    profile_floors = set()
    source_gaps = set()
    net_regions = {}
    for floor in source_floors:
        floor_id = str(floor["floor_id"])
        thickness = floor.get("slab_thickness_mm")
        if thickness is None or (not isinstance(thickness, bool) and thickness == 0):
            source_gaps.add(f"FLOOR_SLAB_SOURCE_MISSING:L{floor['floor_number']}")
            continue
        if isinstance(thickness, bool) or not math.isfinite(float(thickness)) or float(thickness) < 0:
            raise ValueError("Invalid frozen slab thickness")
        profile = floor.get("floor_plate_source")
        if profile is not None:
            if not isinstance(profile, dict):
                raise ValueError("FLOOR_PLATE_SOURCE: frozen drawing profile must be a mapping")
            region = read_floor_plate_region_mm(profile, floor_id=floor_id, floor_number=int(floor["floor_number"]))
            net_regions[floor_id] = region
            parts = [region] if isinstance(region, ShapePolygon) else list(region.geoms)
            # Independent interval oracle:union projected source components as
            # 1mm-high domains,not a renderer's merged ranges or a global hull.
            bands = []
            for part in parts:
                coordinates = [view_max-p[axis] if reverse else p[axis]-view_min for p in part.exterior.coords]
                left, right = min(coordinates), max(coordinates)
                if right-left > .01:
                    bands.append(shape_box(left, 0, right, 1))
            merged = unary_union(bands)
            segments = [merged] if isinstance(merged, ShapePolygon) else list(merged.geoms)
            intervals = sorted((part.bounds[0], part.bounds[2]) for part in segments if not part.is_empty)
            profile_floors.add(floor_id)
        else:
            footprint = _point_rows(floor.get("footprint"))
            twice_area = sum(a[0]*b[1]-a[1]*b[0] for a, b in zip(footprint, footprint[1:]+footprint[:1]))
            if (len(footprint) < 3 or abs(twice_area) <= 1e-6
                    or not all(math.isfinite(v) for point in footprint for v in point)):
                source_gaps.add(f"FLOOR_SLAB_OUTLINE_MISSING:L{floor['floor_number']}")
                continue
            coordinates = [view_max-p[axis] if reverse else p[axis]-view_min for p in footprint]
            intervals = [(min(coordinates), max(coordinates))]
            net_regions[floor_id] = ShapePolygon(footprint)
        top = float(floor["level_z_mm"])
        bottom = top-float(thickness)
        for index, (left, right) in enumerate(intervals):
            if right-left <= .01:
                source_gaps.add(f"FLOOR_SLAB_OUTLINE_MISSING:L{floor['floor_number']}")
                continue
            span_identity = f"{floor_id}:{index}" if profile is not None else floor_id
            expected[span_identity] = (floor, [(left, bottom), (right, bottom), (right, top), (left, top)])
    ordered = sorted(source_floors, key=lambda row: float(row["level_z_mm"]))
    along_keys = ("start_x_mm", "end_x_mm") if axis == 0 else ("start_y_mm", "end_y_mm")
    across_keys = ("start_y_mm", "end_y_mm") if axis == 0 else ("start_x_mm", "end_x_mm")

    def source_wall_strip(row: Mapping[str, Any]) -> Any:
        width = float(row.get("thickness_mm") or 0.)
        if not math.isfinite(width) or width <= 0.:
            return None
        a = float(row["start_x_mm"]), float(row["start_y_mm"])
        b = float(row["end_x_mm"]), float(row["end_y_mm"])
        length = math.dist(a, b)
        if length <= .01:
            return None
        nx, ny = (a[1]-b[1])*width/2./length, (b[0]-a[0])*width/2./length
        return ShapePolygon([(a[0]+nx, a[1]+ny), (b[0]+nx, b[1]+ny),
                             (b[0]-nx, b[1]-ny), (a[0]-nx, a[1]-ny)])

    for lower, upper in pairwise(ordered):
        upper_slabs = [slab for slab in expected.values() if str(slab[0]["floor_id"]) == str(upper["floor_id"])]
        if not upper_slabs:
            continue
        upper_walls = [wall for wall in _rows(upper.get("wall_segments")) if str(wall.get("id")) in expected_walls]
        for wall in _rows(lower.get("wall_segments")):
            if str(wall.get("id")) not in expected_walls:
                continue
            first = (float(wall["start_x_mm"]), float(wall["start_y_mm"]))
            second = (float(wall["end_x_mm"]), float(wall["end_y_mm"]))
            lo, hi = sorted((first[axis], second[axis]))
            upper_region = net_regions[str(upper["floor_id"])]
            lower_strip = source_wall_strip(wall)
            has_contact = False
            for other in upper_walls:
                if (max(abs(float(other[key])-first[1-axis]) for key in across_keys) > 1
                        or min(hi, max(float(other[key]) for key in along_keys))
                        - max(lo, min(float(other[key]) for key in along_keys)) <= .01):
                    continue
                upper_strip = source_wall_strip(other)
                if (not upper_region.is_valid or lower_strip is None or upper_strip is None
                        or upper_region.intersection(lower_strip).intersection(upper_strip).area > 1e-6):
                    has_contact = True
                    break
            projected = sorted(view_max-v if reverse else v-view_min for v in (lo, hi))
            head = wall_heads.get(str(wall["id"]))
            resolved = head is not None and head.upper_floor_id == str(upper["floor_id"])
            if (has_contact and any(min(projected[1], slab[1][1][0])-max(projected[0], slab[1][0][0]) > .01
                                for slab in upper_slabs)
                    and abs(float(lower["level_z_mm"])+float(wall["height_mm"])-upper_slabs[0][1][0][1]) > 1
                    and not resolved):
                source_gaps.add(f"STOREY_JUNCTION_UNRESOLVED:L{lower['floor_number']}-L{upper['floor_number']}")
    actual = [entity for entity in entities if "ELEVATION_SLAB" in _xdata_markers(entity)
              and _xdata_mapping(entity).get("direction") == direction]
    issues = []
    def slab_identity(data: Mapping[str, str]) -> str | None:
        floor_id = data.get("floor_id")
        return f"{floor_id}:{data.get('span_index')}" if floor_id in profile_floors else floor_id

    actual_ids = [slab_identity(_xdata_mapping(entity)) for entity in actual]
    if len(actual_ids) != len(expected) or set(actual_ids) != set(expected):
        issues.append("slab inventory differs from frozen floors")
    for entity in actual:
        identity = slab_identity(_xdata_mapping(entity))
        if identity not in expected or ground is None:
            issues.append("slab has no source or facade datum")
            continue
        if (entity.dxftype() != "LWPOLYLINE" or not entity.closed
                or tuple(entity.dxf.extrusion) != (0, 0, 1) or abs(entity.dxf.elevation) > tolerance_mm):
            issues.append(f"{identity}: slab is not a closed editable planar contour")
            continue
        data = _xdata_mapping(entity)
        floor, corners = expected[identity]
        if data.get("sheet_layout") != f"ELEV-{direction}" or data.get("floor_number") != str(floor["floor_number"]):
            issues.append(f"{identity}: wrong slab floor/view identity")
        vertices = list(entity.get_points("xyb"))
        if len(vertices) != 4 or any(abs(point[2]) > 1e-9 for point in vertices):
            issues.append(f"{identity}: curved or incomplete slab contour")
            continue
        remaining = list(corners)
        for x, y, _bulge in vertices:
            point = (x-ground.dxf.start.x, y-ground.dxf.start.y)
            match = next((i for i, corner in enumerate(remaining)
                          if all(math.isfinite(v) for v in point) and math.dist(point, corner) <= tolerance_mm), None)
            if match is None:
                issues.append(f"{identity}: sourced slab endpoint/level/thickness differs")
                break
            remaining.pop(match)
        if remaining:
            issues.append(f"{identity}: slab corners incomplete")
        if any((abs(a[0]-b[0]) <= 1e-6) == (abs(a[1]-b[1]) <= 1e-6)
               for a, b in zip(vertices, vertices[1:]+vertices[:1])):
            issues.append(f"{identity}: crossed slab edges")
    notes = [entity for entity in entities if "ELEVATION_STOREY_GAP" in _xdata_markers(entity)
             and _xdata_mapping(entity).get("direction") == direction]
    declared = {str(tag.value).split("=", 1)[1] for note in notes for tag in note.get_xdata(APPID_SCAFFOLD)
                if tag.code == 1000 and str(tag.value).startswith("gap_code=")}
    if (declared != source_gaps or len(notes) != bool(source_gaps)
            or any(note.dxftype() not in {"TEXT", "MTEXT"} for note in notes)):
        issues.append("source junction/slab gaps are missing or invented")
    elif notes and not all("source incomplete" in (note.dxf.text if note.dxftype() == "TEXT" else note.plain_text())
                          and not note.dxf.invisible for note in notes):
        issues.append("source gap note is not human-readable/visible")
    _record_check(checks, errors, name=f"{file_name}:elevation_storey_projection:{direction}",
        passed=not issues, error=f"{file_name} {direction} storeys: {'; '.join(issues)}",
        evidence={"policy": "scaffold.elevation_storey_truth/1", "source_gaps": sorted(source_gaps),
                  "expected_slabs": len(expected), "actual_slabs": len(actual),
                  "tolerance_mm": tolerance_mm, "issues": issues})


def _section_entity_is_plotted(document: Any, entity: Any) -> bool:
    from app.services.generators.cad_rendered_drafting_gate import (
        _entity_bounds,
        _entity_outside_viewport,
    )

    if entity.dxf.get("invisible", 0) or entity.dxf.layer not in document.layers:
        return False
    layer = document.layers.get(entity.dxf.layer)
    if layer.is_off() or layer.is_frozen() or not layer.dxf.plot:
        return False
    sheet_id = _xdata_mapping(entity).get("cad_sheet_id")
    if sheet_id is None:
        return True  # Direct raw model-space tests have no package layout.
    if sheet_id not in document.layouts.names():
        return False
    viewports = [row for row in document.layouts.get(sheet_id).query("VIEWPORT") if row.dxf.id > 1]
    if len(viewports) != 1:
        return False
    viewport = viewports[0]
    bounds = _entity_bounds(entity)
    return (entity.dxf.layer.casefold() not in {name.casefold() for name in viewport.frozen_layers}
            and bounds is not None and not _entity_outside_viewport(bounds, viewport))


def _section_gap_text_is_readable(document: Any, entity: Any) -> bool:
    if entity.dxftype() != "TEXT":
        return False
    height = float(entity.dxf.height)
    if not math.isfinite(height) or height <= 0:
        return False
    sheet_id = _xdata_mapping(entity).get("cad_sheet_id")
    if sheet_id is None:
        return height >= 150.  # Preserve the uncomposed raw section contract.
    if sheet_id not in document.layouts.names():
        return False
    views = [v for v in document.layouts.get(sheet_id).query("VIEWPORT") if v.dxf.id > 1]
    if len(views) != 1 or views[0].dxf.status <= 0:
        return False
    paper_height, model_height = float(views[0].dxf.height), float(views[0].dxf.view_height)
    return (math.isfinite(paper_height) and math.isfinite(model_height)
            and paper_height > 0 and model_height > 0
            and height*paper_height/model_height >= 2.5-1e-6)


def _verify_section_roof_projection(
    *, document: Any, file_name: str, composition: Mapping[str, Any],
    tolerance_mm: float, checks: list[dict[str, Any]], errors: list[str],
) -> None:
    """Read source face/section intersections independently of the drawing helper."""
    from app.services.generators.geometry_loader import validate_frozen_roof_geometry

    planes = _rows((composition.get("roof") or {}).get("planes"))
    frozen = [row for row in planes if (row.get("properties") or {}).get("solved_geometry")]
    if not frozen:
        return  # Legacy missing faces are not certified by this frozen-face gate.
    entities = list(document.modelspace())
    sections = _rows(composition.get("section_lines"))
    layouts = {f"SECTION-{row['section_id']}" for row in sections}
    actual = [row for row in entities if "SECTION_ROOF_PROFILE" in _xdata_markers(row)]
    _record_check(checks, errors, name=f"{file_name}:section_roof_inventory",
        passed=all(_xdata_mapping(row).get("sheet_layout") in layouts for row in actual),
        error=f"{file_name} roof profile has unknown source section")
    for section in sections:
        identity = str(section["section_id"])
        layout = f"SECTION-{identity}"
        sx, sy, ex, ey = [float(section[key]) for key in
            ("start_x_mm", "start_y_mm", "end_x_mm", "end_y_mm")]
        length = math.hypot(ex-sx, ey-sy)
        if length <= 1e-7 or not all(math.isfinite(v) for v in (sx, sy, ex, ey)):
            raise ValueError("invalid roof section coordinates")
        dx, dy = (ex-sx)/length, (ey-sy)/length
        expected = {}
        for plane in frozen:
            solved = validate_frozen_roof_geometry(plane["properties"]["solved_geometry"], plane["vertices"])
            roof_id = str(plane.get("id", plane.get("label", "roof")))
            for face in solved["faces"]:
                boundaries = {0., length}
                vertices = face["vertices_mm"]
                region = ShapePolygon([vertex[:2] for vertex in vertices])
                if not region.is_valid or region.area <= 1e-7:
                    raise ValueError(f"invalid roof section face {face['id']}")
                for a, b in zip(vertices, vertices[1:]+vertices[:1]):
                    da = (a[0]-sx)*dy-(a[1]-sy)*dx
                    db = (b[0]-sx)*dy-(b[1]-sy)*dx
                    if abs(da) <= 1e-7:
                        boundaries.add((a[0]-sx)*dx+(a[1]-sy)*dy)
                    if da*db < 0:
                        t = da/(da-db)
                        boundaries.add((a[0]+t*(b[0]-a[0])-sx)*dx+(a[1]+t*(b[1]-a[1])-sy)*dy)
                ordered = sorted(s for s in boundaries if 0. <= s <= length)
                intervals: list[tuple[float, float]] = []
                for lo,hi in zip(ordered,ordered[1:]):
                    mid = (lo+hi)/2.
                    point = ShapePoint(sx+mid*dx, sy+mid*dy)
                    if hi-lo <= 1e-7 or region.distance(point) > 1e-7:
                        continue
                    if intervals and intervals[-1][1] == lo:
                        intervals[-1] = intervals[-1][0],hi
                    else:
                        intervals.append((lo,hi))
                x,y,z = vertices[0]
                nx,ny,nz = face["normal"]
                if nz <= 0 or not all(math.isfinite(v) for v in (nx,ny,nz)):
                    raise ValueError(f"invalid roof section face normal {face['id']}")
                for lo,hi in intervals:
                    pair = tuple((s,z-(nx*(sx+s*dx-x)+ny*(sy+s*dy-y))/nz) for s in (lo,hi))
                    key = (roof_id, tuple(tuple(round(v,6) for v in point) for point in pair))
                    expected[key] = solved["geometry_sha256"]
        issues = []
        datums = [row for row in entities if "SECTION_GROUND" in _xdata_markers(row)
                  and _xdata_mapping(row).get("section_id") == identity]
        rows = [row for row in actual if _xdata_mapping(row).get("sheet_layout") == layout]
        remaining = dict(expected)
        if len(datums) != 1 or datums[0].dxftype() != "LINE":
            issues.append("missing/duplicate section datum")
        else:
            origin = datums[0].dxf.start
            for row in rows:
                tags = _xdata_mapping(row)
                if (row.dxftype() != "LWPOLYLINE" or row.closed
                        or not row.dxf.layer.startswith("A-ROOF")
                        or row.dxf.color != 256 or row.dxf.hasattr("true_color")
                        or row.dxf.hasattr("transparency")
                        or abs(row.dxf.elevation) > 1e-9
                        or tuple(row.dxf.extrusion) != (0.0, 0.0, 1.0)
                        or not _section_entity_is_plotted(document, row)):
                    issues.append("roof cut is not a visible editable open polyline")
                    continue
                roof_cut_points = list(row.get_points("xyb"))
                if len(roof_cut_points) != 2 or any(abs(p[2]) > 1e-12 for p in roof_cut_points):
                    issues.append("roof cut has unexpected vertices or arcs")
                    continue
                actual_cut_pair = sorted((p[0]-origin.x, p[1]-origin.y) for p in roof_cut_points)
                match = next((key for key, digest in remaining.items()
                    if key[0] == tags.get("roof_plane_id") and digest == tags.get("geometry_sha256")
                    and tags.get("projection_status") == "cut" and all(
                        math.dist(a, b) <= tolerance_mm for a, b in zip(actual_cut_pair, key[1]))), None)
                if match is None:
                    issues.append(f"{row.dxf.handle}: unexpected/duplicate/wrong-source roof cut")
                else:
                    del remaining[match]
        if remaining:
            issues.append(f"missing source roof intervals: {list(remaining)}")
        _record_check(checks, errors, name=f"{file_name}:section_roof_projection:{identity}",
            passed=not issues, error=f"{file_name} section {identity} roof: {'; '.join(issues)}",
            evidence={"expected_intervals": len(expected), "actual_intervals": len(rows), "issues": issues})


def _verify_section_cut_poche(
    *, document: Any, file_name: str, checks: list[dict[str, Any]], errors: list[str],
) -> None:
    """Match actual fill paths to contours validated by the independent source gates."""
    entities = list(document.modelspace())
    identity_fields = ("section_id", "floor_id", "wall_id", "span_index", "material_span_index")
    for kind in ("SECTION_WALL", "SECTION_SLAB"):
        contours = [row for row in entities if kind in _xdata_markers(row)]
        fills = [row for row in entities if f"{kind}_POCHE" in _xdata_markers(row)]
        issues = []
        expected = {}
        for contour in contours:
            tags = _xdata_mapping(contour)
            key = tuple(tags.get(field) for field in identity_fields)
            if key in expected or contour.dxftype() != "LWPOLYLINE":
                issues.append(f"{key}: invalid or duplicate source contour")
                continue
            expected[key] = contour
        seen = set()
        for fill in fills:
            tags = _xdata_mapping(fill)
            key = tuple(tags.get(field) for field in identity_fields)
            contour = expected.get(key)
            if contour is None or key in seen:
                issues.append(f"{key}: unexpected or duplicate cut fill")
                continue
            seen.add(key)
            if (fill.dxftype() != "HATCH" or not fill.dxf.solid_fill
                    or fill.dxf.layer != contour.dxf.layer.replace("A-WALL", "A-WALL-HATCH", 1)
                    or fill.dxf.color != 256 or fill.dxf.hasattr("true_color")
                    or fill.dxf.hasattr("transparency")
                    or tags.get("graphic_recipe") != "generic_cut_poche/1"
                    or not _section_entity_is_plotted(document, fill)):
                issues.append(f"{key}: cut fill is not visible editable solid poche")
                continue
            paths = list(fill.paths)
            if len(paths) != 1 or not hasattr(paths[0], "vertices") or not paths[0].is_closed:
                issues.append(f"{key}: invalid cut fill boundary")
                continue
            actual = [(float(vertex[0]), float(vertex[1])) for vertex in paths[0].vertices]
            wanted = list(contour.get_points("xy"))
            if (any(abs(vertex[2]) > 1e-12 for vertex in paths[0].vertices)
                    or len(actual) != len(wanted) or any(
                abs(x-u) > 1e-6 or abs(y-v) > 1e-6
                for (x, y), (u, v) in zip(actual, wanted)
            )):
                issues.append(f"{key}: cut fill differs from source-validated material span")
        missing = set(expected) - seen
        if missing:
            issues.append(f"missing cut fills: {sorted(missing, key=str)}")
        _record_check(checks, errors, name=f"{file_name}:section_cut_poche:{kind}",
            passed=not issues, error=f"{file_name} {kind} cut poche: {'; '.join(issues)}",
            evidence={"expected": len(expected), "actual": len(fills), "issues": issues})


def _verify_section_slab_projection(
    *, document: Any, file_name: str, composition: Mapping[str, Any],
    tolerance_mm: float, checks: list[dict[str, Any]], errors: list[str],
) -> None:
    """Independently intersect source edges, then measure emitted cut slabs."""
    from ezdxf.math import Vec2, is_point_in_polygon_2d

    entities = list(document.modelspace())

    def plotted(entity: Any) -> bool:
        return _section_entity_is_plotted(document, entity)

    sections = _rows(composition.get("section_lines"))
    floors = _rows(composition.get("floors"))
    stairs = _rows(composition.get("stair_shafts"))
    if not stairs and composition.get("stair_shaft"):
        stairs = [composition["stair_shaft"]]
    voids_by_floor: dict[str, list[list[tuple[float, float]]]] = {}
    for shaft in stairs:
        source = (shaft.get("properties") or {}).get("stair_geometry") or {}
        if "upper_slab_opening" in source:
            opening = source["upper_slab_opening"]
            upper = next((row for row in floors if row["floor_number"] == shaft["top_floor_number"]), None)
            if (not isinstance(opening, Mapping) or upper is None
                    or opening.get("boundary_ref") != "upper_void_vertices_mm"
                    or opening.get("source_status") != "derived_preliminary"
                    or opening.get("coordination_status") != "needs_engineer_review"
                    or opening.get("source_rule") != source.get("solver_id")
                    or abs(float(opening["floor_level_mm"])-float(upper["level_z_mm"])) > 1e-6):
                raise ValueError("Invalid frozen stair slab-opening proposal")
            voids_by_floor.setdefault(str(upper["floor_id"]), []).append(_point_rows(source["upper_void_vertices_mm"]))
    source_ids = [str(row["section_id"]) for row in sections]
    grounds = [entity for entity in entities if "SECTION_GROUND" in _xdata_markers(entity)]
    actual_ids = [_xdata_mapping(entity).get("section_id") for entity in grounds]
    section_entities = [entity for entity in entities if
                        {"SECTION_SLAB", "SECTION_SLAB_GAP"} & _xdata_markers(entity)]
    _record_check(checks, errors, name=f"{file_name}:section_cut_inventory",
        passed=(len(set(source_ids)) == len(source_ids)
                and all(isinstance(value, str) for value in actual_ids)
                and sorted(value for value in actual_ids if isinstance(value, str)) == sorted(source_ids)
                and all(_xdata_mapping(entity).get("section_id") in source_ids for entity in section_entities)),
        error=f"{file_name} section datum/slab inventory differs from source",
        evidence={"source_ids": source_ids, "actual_ids": actual_ids})
    for section in sections:
        identity = str(section["section_id"])
        ground = next((entity for entity in grounds if _xdata_mapping(entity).get("section_id") == identity), None)
        start = (float(section["start_x_mm"]), float(section["start_y_mm"]))
        end = (float(section["end_x_mm"]), float(section["end_y_mm"]))
        length = math.dist(start, end)
        if not all(math.isfinite(v) for p in (start, end) for v in p) or length <= .01:
            raise ValueError("Invalid frozen section cut")
        unit = ((end[0]-start[0])/length, (end[1]-start[1])/length)
        expected = {}
        gaps = {}
        for floor in floors:
            floor_id = str(floor["floor_id"])
            thickness = floor.get("slab_thickness_mm")
            if thickness is None or (not isinstance(thickness, bool) and thickness == 0):
                gaps[floor_id] = f"FLOOR_SLAB_SOURCE_MISSING:L{floor['floor_number']}"
                continue
            if isinstance(thickness, bool) or not math.isfinite(float(thickness)) or float(thickness) < 0:
                raise ValueError("Invalid frozen section slab thickness")
            profile = floor.get("floor_plate_source")
            if profile is not None:
                if not isinstance(profile, dict):
                    raise ValueError("FLOOR_PLATE_SOURCE: frozen section profile must be a mapping")
                region = read_floor_plate_region_mm(profile, floor_id=floor_id, floor_number=int(floor["floor_number"]))
                parts = [region] if isinstance(region, ShapePolygon) else list(region.geoms)
                domains = [(list(part.exterior.coords)[:-1], [list(ring.coords)[:-1] for ring in part.interiors])
                           for part in parts]
            else:
                footprint = _point_rows(floor.get("footprint"))
                area = sum(a[0]*b[1]-a[1]*b[0] for a, b in zip(footprint, footprint[1:]+footprint[:1]))
                if (len(footprint) < 3 or abs(area) <= 1e-6
                        or not all(math.isfinite(v) for p in footprint for v in p)):
                    gaps[floor_id] = f"FLOOR_SLAB_OUTLINE_MISSING:L{floor['floor_number']}"
                    continue
                domains = [(footprint, [])]
            stations = {0.0, length}
            voids = voids_by_floor.get(floor_id, [])
            if profile is not None and any(region.intersection(ShapePolygon(void)).area > 1e-6 for void in voids):
                raise ValueError("FLOOR_PLATE_SOURCE: frozen stair void differs from section profile")
            rings = [ring for exterior, holes in domains for ring in [exterior, *holes]]
            for a, b in [edge for polygon in [*rings, *voids]
                         for edge in zip(polygon, polygon[1:]+polygon[:1])]:
                edge = (b[0]-a[0], b[1]-a[1])
                delta = (a[0]-start[0], a[1]-start[1])
                cross = unit[0]*edge[1]-unit[1]*edge[0]
                if abs(cross) > 1e-9:
                    distance = (delta[0]*edge[1]-delta[1]*edge[0])/cross
                    ratio = (delta[0]*unit[1]-delta[1]*unit[0])/cross
                    if -1e-9 <= distance <= length+1e-9 and -1e-9 <= ratio <= 1+1e-9:
                        stations.add(max(0., min(length, distance)))
                elif abs(delta[0]*unit[1]-delta[1]*unit[0]) <= 1e-6:
                    for point in (a, b):
                        distance = (point[0]-start[0])*unit[0]+(point[1]-start[1])*unit[1]
                        if 0 <= distance <= length:
                            stations.add(distance)
            sorted_stations = sorted(stations)
            spans: list[tuple[float, float]] = []
            for left, right in pairwise(sorted_stations):
                midpoint = Vec2(start[0]+(left+right)/2*unit[0], start[1]+(left+right)/2*unit[1])
                if (right-left > .01 and any(is_point_in_polygon_2d(midpoint, Vec2.list(exterior)) >= 0
                        and not any(is_point_in_polygon_2d(midpoint, Vec2.list(hole)) >= 0 for hole in holes)
                        for exterior, holes in domains)
                        and not any(is_point_in_polygon_2d(midpoint, Vec2.list(polygon)) >= 0 for polygon in voids)):
                    if spans and abs(spans[-1][1]-left) < 1e-6:
                        spans[-1] = (spans[-1][0], right)
                    else:
                        spans.append((left, right))
            level = float(floor["level_z_mm"])
            if not math.isfinite(level):
                raise ValueError("Invalid frozen section level")
            expected.update({(floor_id, str(index)): [(left, level-float(thickness)),
                (right, level-float(thickness)), (right, level), (left, level)]
                for index, (left, right) in enumerate(spans)})
        actual = [entity for entity in section_entities if "SECTION_SLAB" in _xdata_markers(entity)
                  and _xdata_mapping(entity).get("section_id") == identity]
        keys = [(_xdata_mapping(entity).get("floor_id"), _xdata_mapping(entity).get("span_index")) for entity in actual]
        issues = []
        if ground is None or not plotted(ground):
            issues.append("section datum is not visible on its plotted sheet")
        if len(keys) != len(expected) or set(keys) != set(expected):
            issues.append("cut slab inventory differs from source footprint intervals")
        for entity, key in zip(actual, keys):
            if not plotted(entity):
                issues.append("slab is hidden, nonplot or outside its viewport")
            if key not in expected or ground is None or ground.dxftype() != "LINE":
                issues.append("slab has no source cut/floor/span datum")
                continue
            if (entity.dxftype() != "LWPOLYLINE" or not entity.closed
                    or tuple(entity.dxf.extrusion) != (0, 0, 1) or abs(entity.dxf.elevation) > tolerance_mm):
                issues.append("slab is not a closed editable planar contour")
                continue
            vertices = list(entity.get_points("xyb"))
            if len(vertices) != 4 or any(abs(p[2]) > 1e-9 for p in vertices):
                issues.append("curved or incomplete slab edges")
                continue
            corners = expected[key]
            local = [(x-ground.dxf.start.x, y-ground.dxf.start.y) for x, y, _ in vertices]
            if not any(all(math.dist(a, b) <= tolerance_mm for a, b in zip(local, corners[i:]+corners[:i]))
                       for i in range(4)):
                issues.append("slab cut span/FFL/thickness differs")
            if _xdata_mapping(entity).get("sheet_layout") != f"SECTION-{identity}":
                issues.append("slab has wrong source sheet")
        notes = [entity for entity in section_entities if "SECTION_SLAB_GAP" in _xdata_markers(entity)
                 and _xdata_mapping(entity).get("section_id") == identity]
        declared = {(_xdata_mapping(note).get("floor_id"), str(tag.value).split("=", 1)[1])
                    for note in notes for tag in note.get_xdata(APPID_SCAFFOLD)
                    if tag.code == 1000 and str(tag.value).startswith("gap_code=")}
        if (declared != set(gaps.items()) or len(notes) != len(gaps)
                or any(note.dxftype() != "TEXT" or "source incomplete" not in note.dxf.text
                       or not plotted(note) for note in notes)):
            issues.append("source slab gaps are omitted, invented or unreadable")
        _record_check(checks, errors, name=f"{file_name}:section_slab_projection:{identity}",
            passed=not issues, error=f"{file_name} {identity} section slabs: {'; '.join(issues)}",
            evidence={"policy": "scaffold.section_slab_truth/1", "expected_slabs": len(expected),
                      "actual_slabs": len(actual), "source_gaps": gaps, "issues": issues,
                      "tolerance_mm": tolerance_mm})


def _verify_section_foundations(
    *, document: Any, file_name: str, composition: Mapping[str, Any],
    tolerance_mm: float, checks: list[dict[str, Any]], errors: list[str],
) -> None:
    """Compare section footings with the Civil V2 rows used by the plan and schedule.

    The crossing is solved here by clipping the cut against each rectangle, so
    this does not reuse the drawing helper's selection. A cut that misses every
    footing must show the whole nearest row on the viewed side, and nothing behind it.
    """
    civil_v2 = composition.get("structural_v2")
    sources = _rows(civil_v2.get("footings")) if isinstance(civil_v2, Mapping) else []
    if not sources:
        return  # Earlier runs have no Civil V2 foundation to compare with.
    rows = {str(row["id"]): row for row in sources}
    if len(rows) != len(sources):
        raise ValueError("duplicate Civil V2 footing codes")
    ground_floor = min(_rows(composition.get("floors")), key=lambda floor: int(floor["floor_number"]))
    default_top = (float(ground_floor["level_z_mm"]) - float(ground_floor.get("slab_thickness_mm") or 150.0)
                   - FOOTING_TOP_BELOW_SLAB_M * 1000.0)
    entities = list(document.modelspace())
    for section in _rows(composition.get("section_lines")):
        identity = str(section["section_id"])
        sx, sy, ex, ey = (float(section[key]) for key in ("start_x_mm", "start_y_mm", "end_x_mm", "end_y_mm"))
        length = math.hypot(ex - sx, ey - sy)
        if length <= .01 or not math.isfinite(length):
            raise ValueError("invalid section cut")
        ux, uy = (ex - sx) / length, (ey - sy) / length

        def crossing(row: Mapping[str, Any]) -> tuple[float, float] | None:
            low, high = -math.inf, math.inf
            for origin, step, near, size in (
                (sx, ux, float(row["x_mm"]), float(row["width_mm"])),
                (sy, uy, float(row["y_mm"]), float(row["length_mm"])),
            ):
                if abs(step) <= 1e-9:
                    if not near < origin < near + size:
                        return None
                    continue
                first, second = sorted(((near - origin) / step, (near + size - origin) / step))
                low, high = max(low, first), min(high, second)
            return (low, high) if min(high, length) - max(low, 0.0) > 1e-6 else None

        cuts = {code: span for code, row in rows.items() if (span := crossing(row)) is not None}
        # Rotate to (station along the cut, distance ahead of the viewer).
        facing = {"north": (0.0, 1.0), "south": (0.0, -1.0), "east": (1.0, 0.0), "west": (-1.0, 0.0)}.get(
            re.split(r"[_\s]+", str(section.get("view_direction") or "").strip().casefold())[-1], (-uy, ux))
        ahead: dict[str, tuple[float, float, str, float]] = {}
        for code, row in rows.items():
            x0, y0 = float(row["x_mm"]) - sx, float(row["y_mm"]) - sy
            corners = [(px, py) for px in (x0, x0 + float(row["width_mm"])) for py in (y0, y0 + float(row["length_mm"]))]
            along = [px * ux + py * uy for px, py in corners]
            away = [px * facing[0] + py * facing[1] for px, py in corners]
            if sum(away) > 0 and max(along) > 0 and min(along) < length:
                ahead[code] = (round(min(away), 3), round(min(along), 3), code, sum(away) / 4)
        front = min(ahead.values(), default=None)
        visible: set[str] = set() if cuts or front is None else {
            code for code, row_ahead in ahead.items() if abs(row_ahead[3] - front[3]) <= 50.0}
        owned = [entity for entity in entities
                 if _xdata_mapping(entity).get("sheet_layout") == f"SECTION-{identity}"]
        grounds = [entity for entity in owned if "SECTION_GROUND" in _xdata_markers(entity)]
        actual = [entity for entity in owned if "SECTION_FOOTING" in _xdata_markers(entity)]
        labels = [entity for entity in owned if "SECTION_FOOTING_LABEL" in _xdata_markers(entity)]
        codes = [_xdata_mapping(entity).get("footing_id", "") for entity in actual]
        issues = []
        if len(grounds) != 1 or grounds[0].dxftype() != "LINE":
            issues.append("section has no single ground datum")
        if len(set(codes)) != len(codes):
            issues.append("footing is drawn more than once")
        if set(codes) - set(rows):
            issues.append(f"footings are not in the structural plan: {sorted(set(codes) - set(rows))}")
        if cuts and set(codes) != set(cuts):
            issues.append(f"cut footings differ: expected {sorted(cuts)}, drawn {sorted(set(codes))}")
        if not cuts and set(codes) != visible:
            issues.append(f"projected footings differ: expected {sorted(visible)}, drawn {sorted(set(codes))}")
        notes = [entity.dxf.text for entity in owned
                 if "SECTION_NOTE" in _xdata_markers(entity) and entity.dxftype() == "TEXT"
                 and _section_entity_is_plotted(document, entity)]
        for text, needed in (("FOUNDATION IN PROJECTION", bool(visible)),
                             ("No foundation cut or ahead of this view / see foundation plan", not cuts and not visible)):
            if notes.count(text) != int(needed):
                issues.append(f"note {text!r} is {'missing or repeated' if needed else 'not true for this section'}")
        wanted_status = "cut" if cuts else "projected"
        for entity, code in zip(actual, codes, strict=True):
            if code not in rows or len(grounds) != 1 or grounds[0].dxftype() != "LINE":
                continue
            row = rows[code]
            tags = _xdata_mapping(entity)
            if tags.get("projection_status") != wanted_status:
                issues.append(f"{code}: wrong cut or projected status")
            if entity.dxftype() != "LWPOLYLINE" or not entity.closed or entity.has_arc:
                issues.append(f"{code}: outline is not a closed straight contour")
                continue
            if not _section_entity_is_plotted(document, entity):
                issues.append(f"{code}: outline is hidden or outside its sheet")
            origin = grounds[0].dxf.start
            local = [(x - origin.x, y - origin.y) for x, y in entity.get_points("xy")]
            if code in cuts:
                left, right = cuts[code]
            else:
                x, y = float(row["x_mm"]), float(row["y_mm"])
                stations = [(px - sx) * ux + (py - sy) * uy
                            for px in (x, x + float(row["width_mm"])) for py in (y, y + float(row["length_mm"]))]
                left, right = min(stations), max(stations)
            top = float(row["top_z_mm"]) if row.get("top_z_mm") is not None else default_top
            expected = (left, top - float(row["depth_mm"]), right, top)
            measured = (min(p[0] for p in local), min(p[1] for p in local),
                        max(p[0] for p in local), max(p[1] for p in local))
            if len(local) != 4 or any(abs(a - b) > tolerance_mm for a, b in zip(measured, expected, strict=True)):
                issues.append(f"{code}: size, position or level differs: {measured} != {expected}")
            named = [label for label in labels if _xdata_mapping(label).get("footing_id") == code]
            if (len(named) != 1 or named[0].dxftype() != "TEXT" or named[0].dxf.text != code
                    or not _section_entity_is_plotted(document, named[0])):
                issues.append(f"{code}: footing label is missing, duplicated or wrong")
        if len(labels) != len(actual):
            issues.append("footing labels and outlines differ in number")
        _record_check(checks, errors, name=f"{file_name}:section_foundations:{identity}",
            passed=not issues, error=f"{file_name} {identity} section foundations: {'; '.join(issues)}",
            evidence={"policy": "scaffold.section_foundation_truth/1", "expected_cut": sorted(cuts),
                      "expected_projected": sorted(visible), "drawn": sorted(codes), "issues": issues, "tolerance_mm": tolerance_mm})


def _expected_vehicle_clearances(
    section: Mapping[str, Any], floors: Sequence[Mapping[str, Any]], civil_v2: Mapping[str, Any],
    owned: Sequence[tuple[Any, set[str], Mapping[str, str]]], origin: Any,
) -> tuple[list[tuple[str, float, float]], list[str]]:
    """Solve the free height over each cut parking floor from the model beams and the cut ink."""
    start = (float(section["start_x_mm"]), float(section["start_y_mm"]))
    end = (float(section["end_x_mm"]), float(section["end_y_mm"]))
    cut = ShapeLine((start, end))

    def along(shape: Any) -> list[tuple[float, float]]:
        parts = [part for part in getattr(shape, "geoms", [shape])
                 if part.geom_type == "LineString" and part.length > 1e-6]
        return [(min(values), max(values)) for part in parts
                for values in [[cut.project(ShapePoint(point)) for point in part.coords]]]

    members: list[tuple[float, str, tuple[float, float]]] = []
    for beam in _rows(civil_v2.get("beams")):
        if beam.get("depth_mm") is None or beam.get("top_z_mm") is None:
            continue
        axis = ShapeLine(((float(beam["start_x_mm"]), float(beam["start_y_mm"])),
                          (float(beam["end_x_mm"]), float(beam["end_y_mm"]))))
        solid = axis.buffer(float(beam["width_mm"]) / 2, cap_style="flat")
        underside = float(beam["top_z_mm"]) - float(beam["depth_mm"])
        members.extend((underside, str(beam["code"]), span) for span in along(cut.intersection(solid)))
    ink: dict[str, list[tuple[float, float, float, float, str]]] = {"SECTION_WALL": [], "SECTION_SLAB": []}
    for entity, markers, data in owned:
        for marker, rows in ink.items():
            if marker in markers and entity.dxftype() == "LWPOLYLINE":
                points = [(x - origin.x, y - origin.y) for x, y in entity.get_points("xy")]
                rows.append((min(p[0] for p in points), min(p[1] for p in points),
                             max(p[0] for p in points), max(p[1] for p in points), data.get("floor_id", "")))
    wanted: list[tuple[str, float, float]] = []
    notes: list[str] = []
    for floor in floors:
        level = float(floor["level_z_mm"])
        walls = [row for row in ink["SECTION_WALL"] if row[4] == str(floor["floor_id"])]
        closed = unary_union([shape_box(row[0], 0, row[2], 1) for row in walls if row[1] < level + 2000 < row[3]])
        overhead = [*members, *((row[1], "OPENING HEAD", (row[0], row[2])) for row in walls if row[1] >= level + 2000),
                    *((row[1], "SLAB", (row[0], row[2])) for row in ink["SECTION_SLAB"])]
        for room in _rows(floor.get("rooms")):
            if str(room.get("room_type") or "").casefold() != "parking" or room.get("ceiling_finish"):
                continue
            vertices = [(float(point["x_mm"]), float(point["y_mm"])) if isinstance(point, Mapping)
                        else (float(point[0]), float(point[1])) for point in room.get("boundary_vertices") or []]
            spans = [span for span in along(cut.intersection(ShapePolygon(vertices)))
                     if span[1] - span[0] >= 1400] if len(vertices) >= 3 else []
            if not spans:
                continue
            low, high = max(spans, key=lambda span: span[1] - span[0])
            limits = []
            for underside, name, (first, last) in overhead:
                first, last = max(first, low), min(last, high)
                if underside <= level + 1 or last <= first:
                    continue
                free = shape_box(first, 0, last, 1).difference(closed)
                if max((part.area for part in getattr(free, "geoms", [free])), default=0) >= 49:
                    limits.append((round(underside, 3), name == "SLAB", name))
            if limits:
                underside, _, name = min(limits)
                wanted.append(("vehicle_clear", level, underside))
                notes.append(f"CLEAR UNDER {name}")
    return wanted, notes


def _verify_section_dimensions(
    *, document: Any, file_name: str, composition: Mapping[str, Any],
    tolerance_mm: float, checks: list[dict[str, Any]], errors: list[str],
) -> None:
    """Measure section dimensions against the frozen grid, floor levels and the drawn cut.

    Grid crossings are solved here from the drawing-set model. Wall head and roof
    levels are read from the cut ink, which has its own source checks.
    """
    civil_v2 = composition.get("structural_v2")
    grids = _rows(civil_v2.get("grids")) if isinstance(civil_v2, Mapping) else []
    if not isinstance(civil_v2, Mapping) or not grids:
        return  # Earlier runs have no Civil V2 grid and keep their undimensioned sections.
    floors = _rows(composition.get("floors"))
    top_floor = max(floors, key=lambda floor: int(floor["floor_number"]))
    ceilings = {str(room.get("id")): float(room["ceiling_finish"]["height_above_floor_mm"])
                for floor in floors for room in _rows(floor.get("rooms")) if room.get("ceiling_finish")}
    entities = list(document.modelspace())
    for section in _rows(composition.get("section_lines")):
        identity = str(section["section_id"])
        sx, sy, ex, ey = (float(section[key]) for key in ("start_x_mm", "start_y_mm", "end_x_mm", "end_y_mm"))
        length = math.hypot(ex - sx, ey - sy)
        if length <= .01 or not math.isfinite(length):
            raise ValueError("invalid section cut")
        stations = set()
        for grid in grids:
            low, high = (sx, ex) if grid["axis"] == "X" else (sy, ey)
            position = float(grid["position_mm"])
            if abs(high - low) > 1e-6 and min(low, high) - 1e-3 <= position <= max(low, high) + 1e-3:
                stations.add(round((position - low) / (high - low) * length, 3))
        marks = sorted(stations)
        wanted = [("grid_bay", low, high) for low, high in zip(marks, marks[1:], strict=False)]
        if len(marks) > 2:
            wanted.append(("grid_total", marks[0], marks[-1]))

        owned = [(entity, _xdata_markers(entity), _xdata_mapping(entity)) for entity in entities
                 if _xdata_mapping(entity).get("sheet_layout") == f"SECTION-{identity}"]
        grounds = [entity for entity, markers, _ in owned if "SECTION_GROUND" in markers]
        issues: list[str] = []
        drawn: list[dict[str, Any]] = []
        if len(grounds) != 1 or grounds[0].dxftype() != "LINE":
            issues.append("section has no single ground datum")
        else:
            origin = grounds[0].dxf.start

            def highest(marker: str, floor_id: str | None = None) -> float | None:
                return max((point[1] - origin.y for entity, markers, data in owned
                            if marker in markers and entity.dxftype() == "LWPOLYLINE"
                            and (floor_id is None or data.get("floor_id") == floor_id)
                            for point in entity.get_points("xy")), default=None)

            levels = {0.0, *(float(floor["level_z_mm"]) for floor in floors)}
            roof_cut = highest("SECTION_ROOF_PROFILE")
            if roof_cut is not None and all(abs(roof_cut - level) > 1.0 for level in levels):
                levels.add(roof_cut)
            wall_head = highest("SECTION_WALL", str(top_floor["floor_id"]))
            if wall_head is not None and all(abs(wall_head - level) >= 500.0 for level in levels):
                levels.add(wall_head)
            steps = sorted(levels)
            wanted.extend(("level_step", low, high) for low, high in zip(steps, steps[1:], strict=False))
            clear, notes = _expected_vehicle_clearances(section, floors, civil_v2, owned, origin)
            wanted.extend(clear)
            shown = sorted(str(entity.dxf.text) for entity, markers, _ in owned
                           if "SECTION_VEHICLE_CLEARANCE" in markers and _section_entity_is_plotted(document, entity))
            if shown != sorted(notes):
                issues.append(f"vehicle clearance notes {shown} differ from the cut members {sorted(notes)}")

            values: dict[str, list[float]] = {}
            for entity, markers, data in owned:
                if "SECTION_DIMENSION" not in markers:
                    continue
                kind, index = data.get("dimension_kind", ""), data.get("dimension_index")
                if entity.dxftype() != "LINE" or not _section_entity_is_plotted(document, entity):
                    issues.append(f"{kind} {index}: dimension line is hidden or not editable")
                    continue
                first, second = entity.dxf.start, entity.dxf.end
                upright = kind in {"level_step", "vehicle_clear"}
                low, high = sorted((first.y - origin.y, second.y - origin.y) if upright
                                   else (first.x - origin.x, second.x - origin.x))
                if abs((first.x - second.x) if upright else (first.y - second.y)) > tolerance_mm:
                    issues.append(f"{kind} {index}: dimension line is not straight along its chain")
                match = next((row for row in wanted if row[0] == kind and abs(row[1] - low) <= tolerance_mm
                              and abs(row[2] - high) <= tolerance_mm), None)
                if match is None:
                    issues.append(f"{kind} {index}: span {low:g} to {high:g} has no source")
                    continue
                wanted.remove(match)
                labels = [label for label, tags, other in owned if "SECTION_DIMENSION_LABEL" in tags
                          and other.get("dimension_kind") == kind and other.get("dimension_index") == index]
                text = str(labels[0].dxf.text) if len(labels) == 1 and labels[0].dxftype() == "TEXT" else ""
                # A printed value may only differ by its own rounding.
                rounding = {2: 0.5, 3: 0.51}.get(len(text.partition(".")[2]))
                if (rounding is None or not re.fullmatch(r"\d+\.\d+", text)
                        or abs(float(text) * 1000 - (high - low)) > rounding + tolerance_mm
                        or not _section_entity_is_plotted(document, labels[0])):
                    issues.append(f"{kind} {index}: value {text!r} does not match {high - low:g} mm")
                    continue
                values.setdefault(kind, []).append(float(text))
                drawn.append({"kind": kind, "from_mm": low, "to_mm": high, "text": text})
            if wanted:
                issues.append(f"missing dimensions: {wanted}")
            label_count = sum("SECTION_DIMENSION_LABEL" in markers for _, markers, _ in owned)
            line_count = sum("SECTION_DIMENSION" in markers for _, markers, _ in owned)
            if label_count != line_count:
                issues.append("dimension lines and values differ in number")
            total = values.get("grid_total")
            if total and abs(sum(values.get("grid_bay", [])) - total[0]) > 1e-3 * len(marks):
                issues.append("grid bays do not add up to the printed total")
            for entity, markers, data in owned:
                if "SECTION_CEILING_HEIGHT" in markers:
                    height = ceilings.get(data.get("room_id", ""))
                    if height is None or str(entity.dxf.text) != f"CH {height / 1000:.2f}":
                        issues.append(f"ceiling height {entity.dxf.text!r} differs from room {data.get('room_id')}")
        _record_check(checks, errors, name=f"{file_name}:section_dimensions:{identity}",
            passed=not issues, error=f"{file_name} {identity} section dimensions: {'; '.join(issues)}",
            evidence={"policy": "scaffold.section_dimension_truth/1", "drawn": drawn,
                      "issues": issues, "tolerance_mm": tolerance_mm})


def _expected_gable_cuts(
    plane: Mapping[str, Any], start: tuple[float, float], end: tuple[float, float],
) -> list[tuple[float, float, float, float]]:
    """Solve the cut closure walls of one roof from its footprint edges and face planes."""
    properties = plane.get("properties") or {}
    solved = properties.get("solved_geometry") or {}
    inputs = solved.get("inputs") or {}
    family = str(solved.get("roof_family") or "").casefold()
    overhang = float(inputs.get("overhang_mm") or 0.0)
    if (family not in {"gable", "mono_pitch"} or properties.get("open_sided_canopy") is True
            or properties.get("parapet") is True
            or str(properties.get("roof_style") or "").casefold() in {"modern_parapet", "parapet", "hidden_roof"}
            or (family == "mono_pitch" and overhang <= 50.0
                and str(plane.get("label") or "").upper() != "R2-CARPORT")):
        return []
    faces = [(ShapePolygon([point[:2] for point in face["vertices_mm"]]), face["vertices_mm"][0], face["normal"])
             for face in solved["faces"]]

    def underside(x: float, y: float) -> float | None:
        return min((float(z0) - (nx * (x - x0) + ny * (y - y0)) / nz
                    for region, (x0, y0, z0), (nx, ny, nz) in faces
                    if region.distance(ShapePoint(x, y)) <= 60.0), default=None)

    provenance = (properties.get("input_provenance") or {}).get("eave_elevation_mm") or {}
    base = float(solved["eave_elevation_mm"] if provenance.get("wall_top_mm") is None else provenance["wall_top_mm"])
    length = math.dist(start, end)
    ux, uy = (end[0] - start[0]) / length, (end[1] - start[1]) / length
    footprint = [(float(point[0]), float(point[1])) for point in inputs.get("footprint_mm") or []]
    cuts = []
    for (ax, ay), (bx, by) in zip(footprint, footprint[1:] + footprint[:1], strict=True):
        edge = math.hypot(bx - ax, by - ay)
        if edge <= 100.0:
            continue
        ex, ey = (bx - ax) / edge, (by - ay) / edge
        crossing = ux * ey - uy * ex
        if abs(crossing) <= 1e-6:
            continue
        station = ((ax - start[0]) * ey - (ay - start[1]) * ex) / crossing
        along = ((ax - start[0]) * uy - (ay - start[1]) * ux) / crossing
        if not (0.0 <= station <= length and 0.0 <= along <= edge):
            continue
        ridge_marks = [(float(x) - ax) * ex + (float(y) - ay) * ey
                       for ridge in solved.get("ridges") or [] for x, y, *_ in ridge]
        heights = [underside(ax + ex * mark, ay + ey * mark)
                   for mark in (0.0, edge / 2, edge, *(mark for mark in ridge_marks if 0 < mark < edge))]
        top = underside(ax + ex * along, ay + ey * along)
        if top is None or max((z for z in heights if z is not None), default=base) - base <= 150.0 or top - base <= 10.0:
            continue
        half = 75.0 / abs(crossing)
        cuts.append((max(0.0, station - half), base, min(length, station + half), top))
    return cuts


def _verify_section_closure_marks(
    *, document: Any, file_name: str, composition: Mapping[str, Any],
    tolerance_mm: float, checks: list[dict[str, Any]], errors: list[str],
) -> None:
    """Measure gable closure walls, roof slope values and landing levels against the model source."""
    from app.services.generators.stair_section_proof import expected_surface_cuts

    civil_v2 = composition.get("structural_v2")
    if not (_rows(civil_v2.get("grids")) if isinstance(civil_v2, Mapping) else []):
        return  # Earlier runs keep their sections without these marks.
    planes = [plane for plane in _rows((composition.get("roof") or {}).get("planes"))
              if (plane.get("properties") or {}).get("solved_geometry")]
    shafts = composition.get("stair_shafts") or ([composition["stair_shaft"]] if composition.get("stair_shaft") else [])
    stairs = [source for shaft in shafts if (source := (shaft.get("properties") or {}).get("stair_geometry"))]
    slopes = {str(plane.get("id", plane.get("label", "roof"))):
              float(plane["properties"]["solved_geometry"]["inputs"]["slope_deg"]) for plane in planes}
    allowance = max(tolerance_mm, 0.5)
    entities = list(document.modelspace())
    for section in _rows(composition.get("section_lines")):
        identity = str(section["section_id"])
        start = (float(section["start_x_mm"]), float(section["start_y_mm"]))
        end = (float(section["end_x_mm"]), float(section["end_y_mm"]))
        owned = [(entity, _xdata_markers(entity), _xdata_mapping(entity)) for entity in entities
                 if _xdata_mapping(entity).get("sheet_layout") == f"SECTION-{identity}"]
        grounds = [entity for entity, markers, _ in owned if "SECTION_GROUND" in markers]
        if len(grounds) != 1 or grounds[0].dxftype() != "LINE":
            raise ValueError(f"section {identity} has no single ground datum")
        origin = grounds[0].dxf.start
        issues = []

        walls = sorted(cut for plane in planes for cut in _expected_gable_cuts(plane, start, end))
        for marker, kind in (("SECTION_GABLE_WALL", "LWPOLYLINE"), ("SECTION_GABLE_WALL_POCHE", "HATCH")):
            drawn = []
            for entity, markers, _ in owned:
                if marker not in markers:
                    continue
                if entity.dxftype() != kind or not _section_entity_is_plotted(document, entity):
                    issues.append(f"{marker} is hidden or not editable")
                    continue
                points = (list(entity.get_points("xy")) if kind == "LWPOLYLINE"
                          else [vertex[:2] for path in entity.paths for vertex in path.vertices])
                xs, ys = [x - origin.x for x, _ in points], [y - origin.y for _, y in points]
                drawn.append((min(xs), min(ys), max(xs), max(ys)))
            drawn.sort()
            if len(drawn) != len(walls) or any(
                abs(a - b) > allowance for first, second in zip(drawn, walls, strict=False)
                for a, b in zip(first, second, strict=True)
            ):
                issues.append(f"{marker} {drawn} differs from the roof source {walls}")

        wanted = []
        for entity, markers, data in owned:
            if "SECTION_ROOF_PROFILE" in markers and entity.dxftype() == "LWPOLYLINE":
                (x0, y0), (x1, y1) = list(entity.get_points("xy"))[:2]
                slope = slopes.get(data.get("roof_plane_id", ""), 0.0)
                if (abs(x1 - x0) >= 2400.0 and slope > 0
                        and abs(math.degrees(math.atan2(abs(y1 - y0), abs(x1 - x0))) - slope) <= 0.05):
                    wanted.append((f"SLOPE {slope:g}\N{DEGREE SIGN}", (x0 + x1) / 2, (y0 + y1) / 2))
        for source in stairs:
            cuts = expected_surface_cuts(source, start, end)
            for landing in source["landings"]:
                if landing.get("role") == "intermediate":
                    for first, second in cuts.get(landing["id"], []):
                        level = float(landing["level_mm"])
                        wanted.append((f"{level / 1000:+.2f}", origin.x + (first[0] + second[0]) / 2, origin.y + level))
        shown = [entity for entity, markers, _ in owned if markers & {"SECTION_ROOF_SLOPE", "SECTION_STAIR_LEVEL"}]
        for text, x, y in wanted:
            match = next((entity for entity in shown if entity.dxftype() == "TEXT" and entity.dxf.text == text
                          and _section_entity_is_plotted(document, entity)
                          and abs(entity.get_placement()[1].x - x) <= allowance
                          and 0 < entity.get_placement()[1].y - y <= 1500.0), None)
            if match is None:
                issues.append(f"value {text} is missing at its cut")
            else:
                shown.remove(match)
        if shown:
            issues.append(f"values have no cut source: {[str(entity.dxf.get('text', '')) for entity in shown]}")
        _record_check(checks, errors, name=f"{file_name}:section_closure_marks:{identity}",
            passed=not issues, error=f"{file_name} {identity} roof closure and level marks: {'; '.join(issues)}",
            evidence={"policy": "scaffold.section_closure_truth/1", "gable_walls": walls,
                      "values": [row[0] for row in wanted], "issues": issues, "tolerance_mm": allowance})


def _verify_section_host_projection(
    *, document: Any, file_name: str, composition: Mapping[str, Any],
    tolerance_mm: float, checks: list[dict[str, Any]], errors: list[str],
) -> None:
    """Measure source-prism cuts using analytic host-axis intervals, not CAD clipping."""
    entities = list(document.modelspace())
    markers = {"SECTION_WALL", "SECTION_OPENING", "SECTION_WALL_HEAD"}
    sections = _rows(composition.get("section_lines"))
    floors = _rows(composition.get("floors"))
    floors_by_id = {str(floor["floor_id"]): floor for floor in floors}
    identities = {str(section["section_id"]) for section in sections}
    actual = [entity for entity in entities if markers & _xdata_markers(entity)]
    _record_check(checks, errors, name=f"{file_name}:section_host_inventory",
        passed=all(_xdata_mapping(row).get("section_id") in identities for row in actual),
        error=f"{file_name} section host entity has an unknown or missing source cut")

    def finite(values: Sequence[Any]) -> tuple[float, ...]:
        if any(isinstance(v, bool) for v in values):
            raise ValueError("boolean section host dimensions")
        numbers = tuple(map(float, values))
        if not all(math.isfinite(v) for v in numbers):
            raise ValueError("nonfinite section host dimensions")
        return numbers

    for section in sections:
        identity = str(section["section_id"])
        sx, sy, ex, ey = finite([section[key] for key in
            ("start_x_mm", "start_y_mm", "end_x_mm", "end_y_mm")])
        length = math.hypot(ex-sx, ey-sy)
        if length <= .01:
            raise ValueError("zero section host cut")
        dx, dy = (ex-sx)/length, (ey-sy)/length
        expected_walls, expected_openings, candidates = {}, {}, []
        expected_heads = {}
        voids: dict[tuple[str, str], list[tuple[float, float, float, float]]] = {}
        for floor in floors:
            floor_id, level = str(floor["floor_id"]), finite([floor["level_z_mm"]])[0]
            for wall in _rows(floor.get("wall_segments")):
                wall_id = str(wall["id"])
                ax, ay, bx, by, thickness, height = finite([wall.get(key) for key in
                    ("start_x_mm", "start_y_mm", "end_x_mm", "end_y_mm", "thickness_mm", "height_mm")])
                host_length = math.hypot(bx-ax, by-ay)
                if host_length <= .01 or thickness <= 0 or height <= 0:
                    raise ValueError("invalid section wall prism")
                ux, uy = (bx-ax)/host_length, (by-ay)/host_length
                along0, normal0 = (sx-ax)*ux+(sy-ay)*uy, -(sx-ax)*uy+(sy-ay)*ux
                along_rate, normal_rate = dx*ux+dy*uy, -dx*uy+dy*ux

                def interval(left: float, right: float, limit: float = length,
                             projection: tuple[float, float, float, float] =
                             (along0, along_rate, normal0, normal_rate),
                             host_thickness: float = thickness) -> tuple[float, float] | None:
                    lo, hi = 0.0, limit
                    for value, rate, lower, upper in ((projection[0], projection[1], left, right),
                            (projection[2], projection[3], -host_thickness/2, host_thickness/2)):
                        if abs(rate) < 1e-9:
                            if value < lower-1e-7 or value > upper+1e-7:
                                return None
                        else:
                            a, b = sorted(((lower-value)/rate, (upper-value)/rate))
                            lo, hi = max(lo, a), min(hi, b)
                    return (lo, hi) if hi-lo > .01 else None

                key = (floor_id, wall_id)
                span = interval(0, host_length)
                if span:
                    expected_walls[key] = (span[0], level, span[1], level+height)
                    voids[key] = []
                head = wall.get("wall_head_assembly")
                if head is not None:
                    assembly = _read_wall_head_source(floor, wall, floors_by_id, tolerance_mm)
                    cut = ShapeLine([(sx, sy), (ex, ey)])
                    sliced = cut.intersection(assembly.footprint)
                    intervals = []
                    for part in getattr(sliced, "geoms", (sliced,)):
                        if part.geom_type == "LineString" and part.length > .01:
                            ends = sorted([cut.project(ShapePoint(point)) for point in part.coords])
                            intervals.append((ends[0], ends[-1]))
                    for index, (left, right) in enumerate(sorted(intervals)):
                        expected_heads[(floor_id, wall_id, str(index))] = (assembly.upper_floor_id,
                            assembly.slab_hash, (left, assembly.bottom, right, assembly.top))
                for opening in _rows(floor.get("openings")):
                    if str(opening.get("host_wall_segment_id")) != wall_id:
                        continue
                    offset, width, sill, aperture_height = finite([opening.get(field) for field in
                        ("position_along_wall_mm", "width_mm", "sill_height_mm", "height_mm")])
                    if offset < 0 or width <= 0 or offset+width > host_length+1e-6 or sill < 0 or aperture_height <= 0 or sill+aperture_height > height+1e-6:
                        raise ValueError("invalid section opening prism")
                    opening_id = str(opening["id"])
                    z0, z1 = level+sill, level+sill+aperture_height
                    aperture = interval(offset, offset+width)
                    if aperture:
                        bounds = (aperture[0], z0, aperture[1], z1)
                        expected_openings[opening_id] = (floor_id, wall_id, "cut", bounds)
                        voids[key].append(bounds)
                    else:
                        first = (ax+ux*offset, ay+uy*offset)
                        second = (ax+ux*(offset+width), ay+uy*(offset+width))
                        a, b = sorted(((first[0]-sx)*dx+(first[1]-sy)*dy,
                                       (second[0]-sx)*dx+(second[1]-sy)*dy))
                        a, b = max(a, 0), min(b, length)
                        if b-a > .01:
                            mx, my = (first[0]+second[0])/2, (first[1]+second[1])/2
                            candidates.append((abs((mx-sx)*dy-(my-sy)*dx), opening_id,
                                               (floor_id, wall_id, "projected", (a, z0, b, z1))))
        if not expected_openings and candidates:
            _distance, opening_id, profile = min(candidates, key=lambda row: (row[0], row[1]))
            expected_openings[opening_id] = profile
        issues = []
        actual_walls: dict[tuple[str | None, str | None], list[tuple[float, float, float, float]]] = {}
        actual_heads: dict[tuple[str | None, str | None, str | None],
                           list[tuple[dict[str, str], tuple[float, float, float, float]]]] = {}
        actual_openings: dict[str | None, list[tuple[dict[str, str], tuple[float, float, float, float]]]] = {}
        grounds = [row for row in entities if "SECTION_GROUND" in _xdata_markers(row)
                   and _xdata_mapping(row).get("section_id") == identity]
        if len(grounds) != 1 or grounds[0].dxftype() != "LINE":
            issues.append("missing or duplicated cut datum")
            origin_x, origin_y = 0.0, 0.0
        else:
            origin_x, origin_y = grounds[0].dxf.start.x, grounds[0].dxf.start.y
        for row in actual:
            tags = _xdata_mapping(row)
            if tags.get("section_id") != identity:
                continue
            if (row.dxftype() != "LWPOLYLINE" or not row.closed or row.dxf.elevation != 0
                    or tuple(row.dxf.extrusion) != (0, 0, 1) or not _section_entity_is_plotted(document, row)):
                issues.append("host contour is noneditable, nonplanar or not plotted")
                continue
            points = list(row.get_points("xyb"))
            if (len(points) != 4 or not all(math.isfinite(v) for p in points for v in p)
                    or any(abs(p[2]) > 1e-9 for p in points)):
                issues.append("host contour has incomplete/curved edges")
                continue
            points = [(x-origin_x, y-origin_y) for x, y, _bulge in points]
            left, right = min(p[0] for p in points), max(p[0] for p in points)
            bottom, top = min(p[1] for p in points), max(p[1] for p in points)
            corners = [(left, bottom), (right, bottom), (right, top), (left, top)]
            if not any(all(math.dist(a, b) <= tolerance_mm for a, b in zip(points, corners[i:]+corners[:i])) for i in range(4)):
                issues.append("host contour is not rectangular material")
                continue
            if tags.get("sheet_layout") != f"SECTION-{identity}":
                issues.append("host contour has wrong source sheet")
            bounds = left, bottom, right, top
            if "SECTION_WALL" in _xdata_markers(row):
                actual_walls.setdefault((tags.get("floor_id"), tags.get("wall_id")), []).append(bounds)
            elif "SECTION_WALL_HEAD" in _xdata_markers(row):
                head_key = (tags.get("floor_id"), tags.get("wall_id"), tags.get("joint_span_index"))
                actual_heads.setdefault(head_key, []).append((tags, bounds))
            else:
                actual_openings.setdefault(tags.get("opening_id"), []).append((tags, bounds))
        if set(actual_walls)-set(expected_walls):
            issues.append("wall material has no source host")
        for key, bounds in expected_walls.items():
            boxes = actual_walls.get(key, [])
            apertures = voids[key]
            xs = sorted({x for box in [bounds, *apertures, *boxes] for x in (box[0], box[2])})
            ys = sorted({y for box in [bounds, *apertures, *boxes] for y in (box[1], box[3])})
            for a, b in pairwise(xs):
                for c, d in pairwise(ys):
                    if b-a <= tolerance_mm or d-c <= tolerance_mm:
                        continue
                    x, y = (a+b)/2, (c+d)/2
                    def contains(box: tuple[float, ...],
                                 point: tuple[float, float] = (x, y)) -> bool:
                        return box[0] < point[0] < box[2] and box[1] < point[1] < box[3]
                    expected = contains(bounds) and not any(contains(box) for box in apertures)
                    if sum(contains(box) for box in boxes) != int(expected):
                        issues.append("wall thickness/cut extent/material coverage/void differs")
                        break
                if issues and issues[-1] == "wall thickness/cut extent/material coverage/void differs":
                    break
        if set(actual_openings) != set(expected_openings):
            issues.append("opening cut/projection inventory differs")
        if set(actual_heads) != set(expected_heads):
            issues.append("wall-head cut inventory differs")
        for head_key, (upper_id, slab_hash, bounds) in expected_heads.items():
            heads = actual_heads.get(head_key, [])
            if len(heads) != 1:
                issues.append("wall-head cut is missing or duplicated")
                continue
            tags, measured = heads[0]
            if (tags.get("upper_floor_id") != upper_id or tags.get("slab_profile_sha256") != slab_hash
                    or tags.get("supports_gravity") != "false"
                    or tags.get("source_status") != "derived_preliminary"
                    or any(abs(a-b) > tolerance_mm for a, b in zip(bounds, measured, strict=True))):
                issues.append("wall-head cut geometry or source metadata differs")
        for opening_id, (floor_id, wall_id, status, bounds) in expected_openings.items():
            rows = actual_openings.get(opening_id, [])
            if len(rows) != 1:
                issues.append("opening is missing or duplicated")
                continue
            tags, measured = rows[0]
            if (tags.get("floor_id") != floor_id or tags.get("wall_id") != wall_id
                    or tags.get("projection_status") != status
                    or any(abs(a-b) > tolerance_mm for a, b in zip(bounds, measured))):
                issues.append("opening START/host/cut dimensions differ")
        _record_check(checks, errors, name=f"{file_name}:section_host_projection:{identity}",
            passed=not issues, error=f"{file_name} {identity} section host: {'; '.join(issues)}",
            evidence={"policy": "scaffold.section_host_truth/1", "expected_walls": len(expected_walls),
                "expected_openings": len(expected_openings), "expected_wall_heads": len(expected_heads),
                "issues": issues, "tolerance_mm": tolerance_mm})


def _verify_section_joinery(
    *, document: Any, file_name: str, composition: Mapping[str, Any],
    tolerance_mm: float, checks: list[dict[str, Any]], errors: list[str],
) -> None:
    """Independent host-axis clipping of physical source component prisms.

    Contract validators authenticate data only; this oracle does not import
    the section renderer, its prism clipper or its joinery recipe helper.
    """
    from app.services.calculators.opening_layout import (
        validate_opening_assembly,
        validate_opening_section_assembly,
    )
    from app.services.calculators.stair_access import validate_stair_passage_drawing_sources
    from app.services.calculators.vehicle_opening_source import (
        validate_cased_opening_sources,
        validate_vehicle_opening_sources,
    )

    floors = _rows(composition.get("floors"))
    validated_unframed_ids = (
        validate_stair_passage_drawing_sources(floors, _rows(composition.get("stair_shafts")))
        | validate_vehicle_opening_sources(floors)
        | validate_cased_opening_sources(floors)
    )

    entities = list(document.modelspace())
    actual = [row for row in entities if {"SECTION_JOINERY_COMPONENT", "SECTION_OPENING_ASSEMBLY_GAP"}
              & _xdata_markers(row)]
    sections = _rows(composition.get("section_lines"))
    section_ids = {str(section["section_id"]) for section in sections}
    _record_check(checks, errors, name=f"{file_name}:section_joinery_inventory",
        passed=all(_xdata_mapping(row).get("section_id") in section_ids for row in actual),
        error=f"{file_name} section joinery has no source cut")
    for section in sections:
        identity = str(section["section_id"])
        sx, sy, ex, ey = (float(section[field]) for field in ("start_x_mm", "start_y_mm", "end_x_mm", "end_y_mm"))
        length = math.hypot(ex-sx, ey-sy)
        if not all(math.isfinite(v) for v in (sx, sy, ex, ey)) or length <= .01:
            raise ValueError("invalid joinery source cut")
        dx, dy = (ex-sx)/length, (ey-sy)/length
        expected, missing, issues = [], set(), []
        unframed = set()
        for floor in _rows(composition.get("floors")):
            walls = {str(wall["id"]): wall for wall in _rows(floor.get("wall_segments"))}
            for opening in _rows(floor.get("openings")):
                host = walls.get(str(opening.get("host_wall_segment_id")))
                if host is None:
                    continue
                raw = [host[field] for field in ("start_x_mm", "start_y_mm", "end_x_mm", "end_y_mm", "thickness_mm")]
                raw += [opening[field] for field in ("position_along_wall_mm", "width_mm", "height_mm", "sill_height_mm")]
                raw += [floor["level_z_mm"]]
                if any(isinstance(value, bool) for value in raw) or not all(math.isfinite(float(value)) for value in raw):
                    raise ValueError("nonfinite/boolean section joinery source")
                ax, ay, bx, by = map(float, raw[:4])
                host_length = math.hypot(bx-ax, by-ay)
                if host_length <= .01:
                    raise ValueError("zero section joinery host")
                ux, uy = (bx-ax)/host_length, (by-ay)/host_length
                along0, normal0 = (sx-ax)*ux+(sy-ay)*uy, -(sx-ax)*uy+(sy-ay)*ux
                along_rate, normal_rate = dx*ux+dy*uy, -dx*uy+dy*ux
                offset, width, height = (float(opening[field]) for field in
                                        ("position_along_wall_mm", "width_mm", "height_mm"))
                thickness = float(host["thickness_mm"])
                if offset < 0 or width <= 0 or height <= 0 or offset+width > host_length+1e-6 or thickness <= 0:
                    raise ValueError("section joinery outside source host")

                def interval(left: float, right: float, depth: float, center: float = 0,
                             limit: float = length,
                             projection: tuple[float, float, float, float] =
                             (along0, along_rate, normal0, normal_rate)) -> tuple[float, float] | None:
                    lo, hi = 0.0, limit
                    for value, rate, lower, upper in ((projection[0], projection[1], left, right),
                            (projection[2], projection[3], center-depth/2, center+depth/2)):
                        if abs(rate) < 1e-9:
                            if value < lower-1e-7 or value > upper+1e-7:
                                return None
                        else:
                            a, b = sorted(((lower-value)/rate, (upper-value)/rate))
                            lo, hi = max(lo, a), min(hi, b)
                    return (lo, hi) if hi-lo > .01 else None

                if not interval(offset, offset+width, thickness):
                    continue
                properties = opening.get("properties") or {}
                if not isinstance(properties, Mapping):
                    raise CadProofError("invalid section joinery properties")
                if str(opening["id"]) in validated_unframed_ids:
                    unframed.add(str(opening["id"]))
                    continue
                face, depth = properties.get("assembly_profile"), properties.get("section_assembly_profile")
                if depth is not None:
                    depth = validate_opening_section_assembly(depth, str(opening["opening_type"]))
                if face is not None:
                    face = validate_opening_assembly(face, str(opening["opening_type"]))
                if depth is None or face is None:
                    missing.add(str(opening["id"]))
                    continue
                center = depth["center_offset_mm"]
                if abs(center)+depth["frame_depth_mm"]/2 > thickness/2+1e-6:
                    raise ValueError("section joinery exceeds physical source host")
                frame, sash, mullion = (face[field] for field in ("frame_face_mm", "sash_face_mm", "mullion_face_mm"))
                count = face["panel_count"]
                panel_width = (width-2*frame-(count-1)*mullion)/count
                if panel_width <= 2*sash or height-2*frame <= 2*sash:
                    raise ValueError("section joinery cannot fit aperture")
                parts = [("frame", (0, 0, width, frame)), ("frame", (0, height-frame, width, height)),
                         ("frame", (0, frame, frame, height-frame)),
                         ("frame", (width-frame, frame, width, height-frame))]
                for index in range(count):
                    x, b, t = frame+index*(panel_width+mullion), frame, height-frame
                    r = x+panel_width
                    parts.extend((component, bounds) for component, bounds in (
                        ("sash", (x, b, r, b+sash)), ("sash", (x, t-sash, r, t)),
                        ("sash", (x, b+sash, x+sash, t-sash)), ("sash", (r-sash, b+sash, r, t-sash)),
                        ("infill", (x+sash, b+sash, r-sash, t-sash))))
                    if index < count-1:
                        parts.append(("frame", (r, b, r+mullion, t)))
                level = float(floor["level_z_mm"])+float(opening["sill_height_mm"])
                for component, (a, b, c, d) in parts:
                    span = interval(offset+a, offset+c, depth[f"{component}_depth_mm"], center)
                    if span:
                        expected.append((str(opening["id"]), str(floor["floor_id"]), str(host["id"]),
                            component, (span[0], level+b, span[1], level+d), face["checksum"], depth["checksum"], depth["source_status"]))
        grounds = [row for row in entities if "SECTION_GROUND" in _xdata_markers(row)
                   and _xdata_mapping(row).get("section_id") == identity]
        if len(grounds) != 1 or grounds[0].dxftype() != "LINE":
            issues.append("missing joinery cut datum")
            origin_x, origin_y = 0.0, 0.0
        else:
            origin_x, origin_y = grounds[0].dxf.start.x, grounds[0].dxf.start.y
        remaining = list(expected)
        gaps = []
        for row in actual:
            tags = _xdata_mapping(row)
            if tags.get("section_id") != identity:
                continue
            if "SECTION_OPENING_ASSEMBLY_GAP" in _xdata_markers(row):
                gaps.append(row)
                continue
            if tags.get("opening_id") in unframed:
                issues.append(f"{tags['opening_id']}: invented section joinery on unframed passage")
                continue
            if (row.dxftype() != "LWPOLYLINE" or not row.closed or row.dxf.elevation != 0
                    or tuple(row.dxf.extrusion) != (0, 0, 1) or not _section_entity_is_plotted(document, row)):
                issues.append("component is noneditable, nonplanar or not plotted")
                continue
            vertices = [(x-origin_x, y-origin_y) for x, y in row.get_points("xy")]
            if len(vertices) != 4 or any(abs(p[2]) > 1e-9 for p in row.get_points("xyb")):
                issues.append("incomplete/curved joinery component")
                continue
            match = None
            for index, (opening_id, floor_id, host_id, component, bounds, face_sha, depth_sha, status) in enumerate(remaining):
                if (tags.get("opening_id"), tags.get("floor_id"), tags.get("wall_id"), tags.get("component"),
                        tags.get("face_profile_checksum"), tags.get("depth_profile_checksum"), tags.get("source_status")) != (
                        opening_id, floor_id, host_id, component, face_sha, depth_sha, status):
                    continue
                left, bottom, right, top = bounds
                corners = [(left, bottom), (right, bottom), (right, top), (left, top)]
                if any(all(all(math.isfinite(v) for v in (*p, *q)) and math.dist(p, q) <= tolerance_mm
                    for p, q in zip(vertices, corners[i:]+corners[:i])) for i in range(4)):
                    match = index
                    break
            if match is None or tags.get("sheet_layout") != f"SECTION-{identity}" or tags.get("recipe_version") != "scaffold.opening_section_prisms/1":
                issues.append("joinery component/source/depth differs or is duplicated")
            else:
                remaining.pop(match)
        if remaining:
            issues.append("source joinery component is missing")
        if len(gaps) != int(bool(missing)):
            issues.append("section assembly gap inventory differs")
        elif missing:
            note = gaps[0]
            ids = [str(tag.value).split("=", 1)[1] for tag in note.get_xdata(APPID_SCAFFOLD)
                   if tag.code == 1000 and str(tag.value).startswith("opening_id=")]
            tags = _xdata_mapping(note)
            if (set(ids) != missing or len(ids) != len(missing) or note.dxftype() != "TEXT"
                    or "section assembly missing" not in note.dxf.text.casefold()
                    or not _section_gap_text_is_readable(document, note) or note.dxf.insert.y >= origin_y
                    or abs(note.dxf.rotation) > 1e-9 or not _section_entity_is_plotted(document, note)
                    or tags.get("gap_code") != "ARCH_SECTION_OPENING_ASSEMBLY_SOURCE_GAP"
                    or tags.get("sheet_layout") != f"SECTION-{identity}"):
                issues.append("section assembly gap is false, missing or unreadable")
        _record_check(checks, errors, name=f"{file_name}:section_joinery:{identity}", passed=not issues,
            error=f"{file_name} {identity} section joinery: {'; '.join(issues)}",
            evidence={"policy": "scaffold.section_joinery_truth/1", "expected_components": len(expected),
                      "source_gaps": sorted(missing), "source_unframed_openings": sorted(unframed),
                      "issues": issues, "tolerance_mm": tolerance_mm})


def _verify_site_frontage_compass(
    *, document: Any, file_name: str, composition: Mapping[str, Any],
    coordinate_contract: Mapping[str, Any], checks: list[dict[str, Any]], errors: list[str],
) -> None:
    """Check physical delivered WCS frontage, not a north glyph/rotation claim."""
    source = composition.get("site_boundary")
    if not isinstance(source, Mapping):
        return
    source_access = _rows(source.get("access_points"))
    road_source = _rows(source.get("road_frontages"))
    source_edges = {(int(row["start_vertex_index"]), int(row["end_vertex_index"])) for row in road_source}
    if not source_edges:
        source_edges = {tuple(edge) for edge in source.get("road_frontage_edges", [])}
    if not source_access and not source_edges:
        return  # No physical frontage source; do not manufacture a compass PASS.
    entities = list(document.modelspace())
    boundary = [e for e in entities if "SITE_BOUNDARY" in _xdata_markers(e) and e.dxftype() == "LWPOLYLINE"]
    roads = [e for e in entities if "ROAD_FRONTAGE" in _xdata_markers(e) and e.dxftype() == "LINE"]
    access = [e for e in entities if "SITE_ACCESS" in _xdata_markers(e) and e.dxftype() == "CIRCLE"]
    issues = []
    expected_ids = [str(row["feature_id"]) for row in source_access]
    actual_ids = [_xdata_mapping(row).get("feature_id", "") for row in access]
    if sorted(actual_ids) != sorted(expected_ids) or len(set(actual_ids)) != len(actual_ids):
        issues.append("source access inventory differs")
    observed_edges = []
    for row in roads:
        pair = _xdata_mapping(row).get("edge", "").split("-")
        if len(pair) != 2 or not all(value.isdigit() for value in pair):
            issues.append("invalid delivered road identity")
        else:
            observed_edges.append(tuple(int(value) for value in pair))
    if set(observed_edges) != source_edges or len(observed_edges) != len(source_edges):
        issues.append("source road inventory differs")
    bearings = ("north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest")
    orientation = coordinate_contract.get("orientation")
    measured = []
    if len(boundary) != 1 or orientation not in bearings:
        issues.append("missing/duplicate site boundary or invalid declared compass")
    else:
        polygon = ShapePolygon(list(boundary[0].get_points("xy")))
        if not polygon.is_valid or polygon.area <= 0:
            issues.append("invalid delivered boundary polygon")
        else:
            angle = math.radians(bearings.index(orientation) * 45.)
            expected = (math.sin(angle), math.cos(angle))
            candidates = []
            for marker in access:
                point = ShapePoint(marker.dxf.center.x, marker.dxf.center.y)
                matches = [road for road in roads if ShapeLine([tuple(road.dxf.start)[:2], tuple(road.dxf.end)[:2]]).distance(point) <= .01]
                if len(matches) != 1:
                    issues.append(f"{_xdata_mapping(marker).get('feature_id')}: access road is missing or ambiguous")
                else:
                    candidates.append(matches[0])
            if not source_access and len(roads) == 1:
                candidates = roads
            if not candidates:
                issues.append("no delivered primary frontage can be verified")
            for road in candidates:
                a, b = tuple(road.dxf.start)[:2], tuple(road.dxf.end)[:2]
                length = math.dist(a, b)
                if length <= 0:
                    issues.append("zero-length road frontage")
                    continue
                normal = (-(b[1] - a[1]) / length, (b[0] - a[0]) / length)
                middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                if polygon.contains(ShapePoint(middle[0] + .1 * normal[0], middle[1] + .1 * normal[1])):
                    normal = (-normal[0], -normal[1])
                if not polygon.boundary.buffer(.01).covers(ShapeLine([a, b])):
                    issues.append("road frontage does not lie on delivered boundary")
                dot = normal[0] * expected[0] + normal[1] * expected[1]
                error = math.degrees(math.acos(max(-1., min(1., dot))))
                measured.append({"edge": _xdata_mapping(road).get("edge"), "outward_wcs": normal,
                                 "expected_compass": expected, "angular_error_deg": error})
                if math.dist(normal, expected) > 1e-7:
                    issues.append(f"road {_xdata_mapping(road).get('edge')}: frontage/FRONT differ {error:.6f} deg")
    _record_check(checks, errors, name=f"{file_name}:site_frontage_compass", passed=not issues,
        error=f"{file_name} site frontage compass: {'; '.join(issues)}",
        evidence={"policy": "scaffold.source_frontage_compass/1", "measurements": measured, "issues": issues})


def _reader_elevation_regions(
    floors: list[Any], *, axis: int, reverse: bool, view_min: float, view_max: float,
    nearest_max: bool, wall_heads: Mapping[str, _WallHeadSource] | None = None,
) -> dict[str, Any]:
    """Independent source arrangement: cast a depth ray through each invariant cell."""
    faces: list[tuple[str, float, float, float, float, float, float]] = []

    def add_face(identity: str, a: Sequence[float], b: Sequence[float], bottom: float, top: float) -> None:
        u, v = [(view_max-p[axis] if reverse else p[axis]-view_min) for p in (a, b)]
        if abs(v-u) > 1.:
            m = (b[1-axis]-a[1-axis])/(v-u)
            faces.append((identity, min(u, v), max(u, v), bottom, top, m, a[1-axis]-m*u))

    for floor in floors:
        for wall in _rows(floor.get("wall_segments")):
            if not wall.get("is_exterior"):
                continue
            a = (float(wall["start_x_mm"]), float(wall["start_y_mm"]))
            b = (float(wall["end_x_mm"]), float(wall["end_y_mm"]))
            bottom, height = float(floor["level_z_mm"]), float(wall["height_mm"])
            if (isinstance(floor["level_z_mm"], bool) or isinstance(wall["height_mm"], bool)
                    or not all(math.isfinite(n) for n in (*a, *b, bottom, height)) or height <= 0):
                raise ValueError("Invalid source elevation visibility dimensions")
            add_face(str(wall["id"]), a, b, bottom, bottom+height)
    if wall_heads is not None:
        for identity, head in wall_heads.items():
            for ring, hole in _reader_region_rings(head.footprint):
                if not hole:
                    for a, b in pairwise([*ring, ring[0]]):
                        add_face(f"head:{identity}", a, b, head.bottom, head.top)
    horizontal = {v for face in faces for v in face[1:3]}
    vertical = {v for face in faces for v in face[3:5]}
    for index, first in enumerate(faces):
        for second in faces[index+1:]:
            if abs(first[5]-second[5]) > 1e-12:
                for tie in (-1e-6, 0., 1e-6):
                    crossing = (second[6]-first[6]+tie)/(first[5]-second[5])
                    if max(first[1], second[1]) < crossing < min(first[2], second[2]):
                        horizontal.add(crossing)
    def partition_axis(values: set[float]) -> list[float]:
        # Skipping a narrow cell after partitioning leaves a slit in every
        # enclosing polygon. Merge numerically coincident cuts before casting.
        cuts: list[float] = []
        for value in sorted(values):
            if not cuts or value - cuts[-1] > 1e-6:
                cuts.append(value)
        return cuts

    cells: dict[str, list[Any]] = {}
    height_cuts = partition_axis(vertical)
    for left, right in pairwise(partition_axis(horizontal)):
        if right-left <= 1e-6:
            continue
        u = (left+right)/2
        for bottom, top in pairwise(height_cuts):
            if top-bottom <= 1e-6:
                continue
            z = (bottom+top)/2
            hits = [(face[5]*u+face[6], face[0]) for face in faces
                    if face[1] < u < face[2] and face[3] < z < face[4]]
            if not hits:
                continue
            depth = (max if nearest_max else min)(hit[0] for hit in hits)
            for candidate, identity in hits:
                if abs(candidate-depth) <= 1e-6:
                    cells.setdefault(identity, []).append(shape_box(left, bottom, right, top))
    return {identity: unary_union(parts).simplify(0.) for identity, parts in cells.items()}


def _reader_region_rings(region: Any) -> list[tuple[list[tuple[float, float]], bool]]:
    if region.is_empty:
        return []
    if region.geom_type == "Polygon":
        return [(list(region.exterior.coords)[:-1], False),
                *[(list(r.coords)[:-1], True) for r in region.interiors]]
    if region.geom_type in {"LineString", "LinearRing", "MultiLineString", "Point", "MultiPoint"}:
        return []  # A boundary-only clip has no filled face contour.
    if region.geom_type in {"MultiPolygon", "GeometryCollection"}:
        return [ring for part in region.geoms for ring in _reader_region_rings(part)]
    raise CadProofError(f"Unsupported source area geometry: {region.geom_type}")


def _verify_elevation_wall_heads(
    *, document: Any, entities: list[Any], ground: Any, direction: str,
    sources: Mapping[str, _WallHeadSource], regions: Mapping[str, Any], tolerance_mm: float,
    file_name: str, checks: list[dict[str, Any]], errors: list[str],
) -> None:
    actual = [row for row in entities if _xdata_mapping(row).get("direction") == direction]
    remaining = {key: _reader_region_rings(region) for key, region in regions.items()}
    expected_count = sum(len(rings) for rings in remaining.values())
    issues = []
    for row in actual:
        tags = _xdata_mapping(row)
        wall_id = tags.get("wall_id", "")
        source = sources.get(wall_id)
        if (source is None or wall_id not in remaining or ground is None
                or tags.get("floor_id") != source.floor_id or tags.get("upper_floor_id") != source.upper_floor_id
                or tags.get("slab_profile_sha256") != source.slab_hash
                or tags.get("supports_gravity") != "false" or tags.get("source_status") != "derived_preliminary"
                or tags.get("sheet_layout") != f"ELEV-{direction}"):
            issues.append(f"{wall_id}: wall-head assembly lineage differs")
            continue
        if (not isinstance(row, LWPolyline) or not row.closed
                or abs(row.dxf.elevation) > tolerance_mm or tuple(row.dxf.extrusion) != (0, 0, 1)
                or any(abs(bulge) > 1e-9 for _, _, bulge in row.get_points("xyb"))
                or not _section_entity_is_plotted(document, row) or _annotation_ink_hidden(document, row)):
            issues.append(f"{wall_id}: wall-head contour is not visible editable planar ink")
            continue
        points = [(x-ground.dxf.start.x, y-ground.dxf.start.y) for x, y in row.get_points("xy")]
        if len(points) < 4 or not ShapePolygon(points).is_valid:
            issues.append(f"{wall_id}: invalid wall-head contour")
            continue
        actual_line = ShapeLine([*points, points[0]])
        rings = remaining[wall_id]
        for index, (points, hole) in enumerate(rings):
            target = ShapeLine([*points, points[0]])
            if (tags.get("visibility_ring") == ("hole" if hole else "outer")
                    and actual_line.hausdorff_distance(target) <= tolerance_mm
                    and abs(actual_line.length-target.length) <= tolerance_mm):
                rings.pop(index)
                break
        else:
            issues.append(f"{wall_id}: wall-head visible geometry differs")
    if any(remaining.values()):
        issues.append("missing wall-head visible contours")
    _record_check(checks, errors, name=f"{file_name}:elevation_wall_head_projection:{direction}",
        passed=not issues, error=f"{file_name} {direction} wall heads: {'; '.join(issues)}",
        evidence={"expected_contours": expected_count, "actual_contours": len(actual), "issues": issues})


def _verify_elevation_opening_projection(
    *, document: Any, file_name: str, composition: Mapping[str, Any],
    tolerance_mm: float, checks: list[dict[str, Any]], errors: list[str],
) -> None:
    """Measure delivered walls/apertures independently of rendering projection."""
    from app.services.calculators.stair_access import validate_stair_passage_drawing_sources
    from app.services.calculators.vehicle_opening_source import (
        validate_cased_opening_sources,
        validate_vehicle_opening_sources,
    )

    floors = _rows(composition.get("floors"))
    validated_unframed_ids = (
        validate_stair_passage_drawing_sources(floors, _rows(composition.get("stair_shafts")))
        | validate_vehicle_opening_sources(floors)
        | validate_cased_opening_sources(floors)
    )
    envelopes = []
    for floor in floors:
        points = _point_rows(floor.get("footprint"))
        profile = floor.get("floor_plate_source")
        if profile is not None:
            if not isinstance(profile, Mapping):
                raise ValueError("Invalid floor plate source in elevation datum")
            region = read_floor_plate_region_mm(profile, floor_id=str(floor["floor_id"]),
                                               floor_number=int(floor["floor_number"]))
            points.extend(point for ring, hole in _reader_region_rings(region) if not hole for point in ring)
        for wall in _rows(floor.get("wall_segments")):
            points.extend([
                (float(wall["start_x_mm"]), float(wall["start_y_mm"])),
                (float(wall["end_x_mm"]), float(wall["end_y_mm"])),
            ])
        if not points:
            points = [point for room in _rows(floor.get("rooms"))
                      for point in _point_rows(room.get("boundary_vertices"))]
        if not all(math.isfinite(value) for point in points for value in point):
            raise ValueError("nonfinite facade source coordinates")
        envelopes.append((floor, _bounds(points)))
    nonempty = [envelope for _floor, envelope in envelopes if envelope]
    if not nonempty:
        return
    definitions = (("SOUTH", 1, "min_y", 0, False), ("NORTH", 1, "max_y", 0, True),
                   ("WEST", 0, "min_x", 1, True), ("EAST", 0, "max_x", 1, False))
    entities = list(document.modelspace())
    head_entities = [row for row in entities if "ELEVATION_WALL_HEAD" in _xdata_markers(row)]
    floors_by_id = {str(floor["floor_id"]): floor for floor in floors}
    wall_heads = {str(wall["id"]): _read_wall_head_source(floor, wall, floors_by_id, tolerance_mm)
        for floor in floors for wall in _rows(floor.get("wall_segments"))
        if wall.get("is_exterior") and wall.get("wall_head_assembly") is not None}
    if any(_xdata_mapping(row).get("direction") not in {view[0] for view in definitions} for row in head_entities):
        errors.append(f"{file_name} wall-head contour has no canonical facade direction")
    for direction, face_axis, bound_key, axis, reverse in definitions:
        low_key, high_key = ("min_x", "max_x") if axis == 0 else ("min_y", "max_y")
        view_min = min(envelope[low_key] for envelope in nonempty)
        view_max = max(envelope[high_key] for envelope in nonempty)
        expected: dict[str, tuple[str, str, list[tuple[float, float]]]] = {}
        expected_walls: dict[str, tuple[str, str, list[tuple[float, float]]]] = {}
        projected_regions = _reader_elevation_regions(floors, axis=axis, reverse=reverse,
            view_min=view_min, view_max=view_max, nearest_max=direction in {"NORTH", "EAST"}, wall_heads=wall_heads)
        wall_regions = {identity: region for identity, region in projected_regions.items() if not identity.startswith("head:")}
        opening_regions = {}
        selected_wall_count = 0
        for floor, envelope in envelopes:
            if not envelope:
                continue
            hosts = {}
            for wall in _rows(floor.get("wall_segments")):
                if not wall.get("is_exterior"):
                    continue
                first = (float(wall["start_x_mm"]), float(wall["start_y_mm"]))
                second = (float(wall["end_x_mm"]), float(wall["end_y_mm"]))
                if str(wall["id"]) in wall_regions:
                    hosts[str(wall["id"])] = (first, second)
                    xs = sorted(view_max - point[axis] if reverse else point[axis] - view_min
                                for point in (first, second))
                    bottom, height = float(floor["level_z_mm"]), float(wall["height_mm"])
                    if (isinstance(floor["level_z_mm"], bool) or isinstance(wall["height_mm"], bool)
                            or not math.isfinite(bottom) or not math.isfinite(height) or height <= 0):
                        raise ValueError(f"wall {wall['id']} has invalid source elevation dimensions")
                    expected_walls[str(wall["id"])] = (str(floor["floor_id"]), str(wall["id"]),
                        [(xs[0], bottom), (xs[1], bottom), (xs[1], bottom + height), (xs[0], bottom + height)])
            selected_wall_count += len(hosts)
            for opening in _rows(floor.get("openings")):
                host_id = str(opening.get("host_wall_segment_id") or "")
                if host_id not in hosts:
                    continue
                first, second = hosts[host_id]
                length = math.dist(first, second)
                start_distance = float(opening["position_along_wall_mm"])
                end_distance = start_distance + float(opening["width_mm"])
                if (not all(math.isfinite(value) for value in (length, start_distance, end_distance))
                        or length <= 0 or start_distance < 0 or end_distance <= start_distance
                        or end_distance > length + 1e-6):
                    raise ValueError(f"opening {opening.get('id')} has an invalid source span")
                endpoints = [first[axis] + (second[axis]-first[axis]) * distance / length
                             for distance in (start_distance, end_distance)]
                xs = sorted(view_max-coordinate if reverse else coordinate-view_min
                            for coordinate in endpoints)
                bottom = float(floor["level_z_mm"]) + float(opening["sill_height_mm"])
                top = bottom + float(opening["height_mm"])
                region = shape_box(xs[0], bottom, xs[1], top).intersection(wall_regions[host_id])
                if region.is_empty or region.area <= 1e-6:
                    continue
                opening_regions[str(opening["id"])] = region
                expected[str(opening["id"])] = (str(floor["floor_id"]), host_id,
                    [(xs[0], bottom), (xs[1], bottom), (xs[1], top), (xs[0], top)])
        grounds = [entity for entity in entities if "ELEVATION_GROUND" in _xdata_markers(entity)
                   and _xdata_mapping(entity).get("direction") == direction]
        actual = [entity for entity in entities if "ELEVATION_OPENING" in _xdata_markers(entity)
                  and _xdata_mapping(entity).get("direction") == direction]
        actual_walls = [entity for entity in entities if "ELEVATION_WALL" in _xdata_markers(entity)
                        and _xdata_mapping(entity).get("direction") == direction]
        if selected_wall_count == 0 and not grounds and not actual and not any(
                _xdata_mapping(row).get("direction") == direction for row in head_entities):
            continue
        issues = []
        ground = grounds[0] if len(grounds) == 1 and grounds[0].dxftype() == "LINE" else None
        if ground is None or (
            abs(ground.dxf.end.x - ground.dxf.start.x - (view_max-view_min)) > tolerance_mm
            or abs(ground.dxf.end.y-ground.dxf.start.y) > tolerance_mm
        ):
            issues.append("missing, duplicate or wrong-length facade datum")
        actual_ids = [_xdata_mapping(entity).get("opening_id", "") for entity in actual]
        if set(actual_ids) != set(expected):
            issues.append(f"opening inventory differs from source facade: missing={sorted(set(expected)-set(actual_ids))}, unexpected={sorted(set(actual_ids)-set(expected))}")
        wall_ids = [_xdata_mapping(entity).get("wall_id", "") for entity in actual_walls]
        if set(wall_ids) != set(expected_walls):
            issues.append(f"wall inventory differs from source facade: missing={sorted(set(expected_walls)-set(wall_ids))}, unexpected={sorted(set(wall_ids)-set(expected_walls))}")
        remaining_rings = {(wall, identity): _reader_region_rings(region)
            for wall, regions in ((True, wall_regions), (False, opening_regions))
            for identity, region in regions.items()}
        for entity in [*actual, *actual_walls]:
            data = _xdata_mapping(entity)
            is_wall = "ELEVATION_WALL" in _xdata_markers(entity)
            opening_id = data.get("wall_id" if is_wall else "opening_id", "")
            expected_rows = expected_walls if is_wall else expected
            if opening_id not in expected_rows or ground is None:
                continue
            floor_id, wall_id, corners = expected_rows[opening_id]
            if _annotation_ink_hidden(document, entity) or not _section_entity_is_plotted(document, entity):
                issues.append(f"{opening_id}: source-visible contour is hidden or outside plotted viewport")
            if ((not is_wall and data.get("floor_id") != floor_id) or data.get("wall_id") != wall_id
                    or data.get("sheet_layout") != f"ELEV-{direction}"):
                issues.append(f"{opening_id}: host/floor/view identity differs")
            if entity.dxftype() != "LWPOLYLINE" or not entity.closed:
                issues.append(f"{opening_id}: aperture is not a closed editable rectangle")
                continue
            vertices = [(float(x)-ground.dxf.start.x, float(y)-ground.dxf.start.y)
                        for x, y in entity.get_points("xy")]
            edges = list(zip(vertices, vertices[1:]+vertices[:1]))
            orthogonal_edges = len(vertices) >= 4 and all(
                (abs(first[0]-second[0]) <= 1e-6) != (abs(first[1]-second[1]) <= 1e-6)
                for first, second in edges
            )
            if (not orthogonal_edges
                    or any(abs(point[2]) > 1e-9 for point in entity.get_points("xyb"))
                    or abs(entity.dxf.elevation) > tolerance_mm
                    or math.dist(tuple(entity.dxf.extrusion), (0, 0, 1)) > 1e-9):
                issues.append(f"{opening_id}: curved, crossed or off-plane aperture edges")
            remaining = remaining_rings[(is_wall, opening_id)]
            if len(vertices) < 3 or not ShapePolygon(vertices).is_valid:
                issues.append(f"{opening_id}: invalid visible contour")
                continue
            line = ShapeLine([*vertices, vertices[0]])
            hole = data.get("visibility_ring", "outer")
            match = next((i for i, (points, is_hole) in enumerate(remaining)
                          if hole == ("hole" if is_hole else "outer")
                          and line.hausdorff_distance(ShapeLine([*points, points[0]])) <= tolerance_mm
                          and abs(line.length-ShapeLine([*points, points[0]]).length) <= tolerance_mm), None)
            if match is None:
                issues.append(f"{opening_id}: source endpoint/level/visible-region geometry differs")
            else:
                remaining.pop(match)
        for (_wall, identity), rings in remaining_rings.items():
            if rings:
                issues.append(f"{identity}: missing actual source-visible contour")
        _record_check(checks, errors,
            name=f"{file_name}:elevation_opening_projection:{direction}",
            passed=not issues, error=f"{file_name} {direction} elevation: {'; '.join(issues)}",
            evidence={"policy": "scaffold.elevation_opening_projection/1",
                      "expected_openings": len(expected), "actual_openings": len(actual),
                      "expected_walls": len(expected_walls), "actual_walls": len(actual_walls),
                      "tolerance_mm": tolerance_mm, "issues": issues})
        _verify_elevation_joinery(entities=entities, direction=direction, ground=ground,
            apertures=expected, openings={str(row["id"]): row for floor in floors for row in _rows(floor.get("openings"))},
            visible_regions=wall_regions,
            validated_unframed_ids=validated_unframed_ids,
            file_name=file_name, tolerance_mm=tolerance_mm, checks=checks, errors=errors)
        _verify_elevation_dimensions(document=document, entities=entities, floors=floors, direction=direction,
            axis=axis, reverse=reverse, view_min=view_min, view_max=view_max, ground=ground,
            file_name=file_name, tolerance_mm=tolerance_mm, checks=checks, errors=errors)
        _verify_elevation_storeys(entities=entities, floors=floors, direction=direction,
            axis=axis, reverse=reverse, view_min=view_min, view_max=view_max, ground=ground,
            expected_walls=expected_walls, wall_heads=wall_heads, file_name=file_name, tolerance_mm=tolerance_mm,
            checks=checks, errors=errors)
        if wall_heads or head_entities:
            head_regions = {identity.removeprefix("head:"): region for identity, region in projected_regions.items()
                            if identity.startswith("head:")}
            _verify_elevation_wall_heads(document=document, entities=head_entities, ground=ground,
                direction=direction, sources=wall_heads, regions=head_regions, tolerance_mm=tolerance_mm,
                file_name=file_name, checks=checks, errors=errors)
        _verify_elevation_roof(entities=entities, direction=direction, ground=ground, document=document,
            composition=composition, axis=axis, reverse=reverse, view_min=view_min, view_max=view_max,
            file_name=file_name, tolerance_mm=tolerance_mm, checks=checks, errors=errors)


def _verify_plan_coordinate_parity(
    *,
    documents: Mapping[str, Any],
    contracts: Mapping[str, Mapping[str, Any]],
    sanitary_fixture_types: frozenset[tuple[str, str]],
    tolerance_mm: float,
    building_rotation_deg: float = 0.0,
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    architecture = documents.get("A-ARCH.dxf")
    architecture_contract = contracts.get("A-ARCH.dxf")
    if architecture is None or architecture_contract is None:
        return
    source_sheets = _plan_sheet_by_floor(architecture_contract, "floor_plan")
    targets = (
        ("E-ELECTRICAL.dxf", "power_plan"),
        ("E-ELECTRICAL.dxf", "lighting_rcp"),
        ("P-SANITARY.dxf", "sanitary_plan"),
    )
    for file_name, model_kind in targets:
        target_document = documents.get(file_name)
        target_contract = contracts.get(file_name)
        if target_document is None or target_contract is None:
            continue
        target_sheets = _plan_sheet_by_floor(target_contract, model_kind)
        for floor_number in sorted(set(source_sheets) & set(target_sheets)):
            source_geometry = _plan_source_geometry(
                architecture,
                source_sheets[floor_number],
                exclude_decorative_fixture_types=(
                    sanitary_fixture_types if model_kind == "sanitary_plan" else frozenset()
                ),
            )
            target_geometry = _plan_source_geometry(
                target_document,
                target_sheets[floor_number],
            )
            if model_kind == "lighting_rcp":
                host_layers = {"A-WALL", "A-WALL-HATCH", "A-DOOR", "A-WIND",
                               "A-STAIR", "A-STAIR-OVERHEAD"}
                source_geometry = {key: values for key, values in source_geometry.items()
                                   if key[1] in host_layers}
                target_geometry = {key: values for key, values in target_geometry.items()
                                   if key[1] in host_layers}
            passed = bool(source_geometry) and _geometry_maps_equal(
                source_geometry,
                target_geometry,
                tolerance_mm,
            )
            _record_check(
                checks,
                errors,
                name=(f"{file_name}:floor_{floor_number}:rcp_host_wcs_coordinate_parity"
                      if model_kind == "lighting_rcp"
                      else f"{file_name}:floor_{floor_number}:wcs_coordinate_parity"),
                passed=passed,
                error=(
                    f"{file_name} floor {floor_number} architectural context differs "
                    f"from A-ARCH by more than {tolerance_mm:g} mm"
                ),
                evidence={
                    "source_signature_count": sum(map(len, source_geometry.values())),
                    "target_signature_count": sum(map(len, target_geometry.values())),
                    "tolerance_mm": tolerance_mm,
                },
            )

    sanitary = documents.get("P-SANITARY.dxf")
    sanitary_contract = contracts.get("P-SANITARY.dxf")
    if sanitary is None or sanitary_contract is None:
        return
    plan_sheets = _plan_sheet_by_floor(sanitary_contract, "sanitary_plan")
    for sheet in _rows(sanitary_contract.get("sheets")):
        if sheet.get("model_kind") != "wet_room_detail":
            continue
        sheet_id = str(sheet["sheet_id"])
        if sheet_id not in sanitary.layouts.names():
            _record_check(checks, errors,
                          name=f"P-SANITARY.dxf:{sheet_id}:detail_wcs_coordinate_parity",
                          passed=False, error=f"P-SANITARY.dxf {sheet_id} required wet-room layout is missing")
            continue
        room_id = str(sheet.get("viewport_crop_source_id") or "")
        detail_floor = sheet.get("floor_number")
        parent_sheet = plan_sheets.get(detail_floor, "") if isinstance(detail_floor, int) else ""
        source = _plan_source_geometry(sanitary, parent_sheet)
        target = _plan_source_geometry(sanitary, sheet_id)
        source_room = {key: values for key, values in source.items() if key[2:] == ("room_id", room_id)}
        target_room = {key: values for key, values in target.items() if key[2:] == ("room_id", room_id)}
        viewports = [row for row in sanitary.layout(sheet_id).query("VIEWPORT")
                     if int(row.dxf.id) > 1 and int(row.dxf.status) > 0]
        final_crop = None
        final_frame = sheet.get("viewport_crop")
        final_crop_source = "contract_summary" if final_frame is not None else None
        if len(viewports) == 1:
            viewport_data = _xdata_mapping(viewports[0])
            raw_frame = viewport_data.get("viewport_crop_bounds_mm")
            if raw_frame is not None:
                # Immutable source contracts do not contain the fitted frame.
                # Use delivered viewport XDATA, whose source crop and physical
                # coverage are also checked by _verify_sheet_contracts.
                final_crop_source = "active_viewport_xdata"
                final_frame = {}
                if (viewport_data.get("viewport_crop_mode") == "source_wet_room"
                        and viewport_data.get("viewport_crop_source_kind") == "room_boundary"
                        and viewport_data.get("viewport_crop_source_id") == room_id):
                    final_frame = {"bounds_mm": raw_frame.split(",")}
        final_crop_valid = final_frame is None or isinstance(final_frame, Mapping)
        raw_final_crop = final_frame.get("bounds_mm") if isinstance(final_frame, Mapping) else None
        if final_frame is not None and raw_final_crop is None:
            final_crop_valid = False
        if raw_final_crop is not None:
            try:
                if not isinstance(raw_final_crop, (list, tuple)) or len(raw_final_crop) != 4:
                    raise ValueError("invalid final detail frame")
                if any(isinstance(value, bool) for value in raw_final_crop):
                    raise ValueError("boolean final detail frame")
                final_crop = tuple(float(value) for value in raw_final_crop)
                final_crop_valid = (all(math.isfinite(value) for value in final_crop)
                    and final_crop[0] < final_crop[2] and final_crop[1] < final_crop[3])
            except (TypeError, ValueError, OverflowError):
                final_crop_valid = False
        room_bounds = [bounds for key, values in source_room.items() if key[1] == "A-ROOM" for bounds in values]
        crop = None
        if room_bounds:
            # Derive crop relevance from the verified parent boundary, not from
            # metadata on the detail being audited. Facade ownership can extend
            # beyond this room; only intersecting wall segments belong here.
            crop = (
                min(b[0] for b in room_bounds) - WET_ROOM_CONTEXT_MARGIN_MM,
                min(b[1] for b in room_bounds) - WET_ROOM_CONTEXT_MARGIN_MM,
                max(b[2] for b in room_bounds) + WET_ROOM_CONTEXT_MARGIN_MM,
                max(b[3] for b in room_bounds) + WET_ROOM_CONTEXT_MARGIN_MM,
            )
            source_relevance = final_crop if final_crop_valid and final_crop is not None else crop

            def in_frame(box: Sequence[float], frame: Sequence[float] = source_relevance) -> bool:
                return not (box[2] < frame[0] or box[0] > frame[2] or box[3] < frame[1] or box[1] > frame[3])

            # The viewport clips ink, but a retained opening INSERT still owns its
            # complete definition. Derive required siblings from the parent only.
            retained_parts = set()
            for ref in sanitary.modelspace().query("INSERT"):
                data = _xdata_mapping(ref)
                if (data.get("cad_sheet_id") != parent_sheet or data.get("room_id") != room_id
                        or "OPENING" not in _xdata_markers(ref)):
                    continue
                parts = [(part.dxftype(), data.get("source_layer"),
                          (box.extmin.x, box.extmin.y, box.extmax.x, box.extmax.y))
                         for part in _plan_symbol_parts(ref) if (box := bbox.extents([part], fast=True)).has_data]
                if any(in_frame(item[2]) for item in parts):
                    retained_parts.update(parts)
            source_room = {
                key: relevant
                for key, values in source_room.items()
                if (relevant := [
                    bounds for bounds in values
                    if key[1] not in {"A-WALL", "A-WALL-HATCH", "A-DOOR", "A-WIND"}
                    or in_frame(bounds) or (key[0], key[1], bounds) in retained_parts
                ])
            }
        # A detail is a subset of the verified plan, not a separately authored
        # room. Its full focus-room geometry and every retained context entity
        # must remain registered to the plan, including openings and furniture.
        context_matches = True
        for key, values in target.items():
            remaining = list(source.get(key, ()))
            for bounds in values:
                match = next((index for index, candidate in enumerate(remaining)
                              if all(abs(a - b) <= tolerance_mm
                                     for a, b in zip(bounds, candidate, strict=True))), None)
                if match is None:
                    context_matches = False
                    break
                remaining.pop(match)
        is_subdivided_detail = isinstance(
            sheet.get("viewport_crop_bounds_mm"), (list, tuple)
        )
        source_crop = None
        subdivision_crop_valid = not is_subdivided_detail
        if is_subdivided_detail:
            try:
                declared = tuple(float(value) for value in sheet["viewport_crop_bounds_mm"])
                if (len(declared) != 4 or not all(math.isfinite(value) for value in declared)
                        or declared[0] >= declared[2] or declared[1] >= declared[3]):
                    raise ValueError("invalid detail source crop")
                local_rooms = []
                for entity in sanitary.modelspace().query("LWPOLYLINE"):
                    data = _xdata_mapping(entity)
                    if (data.get("cad_sheet_id") != parent_sheet
                            or data.get("source_layer") != "A-ROOM"
                            or data.get("room_id") != room_id):
                        continue
                    local = entity.copy()
                    local.transform(Matrix44.z_rotate(math.radians(building_rotation_deg)))
                    extents = bbox.extents([local], fast=True)
                    if extents.has_data:
                        local_rooms.append(extents)
                if local_rooms:
                    source_crop = (
                        max(declared[0], min(b.extmin.x for b in local_rooms) - WET_ROOM_CONTEXT_MARGIN_MM),
                        max(declared[1], min(b.extmin.y for b in local_rooms) - WET_ROOM_CONTEXT_MARGIN_MM),
                        min(declared[2], max(b.extmax.x for b in local_rooms) + WET_ROOM_CONTEXT_MARGIN_MM),
                        min(declared[3], max(b.extmax.y for b in local_rooms) + WET_ROOM_CONTEXT_MARGIN_MM),
                    )
                    subdivision_crop_valid = source_crop[0] < source_crop[2] and source_crop[1] < source_crop[3]
            except (TypeError, ValueError, OverflowError):
                subdivision_crop_valid = False
        expected_walls, plotted_walls = {}, {}
        wall_context_matches = False
        if crop is not None and len(viewports) == 1 and subdivision_crop_valid and final_crop_valid:
            viewport = viewports[0]
            matrix = viewport.get_transformation_matrix()
            center = viewport.dxf.center
            paper_bounds = (center.x-viewport.dxf.width/2, center.y-viewport.dxf.height/2,
                            center.x+viewport.dxf.width/2, center.y+viewport.dxf.height/2)

            def intersects_detail(bounds: tuple[float, float, float, float]) -> bool:
                # Numeric framing may move blank margins beyond the provisional
                # room crop. That newly exposed source ink remains mandatory.
                relevant_crop = final_crop if final_crop is not None else crop
                if (bounds[2] < relevant_crop[0] or bounds[0] > relevant_crop[2]
                        or bounds[3] < relevant_crop[1] or bounds[1] > relevant_crop[3]):
                    return False
                corners = [matrix.transform((x, y, 0)) for x, y in (
                    (bounds[0], bounds[1]), (bounds[0], bounds[3]),
                    (bounds[2], bounds[1]), (bounds[2], bounds[3]),
                )]
                return not (max(point.x for point in corners) < paper_bounds[0]
                            or min(point.x for point in corners) > paper_bounds[2]
                            or max(point.y for point in corners) < paper_bounds[1]
                            or min(point.y for point in corners) > paper_bounds[3])

            # Parent-plan walls are shared context regardless of their room ID.
            # Compare complete source edges; clipping must not rescale or redraw them.
            wall_source = _plan_source_geometry(
                sanitary, parent_sheet, source_crop_bounds_mm=source_crop if final_crop is None else None,
                building_rotation_deg=building_rotation_deg,
            )
            expected_walls = {key: relevant for key, values in wall_source.items()
                              if key[1] in {"A-WALL", "A-WALL-HATCH"}
                              and (relevant := [bounds for bounds in values if intersects_detail(bounds)])}
            plotted_walls = {key: relevant for key, values in _plan_source_geometry(
                sanitary, sheet_id, plotted_viewport=viewport,
                source_crop_bounds_mm=source_crop if final_crop is None else None, building_rotation_deg=building_rotation_deg,
            ).items() if key[1] in {"A-WALL", "A-WALL-HATCH"}
                and (relevant := [bounds for bounds in values if intersects_detail(bounds)])}
            wall_context_matches = _geometry_maps_equal(expected_walls, plotted_walls, tolerance_mm)
        _record_check(
            checks, errors,
            name=f"P-SANITARY.dxf:{sheet_id}:detail_wcs_coordinate_parity",
            passed=bool(source_room) and bool(target_room) and context_matches and wall_context_matches
            and (
                is_subdivided_detail
                or _geometry_maps_equal(source_room, target_room, tolerance_mm)
            ),
            error=f"P-SANITARY.dxf {sheet_id} detail architectural context differs from its source plan "
                  f"(source wall edges={sum(map(len, expected_walls.values()))}, "
                  f"plotted wall edges={sum(map(len, plotted_walls.values()))})",
            evidence={"source_room": room_id, "target_signatures": len(target), "tolerance_mm": tolerance_mm,
                      "expected_wall_edges": sum(map(len, expected_walls.values())),
                      "plotted_wall_edges": sum(map(len, plotted_walls.values())),
                      "source_subdivision_crop_mm": source_crop,
                      "subdivision_crop_valid": subdivision_crop_valid,
                      "final_crop_mm": final_crop,
                      "final_crop_source": final_crop_source,
                      "final_crop_valid": final_crop_valid,
                      "wall_context_matches": wall_context_matches},
        )


def _verify_sanitary_leader_targets(*, document: Any, file_name: str,
                                    checks: list[dict[str, Any]], errors: list[str]) -> None:
    """Compare actual paper vertices with independently projected native anchors."""
    anchors: dict[tuple[str, str], Any] = {}
    for circle in _sanitary_parts(document):
        if circle.dxftype() != "CIRCLE":
            continue
        data = _xdata_mapping(circle)
        if data.get("fixture_id"):
            anchors[(data.get("cad_sheet_id", ""), data["fixture_id"])] = circle.dxf.center
    inspected, failures = 0, []
    for layout in document.layouts:
        expected = {key: point for key, point in anchors.items() if key[0] == layout.name}
        if not expected:
            continue
        viewports = [vp for vp in layout.query("VIEWPORT") if int(vp.dxf.id) > 1 and int(vp.dxf.status) > 0]
        if len(viewports) != 1:
            failures.append(f"{layout.name}: no unique native viewport")
            continue
        viewport = viewports[0]
        ratio = float(viewport.dxf.height) / float(viewport.dxf.view_height)
        angle = math.radians(float(viewport.dxf.view_twist_angle))
        c, s = math.cos(angle), math.sin(angle)
        target, center, paper = viewport.dxf.view_target_point, viewport.dxf.view_center_point, viewport.dxf.center
        seen: set[tuple[str, str]] = set()
        for leader in layout.query("LWPOLYLINE"):
            if "SANITARY_FIXTURE_CALLOUT" not in _xdata_markers(leader):
                continue
            data = _xdata_mapping(leader)
            key = (layout.name, data.get("fixture_id", ""))
            point = expected.get(key)
            if point is None or key in seen or len(leader) < 2:
                failures.append(f"{layout.name}/{key[1]}: missing/duplicate fixture reference")
                continue
            seen.add(key)
            dx, dy = point.x - target.x, point.y - target.y
            projected = (paper.x + (dx * c - dy * s - center.x) * ratio,
                         paper.y + (dx * s + dy * c - center.y) * ratio)
            first = leader.get_points()[0]
            inspected += 1
            if math.hypot(float(first[0]) - projected[0], float(first[1]) - projected[1]) > ratio + 1e-6:
                failures.append(f"{layout.name}/{key[1]}: leader does not reach native fixture anchor")
        if seen != set(expected):
            failures.append(f"{layout.name}: missing fixture leaders")
    _record_check(checks, errors, name=f"{file_name}:native_fixture_leader_targets",
                  passed=bool(inspected) and not failures,
                  error=f"{file_name} fixture leader endpoints disagree with native viewport geometry",
                  evidence={"inspected_leaders": inspected, "failures": failures})


def _verify_sanitary_schedule_content(
    *, document: Any, file_name: str, composition: Mapping[str, Any], contract: Mapping[str, Any],
    checks: list[dict[str, Any]], errors: list[str],
) -> None:
    """Read actual schedule cells against source, never the placement recipe."""
    from app.services.generators.cad_package_contract import paper_source_status_label
    from app.services.generators.cad_rendered_drafting_gate import _entity_bounds
    from app.services.generators.sanitary_annotation_layout import fixture_display_name

    rooms = {str(row.get("id")): str(row.get("name") or row.get("room_type") or "")
             for floor in _rows(composition.get("floors")) for row in _rows(floor.get("rooms"))}
    def number(value: object, *, connection: bool = False) -> str:
        from decimal import Decimal

        if value is None or value == "":
            return "-"
        if value == 0:
            return "-" if connection else "0"
        decimal = Decimal(str(value))
        exponent = decimal.as_tuple().exponent
        if not isinstance(exponent, int):
            raise ValueError(f"nonfinite schedule value for source {identity}")
        return format(decimal, "f").rstrip("0").rstrip(".") if exponent < 0 else format(decimal, "f")

    expected_fixtures = {}
    for fixture in _rows(composition.get("fixtures")):
        identity = str(fixture.get("fixture_id") or fixture.get("plumbing_fixture_id") or fixture.get("id") or "")
        catalog = str(fixture.get("catalog_ref") or "")
        source = fixture.get("source_ref", {})
        expected_fixtures[identity] = {
            "FIXTURE ID": str(source.get("display_id") or "") if isinstance(source, Mapping) else "",
            "TYPE": fixture_display_name(str(fixture.get("fixture_type") or "")),
            "FL": number(fixture.get("floor_number")),
            "ROOM": rooms.get(str(fixture.get("room_id") or "")) or "Room source pending",
            "CATALOG": "Selected; name pending" if _VISIBLE_UUID_PATTERN.fullmatch(catalog)
                else catalog or "Selection pending",
            "QTY": "1",
            "D/S/V mm": "/".join(number(fixture.get(field), connection=True)
                                   for field in ("drain_size_mm", "supply_size_mm", "vent_size_mm")),
            "DFU": number(fixture.get("dfu")), "WSFU": number(fixture.get("wsfu")),
            "STATUS": paper_source_status_label(fixture.get("source_status")),
        }
    systems = {"supply": "Cold-water pipe", "supply_cold": "Cold-water pipe", "cold_water": "Cold-water pipe",
               "supply_hot": "Hot-water pipe", "hot_water": "Hot-water pipe", "soil": "Soil pipe",
               "drain": "Drainage pipe", "drainage": "Drainage pipe", "waste": "Waste pipe", "vent": "Vent pipe"}
    expected_routes = {}
    for route in _rows(composition.get("routes")):
        identity = str(route.get("source_route_id") or route.get("route_id") or "")
        system = str(route.get("route_type") or "")
        source = route.get("source_ref", {})
        expected_routes[identity] = {
            "PIPE ID": str(source.get("display_id") or "") if isinstance(source, Mapping) else "",
            "SYSTEM": systems.get(system, system.replace("_", " ").title()),
            "FL": number(route.get("floor_number")), "DN mm": number(route.get("diameter_mm")),
            "SLOPE": number(route.get("slope_percent")),
            "FLOW": str(route.get("direction_label") or "Direction source pending"),
            "MAT": str(route.get("material") or "Material source pending"),
            "STATUS": paper_source_status_label(route.get("source_status")),
        }
    numeric_fields = {"FL", "QTY", "D/S/V mm", "DFU", "WSFU", "DN mm", "SLOPE"}
    headings = {
        "fixture_schedule": {"FIXTURE ID": "Fixture reference", "TYPE": "Fixture name", "FL": "Floor",
            "ROOM": "Room", "CATALOG": "Catalog selection", "QTY": "Qty",
            "D/S/V mm": "Drain / supply / vent (mm)", "DFU": "DFU", "WSFU": "WSFU", "STATUS": "Source status"},
        "pipe_route_schedule": {"PIPE ID": "Pipe reference", "SYSTEM": "System", "FL": "Floor", "DN mm": "DN (mm)",
            "SLOPE": "Slope (%)", "FLOW": "Flow direction", "MAT": "Material", "STATUS": "Source status"},
    }
    notes = {
        "fixture_schedule": "Each row is one source fixture instance. Pending catalog selections are not product or price approvals.",
        "pipe_route_schedule": "Endpoint identities, plan / vertical / installed takeoff lengths and BOQ basis need source verification. "
            "Do not measure pipe quantities from this NTS schedule or riser diagram.",
    }
    entities = [(entity, _xdata_mapping(entity)) for entity in document.modelspace()]
    for kind, id_key, expected in (
        ("fixture_schedule", "fixture_id", expected_fixtures),
        ("pipe_route_schedule", "route_id", expected_routes),
    ):
        sheets = [row for row in _rows(contract.get("sheets")) if row.get("model_kind") == kind]
        sheet_ids = {str(row.get("sheet_id") or "") for row in sheets}
        issues = []
        observed: dict[tuple[str, str], int] = {}
        observed_headers: dict[tuple[str, str], int] = {}
        grids: dict[tuple[str, str, str], list[DXFGraphic]] = {}
        for entity, data in entities:
            sheet_id = data.get("cad_sheet_id", "")
            if sheet_id not in sheet_ids or "SCHEDULE_GRID" not in _xdata_markers(entity):
                continue
            grid_key = (sheet_id, data.get(id_key, ""), data.get("schedule_field", ""))
            grids.setdefault(grid_key, []).append(entity)
        for entity, data in entities:
            sheet_id, identity, field = data.get("cad_sheet_id", ""), data.get(id_key, ""), data.get("schedule_field", "")
            if sheet_id not in sheet_ids or "SCHEDULE_CELL" not in _xdata_markers(entity):
                continue
            header = not identity and data.get("header") == "true"
            label = f"{sheet_id}/{identity}/{field}/handle={entity.dxf.handle}"
            key = (sheet_id, field) if header else (identity, field)
            inventory = observed_headers if header else observed
            inventory[key] = inventory.get(key, 0) + 1
            if entity.dxftype() not in {"TEXT", "MTEXT"}:
                issues.append(f"{label}: not editable native text")
                continue
            wanted = headings[kind].get(field) if header else expected.get(identity, {}).get(field)
            text = entity.plain_text() if entity.dxftype() == "MTEXT" else str(entity.dxf.text)
            normalize = (lambda value: re.sub(r"\s+", "", value)) if field == "CATALOG" else (lambda value: " ".join(value.split()))
            if wanted is None or normalize(text) != normalize(wanted):
                issues.append(f"{label}: printed {text!r} != source {wanted!r}")
            if not header and identity in expected and id_key == "fixture_id" and data.get("room_id") not in {
                str(row.get("room_id") or "") for row in _rows(composition.get("fixtures"))
                if str(row.get("fixture_id") or row.get("plumbing_fixture_id") or row.get("id")) == identity
            }:
                issues.append(f"{label}: wrong room identity")
            failure = _sanitary_part_plot_failure(document, entity, sheet_id)
            if failure:
                issues.append(f"{label}: {failure}")
            borders = grids.get((sheet_id, identity, field), [])
            if len(borders) != 1 or not isinstance(borders[0], LWPolyline) or not borders[0].closed:
                issues.append(f"{label}: missing/duplicate/native cell border")
                continue
            border = borders[0]
            failure = _sanitary_part_plot_failure(document, border, sheet_id)
            if failure:
                issues.append(f"{label}: cell border {failure}")
            bounds, cell = _entity_bounds(entity), _entity_bounds(border)
            if bounds is None or cell is None:
                issues.append(f"{label}: no measurable cell/text bounds")
                continue
            layout = document.layouts.get(sheet_id)
            viewports = [viewport for viewport in layout.query("VIEWPORT") if viewport.dxf.id > 1]
            if len(viewports) != 1:
                continue
            viewport = viewports[0]
            denominator = float(viewport.dxf.view_height) / float(viewport.dxf.height)
            text_height = float(entity.dxf.get("char_height" if entity.dxftype() == "MTEXT" else "height", 0))
            if text_height / denominator < 2.5 - 1e-6:
                issues.append(f"{label}: plotted text below 2.5 mm")
            if not (cell[0] + .5 * denominator <= bounds[0] and bounds[2] <= cell[2] - .5 * denominator
                    and cell[1] + .5 * denominator <= bounds[1] and bounds[3] <= cell[3] - .5 * denominator):
                issues.append(f"{label}: actual text crosses cell border")
            if field in numeric_fields and abs((bounds[0] + bounds[2] - cell[0] - cell[2]) / 2) > .4 * denominator:
                issues.append(f"{label}: numeric text not centered")
            if not header and field in numeric_fields and len(text.splitlines()) != 1:
                issues.append(f"{label}: numeric value split across lines")
        wanted_keys = {(identity, field) for identity, fields in expected.items() for field in fields}
        if set(observed) != wanted_keys or any(count != 1 for count in observed.values()):
            issues.append(f"{kind}: incomplete/foreign/duplicate cell inventory; missing={sorted(wanted_keys - set(observed))[:8]}")
        if not sheets or len(sheet_ids) != len(sheets):
            issues.append(f"{kind}: missing/duplicate contracted pages")
        wanted_headers = {(sheet_id, field) for sheet_id in sheet_ids for field in headings[kind]}
        if set(observed_headers) != wanted_headers or any(count != 1 for count in observed_headers.values()):
            issues.append(f"{kind}: incomplete/foreign/duplicate headers; missing={sorted(wanted_headers - set(observed_headers))[:8]}")
        for sheet_id in sorted(sheet_ids):
            for field, wanted in (("SCHEDULE_TITLE", "FIXTURE SCHEDULE" if kind == "fixture_schedule" else "PIPE ROUTE SCHEDULE"),
                                  ("SCHEDULE_NOTE", notes[kind])):
                matching = [entity for entity, data in entities if data.get("cad_sheet_id") == sheet_id
                            and data.get("schedule_field") == field]
                label = f"{sheet_id}/{field}"
                if len(matching) != 1 or matching[0].dxftype() not in {"MTEXT", "TEXT"}:
                    issues.append(f"{label}: missing/duplicate editable text")
                    continue
                entity = matching[0]
                printed = entity.plain_text() if entity.dxftype() == "MTEXT" else str(entity.dxf.text)
                if " ".join(printed.split()) != wanted:
                    issues.append(f"{label}: printed {printed!r} != required {wanted!r}")
                failure = _sanitary_part_plot_failure(document, entity, sheet_id)
                if failure:
                    issues.append(f"{label}: {failure}")
                viewports = [v for v in document.layouts.get(sheet_id).query("VIEWPORT") if v.dxf.id > 1]
                if len(viewports) == 1:
                    denominator = float(viewports[0].dxf.view_height) / float(viewports[0].dxf.height)
                    height = float(entity.dxf.get("char_height" if entity.dxftype() == "MTEXT" else "height", 0))
                    if height / denominator < (3.5 if field == "SCHEDULE_TITLE" else 2.5) - 1e-6:
                        issues.append(f"{label}: plotted title/note below minimum readable height")
        _record_check(checks, errors, name=f"{file_name}:{kind}:printed_source_cells",
                      passed=not issues, error=f"{file_name} {kind} source/readability failure: {issues[:8]}",
                      evidence={"source_rows": len(expected), "inspected_cells": sum(observed.values()),
                                "inspected_headers": sum(observed_headers.values()),
                                "sheet_ids": sorted(sheet_ids), "issues": issues})


def _verify_sanitary_references(
    *,
    document: Any,
    file_name: str,
    fixtures: Sequence[Mapping[str, Any]],
    routes: Sequence[Mapping[str, Any]],
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    """Compare printed references against the source model, not their own tags."""
    from app.services.generators.sanitary_annotation_layout import (
        fixture_display_name,
    )

    entities = [entity for layout in document.layouts for entity in layout]
    for rows, id_key, field, marker in (
        (fixtures, "fixture_id", "FIXTURE ID", "SANITARY_FIXTURE_CALLOUT"),
        (routes, "route_id", "PIPE ID", "SANITARY_ROUTE_CALLOUT"),
    ):
        expected = {
            str(row.get(id_key) or ""): (
                str(source.get("display_id") or "")
                if isinstance(source := row.get("source_ref"), Mapping) else ""
            )
            for row in rows
        }
        seen_schedule: set[str] = set()
        mismatches: list[str] = []
        for entity in entities:
            if entity.dxftype() not in {"TEXT", "MTEXT"}:
                continue
            data = _xdata_mapping(entity)
            is_schedule = data.get("schedule_field") == field
            if is_schedule and data.get("header") == "true" and not data.get(id_key):
                continue
            is_callout = marker in _xdata_markers(entity)
            if not is_schedule and not is_callout:
                continue
            # A fixture callout has a readable name and a secondary schedule
            # reference. Only the latter belongs in exact ID parity; names are
            # independently compared with the source fixture type below.
            if is_callout and data.get("callout_label_role") != "reference":
                continue
            source_id = data.get(id_key, "")
            if is_schedule:
                seen_schedule.add(source_id)
            text = entity.plain_text() if entity.dxftype() == "MTEXT" else str(entity.dxf.text)
            if not expected.get(source_id) or (
                text != expected[source_id] or data.get("display_id") != expected[source_id]
            ):
                mismatches.append(str(entity.dxf.handle))
        _record_check(
            checks, errors,
            name=f"{file_name}:{id_key}:human_reference_parity",
            passed=(
                bool(expected) and all(expected.values())
                and len(set(expected.values())) == len(expected)
                and seen_schedule == set(expected) and not mismatches
            ),
            error=f"{file_name} {id_key} printed reference differs from its source model or schedule: {mismatches[:8]}",
            evidence={"expected_count": len(expected), "schedule_count": len(seen_schedule), "bad_handles": mismatches[:8]},
        )
    expected_fixture_names = {
        str(row.get("fixture_id") or ""): fixture_display_name(
            str(row.get("fixture_type") or "")
        )
        for row in fixtures
        if row.get("fixture_id") and row.get("fixture_type")
    }
    seen_fixture_names: set[str] = set()
    name_mismatches: list[str] = []
    for entity in entities:
        if entity.dxftype() not in {"TEXT", "MTEXT"}:
            continue
        if "SANITARY_FIXTURE_CALLOUT" not in _xdata_markers(entity):
            continue
        data = _xdata_mapping(entity)
        if data.get("callout_label_role") != "name":
            continue
        fixture_id = data.get("fixture_id", "")
        text = entity.plain_text() if entity.dxftype() == "MTEXT" else str(entity.dxf.text)
        expected_name = expected_fixture_names.get(fixture_id)
        if (
            not expected_name
            or text != expected_name
            or data.get("visible_name") != expected_name
        ):
            name_mismatches.append(str(entity.dxf.handle))
            continue
        seen_fixture_names.add(fixture_id)
    _record_check(
        checks,
        errors,
        name=f"{file_name}:fixture_id:human_name_parity",
        passed=(
            bool(expected_fixture_names)
            and seen_fixture_names == set(expected_fixture_names)
            and not name_mismatches
        ),
        error=(
            f"{file_name} fixture name differs from its source fixture type or "
            f"is missing: {name_mismatches[:8]}"
        ),
        evidence={
            "expected_count": len(expected_fixture_names),
            "name_count": len(seen_fixture_names),
            "bad_handles": name_mismatches[:8],
        },
    )
    fixture_types = {
        (str(row["room_id"]), str(row["fixture_type"]))
        for row in fixtures if row.get("room_id") and row.get("fixture_type")
    }
    decorative = [
        str(entity.dxf.handle) for entity in entities
        if (data := _xdata_mapping(entity)).get("source_layer") == "A-FIXT"
        and data.get("quantity_source") == "false"
        and (data.get("room_id", ""), data.get("presentation_fixture_type", "")) in fixture_types
    ]
    _record_check(
        checks, errors,
        name=f"{file_name}:no_duplicate_decorative_fixtures",
        passed=not decorative,
        error=f"{file_name} decorative fixture geometry duplicates source-backed sanitary types: {decorative[:8]}",
        evidence={"bad_handles": decorative[:8]},
    )


def _annotation_ink_hidden(document: Any, entity: Any) -> bool:
    if entity.dxf.layer not in document.layers:
        return True
    layer = document.layers.get(entity.dxf.layer)
    color = entity.dxf.get("true_color", layer.dxf.get("true_color")
                           if entity.dxf.get("color", 256) == 256 else None)
    return bool(entity.dxf.get("invisible", 0) or layer.is_off() or layer.is_frozen()
                or not layer.dxf.plot or color == 0xFFFFFF or entity.transparency == 1.
                or not entity.dxf.hasattr("transparency") and layer.transparency == 1.)


def _verify_sanitary_room_context(
    *, document: Any, file_name: str, composition: Mapping[str, Any],
    contract: Mapping[str, Any], building_rotation_deg: float, tolerance_mm: float,
    checks: list[dict[str, Any]], errors: list[str],
) -> None:
    """Match complete rooms and the visible edges of partially cropped context."""
    from app.services.generators.cad_rendered_drafting_gate import _active_viewport, _plotted_model_entities
    floors = {int(row["floor_number"]): row for row in _rows(composition.get("floors"))}
    for sheet in _rows(contract.get("sheets")):
        if sheet.get("model_kind") not in {"sanitary_plan", "sanitary_plan_zone"}:
            continue
        sheet_id = str(sheet["sheet_id"])
        if sheet_id not in document.layouts.names():
            _record_check(checks, errors, name=f"{file_name}:sanitary_room_context:{sheet_id}",
                          passed=False, error=f"{file_name} {sheet_id} required sanitary layout is missing")
            continue
        source_rooms = {str(row["id"]): row for row in _rows(
            floors.get(int(sheet["floor_number"]), {}).get("rooms"))}
        whole_source_rooms = source_rooms
        source_issues = [identity for identity, row in source_rooms.items()
                         if len(_point_rows(row.get("boundary_vertices"))) < 3]
        clip = None
        if sheet.get("model_kind") == "sanitary_plan_zone":
            try:
                crop = tuple(float(value) for value in sheet.get("viewport_crop_bounds_mm", ()))
                valid_crop = (len(crop) == 4 and all(math.isfinite(value) for value in crop)
                              and crop[0] < crop[2] and crop[1] < crop[3]
                              and sheet.get("viewport_crop_mode") == "source_plan_zone"
                              and bool(sheet.get("viewport_crop_source_id")))
            except (TypeError, ValueError, OverflowError):
                valid_crop = False
            if not valid_crop:
                _record_check(checks, errors, name=f"{file_name}:sanitary_room_context:{sheet_id}",
                              passed=False, error=f"{sheet_id} SANITARY room crop authority is invalid")
                continue
            clip = shape_box(*crop)
            # Keep source-frame crop authority independent of the DXF entity inventory.
            source_rooms = {identity: row for identity, row in source_rooms.items()
                            if all(crop[0] <= x <= crop[2] and crop[1] <= y <= crop[3]
                                   for x, y in _point_rows(row.get("boundary_vertices")))}
        contextual_rooms = source_rooms
        if not source_rooms and clip is not None:
            contextual_rooms = {}
            for identity, row in whole_source_rooms.items():
                points = _point_rows(row.get("boundary_vertices"))
                if len(points) >= 3 and ShapeLine([*points, points[0]]).intersection(clip).length > 0:
                    contextual_rooms[identity] = row
        active_viewport = _active_viewport(document.layout(sheet_id))
        outlines: dict[str, list[Any]] = {}
        labels: dict[tuple[str, str], list[Any]] = {}
        for entity in document.modelspace().query("LWPOLYLINE"):
            data = _xdata_mapping(entity)
            if (data.get("cad_sheet_id") == sheet_id and "ROOM" in _xdata_markers(entity)
                    and entity.dxf.layer.startswith("A-ROOM")):
                outlines.setdefault(data.get("room_id", ""), []).append(entity)
        for entity in document.layout(sheet_id).query("TEXT MTEXT"):
            if "SANITARY_ROOM_CALLOUT" not in _xdata_markers(entity):
                continue
            data = _xdata_mapping(entity)
            labels.setdefault((data.get("room_id", ""), data.get("callout_label_role", "")), []).append(entity)
        issues = [f"{identity}/invalid_source_boundary" for identity in source_issues]
        if set(outlines) != set(contextual_rooms):
            issues.append(f"outline inventory missing={sorted(contextual_rooms.keys() - outlines.keys())} "
                          f"unexpected={sorted(outlines.keys() - contextual_rooms.keys())}")
        expected_labels = {(identity, role) for identity in source_rooms for role in ("name", "reference")}
        if set(labels) != expected_labels:
            issues.append(f"label inventory missing={sorted(expected_labels - labels.keys())} "
                          f"unexpected={sorted(labels.keys() - expected_labels)}")
        for identity, room in contextual_rooms.items():
            points = _point_rows(room.get("boundary_vertices"))
            expected_points = [_rotate_to_wcs(x, y, building_rotation_deg) for x, y in points]
            boundary_rows = outlines.get(identity, [])
            outline = boundary_rows[0] if len(boundary_rows) == 1 else None
            if outline is None or not outline.closed:
                issues.append(f"{identity}/missing_or_hidden_outline")
            else:
                actual_points = list(outline.get_points("xy"))
                if (len(actual_points) != len(expected_points)
                        or not all(any(math.dist(a, b) <= tolerance_mm for b in actual_points)
                                   for a in expected_points)):
                    issues.append(f"{identity}/source_outline_drift")
                elif identity in source_rooms:
                    if not _section_entity_is_plotted(document, outline):
                        issues.append(f"{identity}/missing_or_hidden_outline")
                elif clip is not None:
                    actual_local = [_rotate_to_wcs(x, y, -building_rotation_deg) for x, y in actual_points]
                    actual_edges = ShapeLine([*actual_local, actual_local[0]])
                    expected_edges = ShapeLine([*points, points[0]])
                    if actual_edges.hausdorff_distance(expected_edges) > tolerance_mm:
                        issues.append(f"{identity}/source_outline_drift")
                    if (not _plotted_model_entities(document, active_viewport, [outline])
                            or _annotation_ink_hidden(document, outline)
                            or actual_edges.intersection(clip).length <= 0):
                        issues.append(f"{identity}/missing_or_hidden_outline")
            if identity not in source_rooms:
                continue
            area = float(room.get("area_m2") or 0)
            if area <= 0 and points:
                area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in
                               zip(points, (*points[1:], points[0]), strict=True))) / 2_000_000
            for role, expected in (("name", str(room.get("name", ""))), ("reference", f"{area:.1f} m2")):
                rows = labels.get((identity, role), [])
                if (len(rows) != 1 or _annotation_ink_hidden(document, rows[0])
                        or " ".join(rows[0].plain_text().split()) != " ".join(expected.split())):
                    issues.append(f"{identity}/{role}/missing_hidden_or_source_drift")
        _record_check(checks, errors, name=f"{file_name}:sanitary_room_context:{sheet_id}",
                      passed=not issues, error=f"{sheet_id} SANITARY room context failed: {issues}",
                      evidence={"expected_room_ids": sorted(source_rooms),
                                "expected_outline_room_ids": sorted(contextual_rooms), "issues": issues})


def _verify_rcp_linked_overviews(
    *, document: Any, file_name: str, composition: Mapping[str, Any],
    contract: Mapping[str, Any], checks: list[dict[str, Any]], errors: list[str],
) -> None:
    from app.services.generators.electrical_symbol_registry import lighting_plan_device_kind
    from app.services.generators.cad_rendered_drafting_gate import (
        _active_viewport, _visible_viewport_entities, _rcp_device_annotation_errors, _entity_text,
    )

    sheets = _rows(contract.get("sheets"))
    known = {str(row["sheet_id"]): row for row in sheets}
    def full_floor_detail(sheet: Mapping[str, Any]) -> bool:
        policy = sheet.get("viewport_policy") or {}
        return (sheet.get("model_kind") == "lighting_rcp"
                and sheet.get("rcp_annotation_mode") == "full_detail"
                and all(key in sheet and sheet[key] is None for key in (
                    "viewport_crop_mode", "viewport_crop_source_id", "viewport_crop_bounds_mm"))
                and policy.get("oversize_fallback") == "full_floor_rcp_detail"
                and policy.get("preferred_scale") == 50
                and tuple(policy.get("allowed_scales") or ()) == (50,)
                and type(sheet.get("floor_number")) is int and sheet["floor_number"] > 0
                and expected_sheet_paper_contract(sheet) is not None)

    def readable_paper(entity: Any, paper_size: tuple[float, float]) -> bool:
        bounds = label_extents(entity)
        height = float(entity.dxf.char_height if entity.dxftype() == "MTEXT" else entity.dxf.height)
        return (not _annotation_ink_hidden(document, entity) and bounds.has_data and height >= 2.5
                and 0 <= bounds.extmin.x <= bounds.extmax.x <= paper_size[0]
                and 0 <= bounds.extmin.y <= bounds.extmax.y <= paper_size[1])

    for overview in sheets:
        if overview.get("model_kind") != "lighting_rcp" or overview.get("viewport_crop_mode"):
            continue
        floor = overview.get("floor_number")
        # A full-floor detail has no crop, but is not a second overview. Only a
        # declared same-floor overview may grant it that role.
        if full_floor_detail(overview) and any(
            row.get("rcp_annotation_mode") == "linked_overview"
            and row.get("model_kind") == "lighting_rcp"
            and row.get("floor_number") == floor
            and overview["sheet_id"] in (row.get("rcp_detail_sheet_ids") or [])
            for row in sheets
        ):
            continue
        rooms = {str(room["id"]): room for level in _rows(composition.get("floors"))
                 if level.get("floor_number") == floor for room in _rows(level.get("rooms"))}
        source = {str(row["id"]): row for row in _rows(composition.get("devices"))
                  if row.get("floor_number") == floor
                  and lighting_plan_device_kind(str(row.get("device_type"))) is not None}
        # The RCP recipe explicitly reserves a210mm drawing zone. The legacy
        # generic viewport constant is smaller and would falsely mandate
        # details for otherwise valid25/26-label full-name sheets.
        full_capacity = 2 * int((min(210., 297.-20.-60.-7.)-16.-32.-14.) // 11.)
        has_details = any((row.get("viewport_crop_mode") == "source_rcp_room" or full_floor_detail(row))
                          and row.get("floor_number") == floor
                          for row in sheets)
        if overview.get("rcp_annotation_mode") != "linked_overview" and len(rooms)+len(source) <= full_capacity and not has_details:
            continue
        sheet_id = str(overview["sheet_id"])
        issues = []
        paper_contract = expected_sheet_paper_contract(overview)
        paper_size = paper_contract[0] if paper_contract is not None else (0., 0.)
        if sheet_id not in document.layouts.names():
            issues.append("overview layout missing")
        else:
            layout = document.layout(sheet_id)
            viewport = _active_viewport(layout)
            overview_symbols = [] if viewport is None else [row for row in _visible_viewport_entities(document, viewport)
                if row.dxftype() == "CIRCLE" and _xdata_markers(row) & {"RCP_LIGHT", "RCP_SWITCH"}
                and not _annotation_ink_hidden(document, row)]
            actual_overview = [str(_xdata_mapping(row).get("device_id") or "") for row in overview_symbols]
            if any(_xdata_mapping(row).get("cad_sheet_id") != sheet_id for row in overview_symbols):
                issues.append("actual overview includes foreign RCP projection")
            if set(actual_overview) != set(source) or len(actual_overview) != len(source):
                issues.append("actual overview device inventory differs from source")
            actual_legends = {_xdata_mapping(row).get("legend_code"): _entity_text(row)
                              for row in layout if "RCP_OVERVIEW_LEGEND" in _xdata_markers(row)
                              and readable_paper(row, paper_size)}
            if actual_legends != {"L": "L - Lighting fixture", "SW": "SW - Switch"}:
                issues.append("missing/wrong plotted full-name legend")
            links = [str(_xdata_mapping(row).get("detail_sheet_id") or "") for row in layout
                     if "RCP_OVERVIEW_LINK" in _xdata_markers(row)
                     and readable_paper(row, paper_size)
                     and _entity_text(row) == f"Detail: {_xdata_mapping(row).get('detail_sheet_id')} (1:50)"]
            if sorted(links) != sorted(overview.get("rcp_detail_sheet_ids") or []):
                issues.append("plotted links differ from declared details")
        declared = overview.get("rcp_detail_sheet_ids") or []
        if not declared or len(set(declared)) != len(declared) or overview.get("rcp_annotation_mode") != "linked_overview":
            issues.append("dense source requires explicit unique linked details")
        covered = []
        detailed_rooms = []
        labels = {identity: str(row.get("label") or "") for identity, row in source.items()}
        for target in declared:
            detail = known.get(str(target), {})
            room_id = str(detail.get("viewport_crop_source_id") or "")
            if (detail.get("model_kind") != "lighting_rcp" or detail.get("floor_number") != floor
                    or detail.get("rcp_annotation_mode") != "full_detail"
                    or target not in document.layouts.names()):
                issues.append(f"{target}: invalid full-name source detail")
                continue
            whole_floor = full_floor_detail(detail)
            if not whole_floor and (detail.get("viewport_crop_mode") != "source_rcp_room" or room_id not in rooms):
                issues.append(f"{target}: invalid full-name source room/floor scope")
                continue
            if not whole_floor:
                detailed_rooms.append(room_id)
                points = _point_rows(rooms[room_id].get("boundary_vertices"))
                if not points:
                    issues.append(f"{target}: source room boundary missing")
                    continue
                expected_crop = (min(x for x, y in points)-400., min(y for x, y in points)-400.,
                                 max(x for x, y in points)+400., max(y for x, y in points)+400.)
                if tuple(detail.get("viewport_crop_bounds_mm") or ()) != expected_crop:
                    issues.append(f"{target}: crop differs from source room/context")
            viewport = _active_viewport(document.layout(str(target)))
            if viewport is None or not math.isclose(viewport.dxf.view_height/viewport.dxf.height, 50., abs_tol=1e-6):
                issues.append(f"{target}: actual detail scale is not1:50")
                continue
            visible = [row for row in _visible_viewport_entities(document, viewport)
                       if not _annotation_ink_hidden(document, row)]
            if whole_floor:
                actual_rooms = [str(_xdata_mapping(row).get("room_id") or "") for row in visible
                                if row.dxftype() == "LWPOLYLINE" and "RCP_ROOM" in _xdata_markers(row)]
                if set(actual_rooms) != set(rooms) or len(actual_rooms) != len(rooms):
                    issues.append(f"{target}: actual full-floor room inventory differs from source")
                detailed_rooms.extend(actual_rooms)
            symbols = [row for row in visible if row.dxftype() == "CIRCLE"
                       and _xdata_markers(row) & {"RCP_LIGHT", "RCP_SWITCH"}]
            actual = [str(_xdata_mapping(row).get("device_id") or "") for row in symbols]
            if any(_xdata_mapping(row).get("cad_sheet_id") != str(target) for row in symbols):
                issues.append(f"{target}: actual detail includes foreign RCP projection")
            required = set(source) if whole_floor else {
                identity for identity, row in source.items() if str(row.get("room_id")) == room_id}
            if set(actual) != required or len(actual) != len(required):
                issues.append(f"{target}: actual detail device inventory differs from source")
            covered.extend(actual)
            issues.extend(_rcp_device_annotation_errors(document, detail, labels))
        if (set(detailed_rooms) != set(rooms) or len(detailed_rooms) != len(rooms)
                or set(covered) != set(source) or len(covered) != len(source)):
            issues.append("missing/duplicate full-room/full-device enlarged coverage")
        _record_check(checks, errors, name=f"{file_name}:{sheet_id}:rcp_linked_overview_proof",
            passed=not issues, error=f"{sheet_id} linked RCP overview FAIL: {issues}",
            evidence={"required_device_ids": sorted(source), "full_name_device_ids": sorted(covered),
                      "detail_sheet_ids": declared, "failures": issues})


def _verify_rcp_room_annotations(
    *, document: Any, file_name: str, composition: Mapping[str, Any],
    contract: Mapping[str, Any], building_rotation_deg: float, tolerance_mm: float,
    checks: list[dict[str, Any]], errors: list[str],
    architecture: bool = False,
    power_plan: bool = False,
) -> None:
    """Inspect room ink independently; architecture shares the RCP rail contract."""

    plan_rooms = architecture or power_plan
    model_kind = "power_plan" if power_plan else "floor_plan" if architecture else "lighting_rcp"
    room_marker = "ROOM" if plan_rooms else "RCP_ROOM"
    callout_marker = "ARCH_ROOM_CALLOUT" if plan_rooms else "RCP_ROOM_CALLOUT"
    secondary_field = "area" if plan_rooms else "ceiling"
    proof_prefix = "power" if power_plan else "arch" if architecture else "rcp"
    floors = {int(row["floor_number"]): row for row in _rows(composition.get("floors"))}
    for sheet in _rows(contract.get("sheets")):
        if sheet.get("model_kind") != model_kind:
            continue
        sheet_id = str(sheet["sheet_id"])
        if sheet_id not in document.layouts.names():
            _record_check(checks, errors, name=f"{file_name}:{proof_prefix}_room_annotations:{sheet_id}",
                          passed=False, error=f"{file_name} {sheet_id} required {model_kind} layout is missing")
            continue
        layout = document.layout(sheet_id)
        viewports = [v for v in layout.query("VIEWPORT") if int(v.dxf.id) > 1]
        if len(viewports) != 1:
            _record_check(checks, errors, name=f"{file_name}:{proof_prefix}_room_annotations:{sheet_id}",
                          passed=False, error=f"{sheet_id} has no unique RCP viewport")
            continue
        viewport = viewports[0]
        if not all(math.isfinite(value) and value > 0 for value in (
            float(viewport.dxf.height), float(viewport.dxf.view_height),
        )):
            _record_check(checks, errors, name=f"{file_name}:{proof_prefix}_room_annotations:{sheet_id}",
                          passed=False, error=f"{sheet_id} has an invalid RCP viewport scale")
            continue
        matrix = viewport.get_transformation_matrix()
        scale = float(viewport.dxf.view_height) / float(viewport.dxf.height)
        source_rooms = {
            str(row["id"]): row for row in _rows(floors.get(int(sheet["floor_number"]), {}).get("rooms"))
            if len(_point_rows(row.get("boundary_vertices"))) >= 3
        }
        if not plan_rooms and sheet.get("viewport_crop_mode") == "source_rcp_room":
            identity = str(sheet.get("viewport_crop_source_id") or "")
            source_rooms = {key: room for key, room in source_rooms.items() if key == identity}
        context_rooms = source_rooms
        power_zone = power_plan and sheet.get("viewport_crop_mode") == "source_plan_zone"
        if power_zone:
            try:
                crop = tuple(float(value) for value in sheet.get("viewport_crop_bounds_mm", ()))
                valid_crop = (len(crop) == 4 and all(math.isfinite(value) for value in crop)
                              and crop[0] < crop[2] and crop[1] < crop[3]
                              and bool(sheet.get("viewport_crop_source_id")))
            except (TypeError, ValueError, OverflowError):
                valid_crop = False
            if not valid_crop:
                _record_check(checks, errors, name=f"{file_name}:power_room_crop_authority:{sheet_id}",
                              passed=False, error=f"{sheet_id} has invalid source room crop bounds")
                continue
            # Crop authority is in unrotated source millimetres, not paper bounds
            # or renderer-selected room IDs. Partial rooms have source boundary
            # context here, but their whole-room numerical labels stay in the overview.
            context_rooms = {identity: room for identity, room in source_rooms.items()
                             if (source_room_bounds := _bounds(_point_rows(room.get("boundary_vertices")))) is not None
                             and source_room_bounds["min_x"] <= crop[2] and source_room_bounds["max_x"] >= crop[0]
                             and source_room_bounds["min_y"] <= crop[3] and source_room_bounds["max_y"] >= crop[1]}
            source_rooms = {identity: room for identity, room in source_rooms.items()
                            if all(crop[0] <= x <= crop[2] and crop[1] <= y <= crop[3]
                                   for x, y in _point_rows(room.get("boundary_vertices")))}
        entities = [e for e in document.modelspace()
                    if _xdata_mapping(e).get("cad_sheet_id") == sheet_id
                    and room_marker in _xdata_markers(e)]
        entities.extend(e for e in layout if callout_marker in _xdata_markers(e))
        labels: dict[tuple[str, str], list[Any]] = {}
        boundaries: dict[str, list[Any]] = {}
        for entity in entities:
            data = _xdata_mapping(entity)
            room_id = data.get("room_id", "")
            if entity.dxftype() in {"TEXT", "MTEXT"}:
                labels.setdefault((room_id, data.get("room_label_field", "")), []).append(entity)
            elif (entity.dxftype() == "LWPOLYLINE" and callout_marker not in _xdata_markers(entity)
                  and (not plan_rooms or entity.dxf.layer == "A-ROOM"
                       or entity.dxf.layer.startswith("A-ROOM-"))):
                boundaries.setdefault(room_id, []).append(entity)
        bad_names: list[str] = []
        bad_geometry: list[str] = []
        bad_anchors: list[str] = []
        bad_readability: list[str] = []
        bad_collisions: list[str] = []
        for room_id, room in context_rooms.items():
            if room_id in source_rooms:
                continue
            expected = [_rotate_to_wcs(x, y, building_rotation_deg)
                        for x, y in _point_rows(room.get("boundary_vertices"))]
            outlines = boundaries.get(room_id, [])
            actual = list(outlines[0].get_points("xy")) if len(outlines) == 1 else []
            if (len(actual) != len(expected) or not outlines[0].closed
                    or _annotation_ink_hidden(document, outlines[0])
                    or outlines[0].dxf.layer in viewport.frozen_layers
                    or not all(any(math.dist(a, b) <= tolerance_mm for b in actual) for a in expected)):
                bad_geometry.append(room_id)
        expected_labels = {(room_id, field) for room_id in source_rooms for field in ("name", secondary_field)}
        from app.services.generators.cad_rendered_drafting_gate import _plotted_model_entities

        protected_bounds = [bbox.extents((part,)) for e in _plotted_model_entities(
                                document, viewport, tuple(document.modelspace()))
                            if plan_rooms and _xdata_mapping(e).get("cad_sheet_id") == sheet_id
                            and e.dxftype() not in {"TEXT", "MTEXT"}
                            and (e.dxf.layer.startswith(("A-FIXT", "A-DOOR"))
                                 or power_plan and e.dxftype() == "INSERT"
                                 and _xdata_mapping(e).get("device_id"))
                            for part in _plan_symbol_parts(e)]
        for room_id, room in source_rooms.items():
            name_rows = labels.get((room_id, "name"), [])
            if len(name_rows) != 1 or " ".join(name_rows[0].plain_text().split()) != " ".join(str(room.get("name", "")).split()):
                bad_names.append(room_id)
            if plan_rooms:
                source_points = _point_rows(room.get("boundary_vertices"))
                area = float(room.get("area_m2") or 0)
                if area <= 0:
                    area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in
                                   zip(source_points, (*source_points[1:], source_points[0]), strict=True))) / 2_000_000
                area_rows = labels.get((room_id, "area"), [])
                if len(area_rows) != 1 or area_rows[0].plain_text().strip() != f"{area:.1f} m2":
                    bad_names.append(f"{room_id}/area")
            expected_points = [_rotate_to_wcs(x, y, building_rotation_deg)
                               for x, y in _point_rows(room.get("boundary_vertices"))]
            outlines = boundaries.get(room_id, [])
            actual_points = list(outlines[0].get_points("xy")) if len(outlines) == 1 else []
            if (len(actual_points) != len(expected_points) or not outlines[0].closed
                or not all(any(math.dist(source, target) <= tolerance_mm for target in actual_points)
                           for source in expected_points)):
                bad_geometry.append(room_id)
            external = [e for e in entities if _xdata_mapping(e).get("room_id") == room_id
                        and callout_marker in _xdata_markers(e)]
            if external:
                leaders = [e for e in external if e.dxftype() == "LWPOLYLINE"]
                dots = [e for e in external if e.dxftype() == "CIRCLE"]
                if plan_rooms and any(_annotation_ink_hidden(document, e) for e in (*leaders, *dots)):
                    bad_anchors.append(f"{room_id}/not_plotted")
                paper_points = [matrix.transform((x, y, 0)) for x, y in expected_points]
                if len(leaders) != 1 or len(dots) != 1 or len(leaders[0]) < 2:
                    bad_anchors.append(room_id)
                else:
                    anchor = tuple(next(iter(leaders[0].get_points("xy"))))
                    point = (float(dots[0].dxf.center.x), float(dots[0].dxf.center.y))
                    edge_distance = math.inf
                    for a, b in zip(paper_points, (*paper_points[1:], paper_points[0]), strict=True):
                        dx, dy = b.x - a.x, b.y - a.y
                        length_squared = dx * dx + dy * dy
                        factor = max(0., min(1., ((anchor[0] - a.x) * dx + (anchor[1] - a.y) * dy) / length_squared)) if length_squared else 0.
                        edge_distance = min(edge_distance, math.dist(anchor, (a.x + factor * dx, a.y + factor * dy)))
                    if edge_distance > tolerance_mm / scale or math.dist(anchor, point) > tolerance_mm / scale:
                        bad_anchors.append(room_id)
                    if plan_rooms:
                        from app.services.generators.cad_rendered_drafting_gate import (
                            _paper_to_model, _segment_intersects_expanded_bounds,
                        )
                        vertices = list(leaders[0].get_points("xy"))
                        segments = [(_paper_to_model(viewport, a), _paper_to_model(viewport, b))
                                    for a, b in zip(vertices, vertices[1:], strict=False)]
                        if any(_segment_intersects_expanded_bounds(segment,
                               (bound.extmin.x, bound.extmin.y, bound.extmax.x, bound.extmax.y), 0.)
                               for segment in segments for bound in protected_bounds if bound.has_data):
                            bad_anchors.append(f"{room_id}/crosses_fixture_or_door")
                        landing = tuple(list(leaders[0].get_points("xy"))[-1])
                        text_bounds = [label_extents(e) for e in external if e.dxftype() in {"TEXT", "MTEXT"}]
                        if (not any(bound.has_data and
                                    math.hypot(max(bound.extmin.x - landing[0], 0, landing[0] - bound.extmax.x),
                                               max(bound.extmin.y - landing[1], 0, landing[1] - bound.extmax.y)) <= 4
                                    for bound in text_bounds) or leaders[0].closed):
                            bad_anchors.append(f"{room_id}/landing")
            for field in ("name", secondary_field):
                for label in labels.get((room_id, field), []):
                    paper = callout_marker in _xdata_markers(label)
                    height = float(label.dxf.char_height if label.dxftype() == "MTEXT" else label.dxf.height)
                    if not paper:
                        height /= scale
                    bounds = label_extents(label)
                    if plan_rooms:
                        hidden = _annotation_ink_hidden(document, label)
                        if not paper:
                            hidden = hidden or not _section_entity_is_plotted(document, label)
                        if hidden or paper and float(label.dxf.get("rotation", 0)) % 360 != 0:
                            bad_readability.append(f"{room_id}/{field}/not_plotted")
                    if not math.isfinite(height) or height + 1e-6 < (3.5 if field == "name" else 2.5) or not bounds.has_data:
                        bad_readability.append(str(label.dxf.handle))
                        continue
                    if paper:
                        left = float(viewport.dxf.center.x) - float(viewport.dxf.width) / 2
                        right = left + float(viewport.dxf.width)
                        bottom = float(viewport.dxf.center.y) - float(viewport.dxf.height) / 2
                        top = bottom + float(viewport.dxf.height)
                        rail = float(sheet.get("viewport_policy", {}).get("annotation_rail_width_mm", 0))
                        bands = {
                            "left": (left - rail, bottom, left - 1, top),
                            "right": (right + 1, bottom, right + rail, top),
                        }
                        if power_plan:
                            policy = sheet.get("viewport_policy", {})
                            if policy.get("local_source_annotation_banks") is True:
                                from app.services.generators.cad_rendered_drafting_gate import (
                                    _independent_power_bank_limits,
                                )
                                local = _independent_power_bank_limits(document, viewport)
                                if local is not None:
                                    bands.update(
                                        left=(left - rail, bottom, local[0] - 1, top),
                                        right=(local[1] + 1, bottom, right + rail, top),
                                    )
                            bands.update(
                                top=(left + 1, top + 1, right - 1,
                                     top + float(policy.get("top_annotation_band_height_mm", 0)) - 1),
                                bottom=(left + 1,
                                        bottom - float(policy.get("bottom_annotation_band_height_mm", 0)) + 1,
                                        right - 1, bottom - 1),
                            )
                        physical_sides = {side for side, (x0, y0, x1, y1) in bands.items()
                                          if x0 <= bounds.extmin.x <= bounds.extmax.x <= x1
                                          and y0 <= bounds.extmin.y <= bounds.extmax.y <= y1}
                        if (not physical_sides or power_plan
                                and _xdata_mapping(label).get("callout_side") not in physical_sides):
                            bad_readability.append(str(label.dxf.handle))
                    elif actual_points:
                        room_bounds = _bounds(actual_points)
                        assert room_bounds is not None
                        if not (room_bounds["min_x"] + scale <= bounds.extmin.x <= bounds.extmax.x <= room_bounds["max_x"] - scale
                                and room_bounds["min_y"] + scale <= bounds.extmin.y <= bounds.extmax.y <= room_bounds["max_y"] - scale):
                            bad_readability.append(str(label.dxf.handle))
        actual_labels = set(labels)
        inventory_ok = (bool(source_rooms) or power_zone) and actual_labels == expected_labels and all(len(rows) == 1 for rows in labels.values())
        label_bounds = [(label, label_extents(label)) for rows in labels.values() for label in rows]
        symbol_bounds = [bbox.extents((entity,)) for ref in document.modelspace()
                         if _xdata_mapping(ref).get("cad_sheet_id") == sheet_id
                         for entity in _plan_symbol_parts(ref)
                         if ((entity.dxftype() in {"CIRCLE", "INSERT"}
                               and _xdata_markers(entity) & {"RCP_LIGHT", "RCP_SWITCH"})
                              or ((architecture or power_plan) and entity.dxf.layer.startswith("A-DOOR")
                                  and entity.dxftype() in {"LINE", "LWPOLYLINE", "ARC"})
                              or (power_plan and entity.dxftype() == "INSERT"
                                  and _xdata_mapping(entity).get("device_id")))]
        for index, (label, bounds) in enumerate(label_bounds):
            paper = callout_marker in _xdata_markers(label)
            if not bounds.has_data:
                continue
            for other, other_bounds in label_bounds[index + 1:]:
                if (paper == (callout_marker in _xdata_markers(other)) and other_bounds.has_data
                        and min(bounds.extmax.x, other_bounds.extmax.x) > max(bounds.extmin.x, other_bounds.extmin.x)
                        and min(bounds.extmax.y, other_bounds.extmax.y) > max(bounds.extmin.y, other_bounds.extmin.y)):
                    bad_collisions.append(f"{label.dxf.handle}/{other.dxf.handle}")
            if not paper:
                expanded = label_extents(label)
                expanded.grow(scale)
                if any(symbol.has_data
                       and min(expanded.extmax.x, symbol.extmax.x) > max(expanded.extmin.x, symbol.extmin.x)
                       and min(expanded.extmax.y, symbol.extmax.y) > max(expanded.extmin.y, symbol.extmin.y)
                       for symbol in symbol_bounds):
                    bad_collisions.append(f"{label.dxf.handle}/device")
        for suffix, passed, evidence in (
            ("source_names", inventory_ok and not bad_names, {"bad_room_ids": bad_names, "expected_fields": len(expected_labels), "actual_fields": sum(map(len, labels.values()))}),
            ("source_outlines", set(boundaries) == set(context_rooms) and not bad_geometry,
             {"bad_room_ids": bad_geometry, "expected_context_room_ids": sorted(context_rooms),
              "actual_context_room_ids": sorted(boundaries)}),
            ("leader_targets", not bad_anchors, {"bad_room_ids": bad_anchors}),
            ("readable_bounds", not bad_readability, {"bad_handles": bad_readability}),
            ("label_clearance", not bad_collisions, {"bad_handles": bad_collisions}),
        ):
            _record_check(checks, errors, name=f"{file_name}:{proof_prefix}_room_{suffix}:{sheet_id}",
                          passed=passed, error=f"{sheet_id} {proof_prefix.upper()} room {suffix} failed: {evidence}", evidence=evidence)


def _verify_wcs_projection_contract(
    *,
    document: Any,
    file_name: str,
    contract: Mapping[str, Any],
    building_rotation_deg: float,
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    plan_kinds = {
        "floor_plan",
        "lighting_rcp",
        "power_plan",
        "sanitary_plan",
        "sanitary_plan_zone",
        "wet_room_detail",
        "site_plan",
        "roof_plan",
    }
    plan_sheet_ids = {
        str(row.get("sheet_id") or "")
        for row in contract.get("sheets", [])
        if isinstance(row, Mapping) and row.get("model_kind") in plan_kinds
    }
    if not plan_sheet_ids:
        return

    plan_entities = [
        entity
        for entity in document.modelspace()
        if _xdata_mapping(entity).get("cad_sheet_id") in plan_sheet_ids
    ]
    bad_handles: list[str] = []
    for entity in plan_entities:
        data = _xdata_mapping(entity)
        try:
            rotation_matches = abs(
                float(data.get("wcs_rotation_deg", "nan"))
                - building_rotation_deg
            ) <= 1e-9
        except ValueError:
            rotation_matches = False
        if not (
            data.get("coordinate_frame") == "WCS"
            and data.get("wcs_rotation_applied") == "true"
            and rotation_matches
        ):
            bad_handles.append(str(entity.dxf.handle))
    _record_check(
        checks,
        errors,
        name=f"{file_name}:plan_entities_registered_in_wcs",
        passed=bool(plan_entities) and not bad_handles,
        error=(
            f"{file_name} has plan entities without the declared WCS rotation: "
            f"{bad_handles[:8]}"
        ),
        evidence={
            "plan_sheet_ids": sorted(plan_sheet_ids),
            "entity_count": len(plan_entities),
            "building_rotation_deg": building_rotation_deg,
            "bad_handles": bad_handles[:8],
        },
    )

    bad_north: list[str] = []
    covered_sheets: set[str] = set()
    available_layouts = {
        layout.name for layout in document.layouts if layout.name != "Model"
    }
    for sheet_id in plan_sheet_ids:
        if sheet_id not in available_layouts:
            bad_north.append(f"{sheet_id}:missing_layout")
            continue
        layout = document.layout(sheet_id)
        viewports = [vp for vp in layout.query("VIEWPORT") if int(vp.dxf.id) > 1]
        stems = [entity for ref in layout if "WCS_NORTH" in _xdata_markers(ref)
                 for entity in _plan_symbol_parts(ref) if entity.dxftype() == "LINE"
                 and _xdata_mapping(entity).get("north_component") == "stem"]
        if len(stems) != 1 or len(viewports) != 1:
            bad_north.append(sheet_id)
            continue
        stem = stems[0]
        dx = float(stem.dxf.end.x - stem.dxf.start.x)
        dy = float(stem.dxf.end.y - stem.dxf.start.y)
        length = math.hypot(dx, dy)
        twist = math.radians(float(viewports[0].dxf.get("view_twist_angle", 0.0)))
        data = _xdata_mapping(stem)
        if (length > 0 and data.get("cad_sheet_id") == sheet_id
                and data.get("coordinate_frame") == "PAPER_SPACE"
                and abs(dx / length + math.sin(twist)) < 1e-6
                and abs(dy / length - math.cos(twist)) < 1e-6):
            covered_sheets.add(sheet_id)
        else:
            bad_north.append(str(stem.dxf.handle))
    bad_north.extend(str(entity.dxf.handle) for entity in plan_entities
                     if "WCS_NORTH" in _xdata_markers(entity))
    _record_check(
        checks,
        errors,
        name=f"{file_name}:true_north_is_positive_wcs_y",
        passed=covered_sheets == plan_sheet_ids and not bad_north,
        error=(
            f"{file_name} true-north markers do not cover every plan sheet or "
            f"do not point along +Y: missing={sorted(plan_sheet_ids - covered_sheets)}, "
            f"bad={bad_north[:8]}"
        ),
        evidence={
            "expected_sheets": sorted(plan_sheet_ids),
            "covered_sheets": sorted(covered_sheets),
            "bad_handles": bad_north[:8],
        },
    )


def _scale_denominator(value: Any) -> float | None:
    match = re.fullmatch(r"1:([0-9]+(?:\.[0-9]+)?)", str(value or "").strip())
    denominator = float(match.group(1)) if match else 0.0
    return denominator if math.isfinite(denominator) and denominator > 0.0 else None


def _verify_sheet_metrology(
    *,
    layout: Any,
    sheet: Mapping[str, Any],
    summary: Mapping[str, Any],
    title_scale: str,
    file_name: str,
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    """Measure delivered entities/settings independently of renderer transforms."""
    prefix = f"{file_name}:{sheet['sheet_id']}"
    viewports = [
        vp
        for vp in layout.query("VIEWPORT")
        if int(vp.dxf.id) > 1 and int(vp.dxf.status) > 0
    ]
    actual_denominator = None
    orthographic = False
    if len(viewports) == 1:
        viewport = viewports[0]
        paper_height = float(viewport.dxf.height)
        view_height = float(viewport.dxf.view_height)
        if paper_height > 0.0 and view_height > 0.0:
            actual_denominator = view_height / paper_height
        orthographic = not (int(viewport.dxf.get("flags", 0)) & 1) and tuple(
            viewport.dxf.view_direction_vector
        ) == (0.0, 0.0, 1.0)
    declared_denominator = _scale_denominator(summary.get("viewport_scale"))
    nts = sheet.get("scale") == "NTS"
    title_denominator = _scale_denominator(title_scale)
    policy = sheet.get("viewport_policy")
    allowed_scales = policy.get("allowed_scales", []) if isinstance(policy, Mapping) else []
    policy_ok = not allowed_scales or any(
        actual_denominator is not None
        and (allowed := _scale_denominator(f"1:{value}")) is not None
        and math.isclose(actual_denominator, allowed, rel_tol=1e-9, abs_tol=1e-6)
        for value in allowed_scales
    )
    scale_ok = (
        orthographic
        and policy_ok
        and actual_denominator is not None
        and declared_denominator is not None
        and math.isclose(
            actual_denominator, declared_denominator, rel_tol=1e-9, abs_tol=1e-6
        )
        and summary.get("display_scale") == title_scale
        and (
            title_scale == "NTS"
            if nts
            else title_denominator is not None
            and math.isclose(
                actual_denominator, title_denominator, rel_tol=1e-9, abs_tol=1e-6
            )
        )
    )
    _record_check(
        checks,
        errors,
        name=f"{prefix}:viewport_physical_scale",
        passed=scale_ok,
        error=f"{prefix} viewport physical scale differs from printed scale/source contract",
        evidence={
            "measured_denominator": actual_denominator,
            "declared_scale": summary.get("viewport_scale"),
            "title_scale": title_scale,
            "source_scale": sheet.get("scale"),
            "source_allowed_scales": allowed_scales,
            "orthographic": orthographic,
        },
    )

    numerator = float(layout.dxf.scale_numerator)
    denominator = float(layout.dxf.scale_denominator)
    standard = bool(int(layout.dxf.plot_layout_flags) & layout.USE_STANDARD_SCALE)
    standard_type = int(layout.dxf.standard_scale_type)
    effective_ratio = (
        STD_SCALES.get(standard_type) if standard else (numerator, denominator)
    )
    plot_ok = (
        int(layout.dxf.plot_paper_units) == 1
        and int(layout.dxf.plot_type) == 5
        and effective_ratio is not None
        and effective_ratio[0] > 0.0
        and effective_ratio[1] > 0.0
        and math.isclose(
            effective_ratio[0] / effective_ratio[1], 1.0, rel_tol=1e-9, abs_tol=1e-9
        )
    )
    _record_check(
        checks,
        errors,
        name=f"{prefix}:paper_plot_scale",
        passed=plot_ok,
        error=f"{prefix} paper plot must be millimeters, layout area and 1:1 (not scale-to-fit)",
        evidence={
            "numerator": numerator,
            "denominator": denominator,
            "uses_standard_scale": standard,
            "standard_scale_type": standard_type,
            "plot_paper_units": layout.dxf.plot_paper_units,
            "plot_type": layout.dxf.plot_type,
        },
    )

    bar_entities = list(layout.query('*[layer=="X-SCBAR"]'))
    segments = [entity for entity in bar_entities if entity.dxftype() == "LWPOLYLINE"]
    intervals = sorted(
        (
            min(float(p[0]) for p in segment.get_points("xy")),
            max(float(p[0]) for p in segment.get_points("xy")),
        )
        for segment in segments
        if len(segment)
    )
    expected_width = (
        SCALE_BAR_MODEL_LENGTH_M * 1000.0 / actual_denominator
        if actual_denominator is not None and math.isfinite(actual_denominator)
        else None
    )
    bar_labels = [entity for entity in bar_entities if entity.dxftype() in {"TEXT", "MTEXT"}]
    labels = " ".join(
        entity.plain_text() if entity.dxftype() == "MTEXT" else str(entity.dxf.text)
        for entity in bar_labels
    )
    ticks_aligned = scale_bar_ticks_aligned(segments, bar_labels) if not nts else None
    bar_ok = (
        not bar_entities
        if nts
        else (
            expected_width is not None
            and len(intervals) == len(segments) == SCALE_BAR_SEGMENTS
            and all(
                segment.closed
                and not any(float(p[2]) for p in segment.get_points("xyb"))
                for segment in segments
            )
            and all(
                math.isclose(
                    right - left,
                    expected_width / SCALE_BAR_SEGMENTS,
                    rel_tol=1e-9,
                    abs_tol=1e-6,
                )
                for left, right in intervals
            )
            and all(
                math.isclose(
                    intervals[i][1], intervals[i + 1][0], abs_tol=1e-6, rel_tol=0.0
                )
                for i in range(len(intervals) - 1)
            )
            and f"{int(SCALE_BAR_MODEL_LENGTH_M)} m" in labels
            and ticks_aligned is True
            and re.findall(r"SCALE\s+(1:[0-9]+(?:\.[0-9]+)?)", labels) == [title_scale]
        )
    )
    _record_check(
        checks,
        errors,
        name=f"{prefix}:scale_bar_metrology",
        passed=bar_ok,
        error=f"{prefix} scale bar geometry/label differs from actual viewport scale (or appears on NTS)",
        evidence={
            "segment_intervals_mm": intervals,
            "ticks_aligned": ticks_aligned,
            "expected_width_mm": expected_width,
            "labels": labels,
            "nts": nts,
        },
    )


def _verify_sheet_contracts(
    *,
    document: Any,
    file_name: str,
    discipline: str,
    contract: Mapping[str, Any],
    sheet_summaries: Sequence[Mapping[str, Any]],
    lineage: Mapping[str, str],
    drawing_model_hash: str,
    composition: Mapping[str, Any],
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    sheet_rows = [row for row in contract.get("sheets", []) if isinstance(row, Mapping)]
    expected_layouts = {str(row.get("sheet_id") or "") for row in sheet_rows}
    paper_layouts = [layout for layout in document.layouts if layout.name != "Model"]
    actual_layouts = {layout.name for layout in paper_layouts}
    _record_check(
        checks,
        errors,
        name=f"{file_name}:exact_layout_set",
        passed=actual_layouts == expected_layouts,
        error=(
            f"{file_name} layout mismatch: expected {sorted(expected_layouts)}, "
            f"got {sorted(actual_layouts)}"
        ),
        evidence={
            "expected": sorted(expected_layouts),
            "actual": sorted(actual_layouts),
        },
    )
    expected_block_records = [
        "*Paper_Space",
        *[
            f"*Paper_Space{index}"
            for index in range(len(paper_layouts) - 1)
        ],
    ]
    actual_block_records = [layout.block_record_name for layout in paper_layouts]
    _record_check(
        checks,
        errors,
        name=f"{file_name}:sequential_paper_space_block_records",
        passed=actual_block_records == expected_block_records,
        error=(
            f"{file_name} paper-space block records are not sequential in tab order: "
            f"expected {expected_block_records}, got {actual_block_records}"
        ),
        evidence={
            "expected": expected_block_records,
            "actual": actual_block_records,
        },
    )

    all_sheet_layers = {
        str(entity.dxf.get("layer", ""))
        for entity in document.modelspace()
        if _xdata_mapping(entity).get("cad_sheet_id")
    }

    def coordination_context_layers(sheet: Mapping[str, Any]) -> set[str]:
        """Return the source-backed architectural context visible to E plans.

        Lighting and power layouts share the same level's architectural
        coordination context. An AutoCAD AUDIT can correctly remove a
        duplicate DIMENSION imported by the second electrical view, while the
        valid F<n> dimension remains in the first view. That must not make the
        second viewport freeze its own level's architecture context or turn a
        valid edited DWG into a false truth failure.
        """

        if discipline != "electrical":
            return set()
        floor_number = sheet.get("floor_number")
        if not isinstance(floor_number, int) or isinstance(floor_number, bool):
            return set()
        suffix = f"-F{floor_number}"
        return {
            layer
            for layer in all_sheet_layers
            if layer.startswith("A-") and layer.endswith(suffix)
        }

    for sheet in sheet_rows:
        sheet_id = str(sheet.get("sheet_id") or "")
        if sheet_id not in actual_layouts:
            continue
        layout = document.layout(sheet_id)
        plot_style = str(layout.dxf.get("current_style_sheet", ""))
        plot_device = str(layout.dxf.get("plot_configuration_file", ""))
        plot_media = str(layout.dxf.get("paper_size", ""))
        plot_flags = int(layout.dxf.get("plot_layout_flags", 0))
        expected_paper = expected_sheet_paper_contract(sheet)
        plot_contract_ok = (
            plot_style.casefold() == "scaffold-mono.ctb"
            and plot_device.casefold() == "autocad pdf (high quality print).pc3"
            and expected_paper is not None
            and plot_media == expected_paper[1]
            and all(math.isclose(actual, expected, abs_tol=1e-6, rel_tol=0.)
                    for actual, expected in zip(
                        (float(layout.dxf.paper_width), float(layout.dxf.paper_height)),
                        expected_paper[0], strict=True))
            and bool(plot_flags & layout.PLOT_PLOTSTYLES)
        )
        _record_check(
            checks,
            errors,
            name=f"{file_name}:{sheet_id}:plot_style_contract",
            passed=plot_contract_ok,
            error=(
                f"{file_name} {sheet_id} is not bound to the packaged "
                "SCAFFOLD-MONO.ctb, AutoCAD PDF (High Quality Print).pc3 and "
                f"sheet-specific standard paper plot contract: {expected_paper}"
            ),
            evidence={
                "plot_style": plot_style,
                "plot_device": plot_device,
                "plot_media": plot_media,
                "expected_paper_contract": expected_paper,
                "plot_layout_flags": plot_flags,
            },
        )
        viewports = list(layout.query("VIEWPORT"))
        main_viewports = [
            viewport
            for viewport in viewports
            if int(viewport.dxf.get("id", 0)) == 1
            and int(viewport.dxf.get("status", 0)) == 1
            and str(viewport.dxf.get("layer", "")) == "0"
        ]
        custom_viewports = [
            viewport
            for viewport in viewports
            if int(viewport.dxf.get("id", 0)) > 1
            and int(viewport.dxf.get("status", 0)) > 0
        ]
        _record_check(
            checks,
            errors,
            name=f"{file_name}:{sheet_id}:main_paper_space_viewport",
            passed=len(main_viewports) == 1,
            error=(
                f"{file_name} {sheet_id} must have exactly one main paper-space "
                "viewport with ID 1, status 1, and layer 0"
            ),
            evidence={"main_viewports": len(main_viewports)},
        )
        custom_viewport_ok = (
            len(custom_viewports) == 1
            and str(custom_viewports[0].dxf.get("layer", "")) == "X-VPORT"
        )
        _record_check(
            checks,
            errors,
            name=f"{file_name}:{sheet_id}:single_active_custom_viewport",
            passed=custom_viewport_ok,
            error=(
                f"{file_name} {sheet_id} must have exactly one active custom "
                "viewport on X-VPORT"
            ),
            evidence={"custom_viewports": len(custom_viewports)},
        )
        sheet_layers = {
            str(entity.dxf.get("layer", ""))
            for entity in document.modelspace()
            if _xdata_mapping(entity).get("cad_sheet_id") == sheet_id
        }
        visible_context_layers = coordination_context_layers(sheet)
        if len(custom_viewports) == 1:
            frozen = {str(value) for value in custom_viewports[0].frozen_layers}
            expected_frozen = all_sheet_layers - (
                sheet_layers | visible_context_layers
            )
            frozen_ok = expected_frozen <= frozen
        else:
            frozen = set()
            expected_frozen = all_sheet_layers - (
                sheet_layers | visible_context_layers
            )
            frozen_ok = False
        _record_check(
            checks,
            errors,
            name=f"{file_name}:{sheet_id}:viewport_layer_isolation",
            passed=frozen_ok,
            error=f"{file_name} {sheet_id} viewport does not freeze unrelated sheet layers",
            evidence={
                "required_frozen_count": len(expected_frozen),
                "actual_frozen_count": len(frozen),
                "visible_coordination_context_layers": sorted(
                    visible_context_layers
                ),
            },
        )

        sheet_entities = [
            part
            for entity in document.modelspace()
            if bool(getattr(entity, "is_alive", True))
            and _xdata_mapping(entity).get("cad_sheet_id") == sheet_id
            for part in _plan_symbol_parts(entity)
        ]
        extents = bbox.extents(sheet_entities, fast=True)
        crop_mode = str(sheet.get("viewport_crop_mode") or "")
        crop_evidence: dict[str, Any] = {"contract_mode": crop_mode or None}
        crop_contract_ok = crop_mode in {
            "",
            "source_wet_room",
            "source_plan_zone",
            "source_rcp_room",
        }
        if len(custom_viewports) == 1 and extents.has_data:
            viewport = custom_viewports[0]
            center = viewport.dxf.view_center_point
            view_height = float(viewport.dxf.view_height)
            paper_height = max(float(viewport.dxf.height), 1.0)
            view_width = view_height * float(viewport.dxf.width) / paper_height
            entity_bounds = (
                float(extents.extmin.x),
                float(extents.extmin.y),
                float(extents.extmax.x),
                float(extents.extmax.y),
            )
            twist_radians = math.radians(float(viewport.dxf.get("view_twist_angle", 0.0)))
            target = viewport.dxf.view_target_point
            cosine = math.cos(twist_radians)
            sine = math.sin(twist_radians)

            def project_bounds(
                bounds: tuple[float, float, float, float],
                origin_xy: tuple[float, float] = (float(target.x), float(target.y)),
                view_center: tuple[float, float] = (float(center.x), float(center.y)),
                rotation: tuple[float, float] = (cosine, sine),
            ) -> tuple[float, float, float, float]:
                projected = tuple(
                    (
                        (x - origin_xy[0]) * rotation[0]
                        - (y - origin_xy[1]) * rotation[1] - view_center[0],
                        (x - origin_xy[0]) * rotation[1]
                        + (y - origin_xy[1]) * rotation[0] - view_center[1],
                    )
                    for x, y in (
                        (bounds[0], bounds[1]),
                        (bounds[0], bounds[3]),
                        (bounds[2], bounds[1]),
                        (bounds[2], bounds[3]),
                    )
                )
                return (
                    min(point[0] for point in projected),
                    min(point[1] for point in projected),
                    max(point[0] for point in projected),
                    max(point[1] for point in projected),
                )

            viewport_bounds = (
                -view_width / 2.0,
                -view_height / 2.0,
                view_width / 2.0,
                view_height / 2.0,
            )
            coverage_tolerance_mm = 1.0
            def bounds_covered(
                projected_bounds: tuple[float, float, float, float],
                viewport: tuple[float, float, float, float] = viewport_bounds,
                tolerance: float = coverage_tolerance_mm,
            ) -> bool:
                return (
                    viewport[0] <= projected_bounds[0] + tolerance
                    and viewport[1] <= projected_bounds[1] + tolerance
                    and viewport[2] >= projected_bounds[2] - tolerance
                    and viewport[3] >= projected_bounds[3] - tolerance
                )

            projected_entity_bounds = project_bounds(entity_bounds)
            full_viewport_coverage = bounds_covered(projected_entity_bounds)
            if crop_mode in {"source_wet_room", "source_plan_zone", "source_rcp_room"}:
                viewport_data = _xdata_mapping(viewport)
                raw_crop_bounds = str(viewport_data.get("viewport_crop_bounds_mm") or "")
                try:
                    crop_bounds_values = tuple(
                        float(value) for value in raw_crop_bounds.split(",")
                    )
                except ValueError:
                    crop_bounds_values = ()
                crop_source_id = str(
                    viewport_data.get("viewport_crop_source_id") or ""
                )
                expected_source_kind = (
                    "room_boundary"
                    if crop_mode in {"source_wet_room", "source_rcp_room"}
                    else "plan_zone"
                )
                crop_metadata_ok = (
                    crop_contract_ok
                    and viewport_data.get("viewport_crop_mode") == crop_mode
                    and viewport_data.get("viewport_crop_source_kind")
                    == expected_source_kind
                    and bool(crop_source_id)
                    and crop_source_id == sheet.get("viewport_crop_source_id")
                    and len(crop_bounds_values) == 4
                    and crop_bounds_values[0] < crop_bounds_values[2]
                    and crop_bounds_values[1] < crop_bounds_values[3]
                )
                crop_bounds = (
                    crop_bounds_values[0],
                    crop_bounds_values[1],
                    crop_bounds_values[2],
                    crop_bounds_values[3],
                ) if crop_metadata_ok else None
                projected_crop_bounds = (
                    project_bounds(crop_bounds) if crop_bounds is not None else None
                )
                crop_is_visible = (
                    bounds_covered(projected_crop_bounds)
                    if projected_crop_bounds is not None
                    else False
                )
                source_room_boundaries = [
                    entity
                    for entity in sheet_entities
                    if entity.dxftype() == "LWPOLYLINE"
                    and (_xdata_mapping(entity).get("source_layer") == "A-ROOM"
                         or crop_mode == "source_rcp_room" and "RCP_ROOM" in _xdata_markers(entity))
                    and (
                        crop_mode == "source_plan_zone"
                        or _xdata_mapping(entity).get("room_id") == crop_source_id
                    )
                ]
                source_fixtures = [
                    entity
                    for entity in sheet_entities
                    if _xdata_mapping(entity).get("fixture_id")
                    and (
                        crop_mode == "source_plan_zone"
                        or _xdata_mapping(entity).get("room_id") == crop_source_id
                    )
                    and str(entity.dxf.get("layer", "")).startswith("P-FIXT")
                ]
                contained_entities = [
                    entity
                    for entity in sheet_entities
                    if crop_bounds is not None
                    and (candidate_extents := bbox.extents((entity,), fast=True)).has_data
                    and float(candidate_extents.extmin.x)
                    >= crop_bounds[0] - coverage_tolerance_mm
                    and float(candidate_extents.extmin.y)
                    >= crop_bounds[1] - coverage_tolerance_mm
                    and float(candidate_extents.extmax.x)
                    <= crop_bounds[2] + coverage_tolerance_mm
                    and float(candidate_extents.extmax.y)
                    <= crop_bounds[3] + coverage_tolerance_mm
                ]
                contract_source_bounds = sheet.get("viewport_crop_bounds_mm")
                raw_source_bounds = str(
                    viewport_data.get("viewport_crop_source_bounds_mm") or ""
                )
                try:
                    source_bounds_values = tuple(
                        float(value) for value in raw_source_bounds.split(",")
                    )
                except ValueError:
                    source_bounds_values = ()
                source_bounds_ok = crop_mode == "source_wet_room" or (
                    isinstance(contract_source_bounds, (list, tuple))
                    and len(contract_source_bounds) == 4
                    and len(source_bounds_values) == 4
                    and all(
                        abs(float(expected) - actual) <= coverage_tolerance_mm
                        for expected, actual in zip(
                            contract_source_bounds,
                            source_bounds_values,
                            strict=True,
                        )
                    )
                )
                crop_evidence.update(
                    {
                        "viewport_mode": viewport_data.get("viewport_crop_mode"),
                        "source_kind": viewport_data.get("viewport_crop_source_kind"),
                        "source_id": crop_source_id,
                        "bounds_mm": crop_bounds,
                        "projected_bounds": projected_crop_bounds,
                        "crop_is_visible": crop_is_visible,
                        "source_room_boundary_count": len(source_room_boundaries),
                        "source_fixture_count": len(source_fixtures),
                        "fully_contained_entity_count": len(contained_entities),
                        "contract_source_bounds_mm": contract_source_bounds,
                        "xdata_source_bounds_mm": source_bounds_values,
                        "source_bounds_match": source_bounds_ok,
                        "full_viewport_coverage": full_viewport_coverage,
                    }
                )
                viewport_covers_entities = (
                    crop_metadata_ok
                    and crop_is_visible
                    and bool(source_room_boundaries)
                    and bool(contained_entities)
                    and source_bounds_ok
                    and (
                        crop_mode in {"source_plan_zone", "source_rcp_room"}
                        or bool(source_fixtures)
                    )
                )
            else:
                viewport_covers_entities = full_viewport_coverage and crop_contract_ok
        else:
            viewport_bounds = None
            entity_bounds = None
            projected_entity_bounds = None
            twist_radians = 0.0
            coverage_tolerance_mm = 1.0
            viewport_covers_entities = False
            crop_evidence["reason"] = "missing_custom_viewport_or_sheet_geometry"
        if crop_mode:
            _record_check(
                checks,
                errors,
                name=f"{file_name}:{sheet_id}:source_proven_detail_crop",
                passed=viewport_covers_entities,
                error=(
                    f"{file_name} {sheet_id} crop is not visible or does not "
                    "match its source-backed room/plan-zone contract"
                ),
                evidence=crop_evidence,
            )
        _record_check(
            checks,
            errors,
            name=f"{file_name}:{sheet_id}:viewport_covers_sheet_geometry",
            passed=viewport_covers_entities,
            error=(
                f"{file_name} {sheet_id} custom viewport does not cover all "
                "source-linked sheet geometry"
            ),
            evidence={
                "viewport_bounds": viewport_bounds,
                "entity_bounds": entity_bounds,
                "projected_entity_bounds": projected_entity_bounds,
                "view_twist_deg": round(math.degrees(twist_radians), 6),
                "tolerance_mm": 1.0,
                "crop": crop_evidence,
            },
        )

        title_blocks = list(layout.query('INSERT[name=="SCAFFOLD-TITLEBLOCK"]'))
        title_attributes = (
            {str(attribute.dxf.tag): str(attribute.dxf.text) for attribute in title_blocks[0].attribs}
            if len(title_blocks) == 1
            else {}
        )
        title_xdata = _xdata_mapping(title_blocks[0]) if len(title_blocks) == 1 else {}
        summaries = [row for row in sheet_summaries if row.get("sheet_id") == sheet_id]
        _verify_sheet_metrology(
            layout=layout, sheet=sheet, summary=summaries[0] if len(summaries) == 1 else {},
            title_scale=title_attributes.get("SCALE", ""), file_name=file_name,
            checks=checks, errors=errors,
        )
        title_ok = (
            len(title_blocks) == 1
            and _REQUIRED_TITLEBLOCK_ATTRIBUTES <= set(title_attributes)
            and title_attributes.get("SHEET_NUMBER") == str(sheet.get("sheet_number") or "")
            and title_attributes.get("DRAWING_TITLE") == str(sheet.get("drawing_title") or "")
            and title_attributes.get("DESIGN_RUN_ID") == "TRACE: SEE MANIFEST"
            and title_attributes.get("EXPORT_ID") == "TRACE: SEE MANIFEST"
            and title_xdata.get("design_run_id") == lineage.get("design_run_id")
            and title_xdata.get("export_id") == lineage.get("export_id")
        )
        _record_check(
            checks,
            errors,
            name=f"{file_name}:{sheet_id}:titleblock_exact_fields",
            passed=title_ok,
            error=f"{file_name} {sheet_id} title block is missing or has incorrect human/machine identity fields",
            evidence={
                "attribute_tags": sorted(title_attributes),
                "title_xdata_keys": sorted(title_xdata),
            },
        )

        visible_identity_values = _visible_layout_identity_values(layout)
        visible_machine_identifiers = sorted(
            {
                match.group(0)
                for value in visible_identity_values
                for pattern in (_VISIBLE_UUID_PATTERN, _VISIBLE_DIGEST_PATTERN)
                for match in pattern.finditer(value)
            }
        )
        _record_check(
            checks,
            errors,
            name=f"{file_name}:{sheet_id}:no_visible_machine_lineage",
            passed=not visible_machine_identifiers,
            error=(
                f"{file_name} {sheet_id} exposes raw UUID/hash lineage in "
                "paper space; use the manifest/XDATA and human drafting IDs instead"
            ),
            evidence={"visible_machine_identifiers": visible_machine_identifiers},
        )

        contract_annotations = [
            entity
            for entity in layout
            if "CAD_SHEET_CONTRACT" in _xdata_markers(entity)
            and _xdata_mapping(entity).get("cad_sheet_id") == sheet_id
        ]
        contract_xdata = (
            _xdata_mapping(contract_annotations[0]) if contract_annotations else {}
        )
        contract_ok = (
            bool(contract_annotations)
            and _REQUIRED_CONTRACT_XDATA <= set(contract_xdata)
            and contract_xdata.get("discipline") == discipline
            and contract_xdata.get("drawing_model_hash") == drawing_model_hash
            and all(contract_xdata.get(key) == value for key, value in lineage.items())
        )
        _record_check(
            checks,
            errors,
            name=f"{file_name}:{sheet_id}:sheet_contract_lineage",
            passed=contract_ok,
            error=f"{file_name} {sheet_id} sheet contract lineage is incomplete or incorrect",
            evidence={"xdata_keys": sorted(contract_xdata)},
        )
        visible_text = "\n".join(_layout_text(layout)).upper()
        gaps = sheet.get("gap_codes") or []
        if discipline == "sanitary":
            # Recompute the obligations of each fixture from the frozen model;
            # a producer's empty gap list or verified label is not the source.
            fixtures = _rows(composition.get("fixtures"))
            floor_number = sheet.get("floor_number")
            selected = [row for row in fixtures if floor_number is None or row.get("floor_number") == floor_number]
            detail = sheet.get("model_kind") == "wet_room_detail"
            if detail:
                selected = [row for row in selected if str(row.get("room_id") or "") == sheet.get("viewport_crop_source_id")]
            points = installation_points(composition, str(lineage.get("design_run_id")))
            shown = {str(row.get("fixture_id") or row.get("id") or "") for row in selected}
            on_sheet = [point for point in points if point.fixture_id in shown]
            required = {code for code in INSTALLATION_CODES if pending(on_sheet, code)}
            missing = required - set(gaps)
            ledger = _rows(contract.get("gaps"))
            ledger_missing = {code for code in required if sum(
                row.get("code") == code and row.get("blocks_final") is True
                and row.get("severity") == "blocking" and row.get("discipline") == "sanitary"
                for row in ledger) != 1}
            # A row without a fixture list claims every fixture. That is true only while none has evidence.
            wrong_fixtures = {str(row.get("code")) for row in ledger if row.get("code") in INSTALLATION_CODES
                              and (row["fixtures"] != gap_fixtures(points, str(row["code"])) if "fixtures" in row
                                   else len(pending(points, str(row["code"]))) != len(points))}
            _record_check(checks, errors,
                name=f"{file_name}:{sheet_id}:fixture_installation_disclosure",
                passed=(not missing and not ledger_missing and not wrong_fixtures and (not detail or bool(selected))
                        and (not selected or (sheet.get("source_status") == "needs_engineer_input"
                             and contract.get("final_status") == "NEEDS_ENGINEER_INPUT"))),
                error=f"{file_name} {sheet_id} omits unresolved physical fixture installation source obligations",
                evidence={"fixture_ids": sorted(str(row.get("fixture_id") or row.get("id")) for row in selected),
                          "missing_gap_codes": sorted(missing), "missing_blocking_ledger_codes": sorted(ledger_missing),
                          "wrong_ledger_fixture_codes": sorted(wrong_fixtures),
                          "file_status": contract.get("final_status"), "sheet_status": sheet.get("source_status"),
                          "physical_installation_proven": False,
                          "scope": "source_inventory_not_manufactured_installation_approval"})
        expected_gap_note = (
            f"GAPS: {len(gaps)} - SEE ASSUMPTIONS PDF" if len(gaps) > 1
            else "GAPS: " + (str(gaps[0]).replace("_", " ") if gaps else "NONE DECLARED")
        )
        _record_check(
            checks, errors,
            name=f"{file_name}:{sheet_id}:visible_source_gaps",
            passed=(
                expected_gap_note in visible_text
                and (not gaps or "GAPS: NONE DECLARED" not in visible_text)
            ),
            error=f"{file_name} {sheet_id} visible gap note contradicts its source contract",
            evidence={"expected_gap_note": expected_gap_note},
        )
        _record_check(
            checks,
            errors,
            name=f"{file_name}:{sheet_id}:not_for_construction",
            passed="NOT FOR CONSTRUCTION" in visible_text,
            error=f"{file_name} {sheet_id} does not visibly state NOT FOR CONSTRUCTION",
        )


def verify_cad_package_truth(package_bytes: bytes) -> dict[str, Any]:
    """Recheck actual downloaded members; stored generator verdicts are not proof."""
    with zipfile.ZipFile(io.BytesIO(package_bytes)) as archive:
        names = [item.orig_filename.casefold() for item in archive.infolist()]
        if len(names) != len(set(names)):
            raise CadProofError("CAD_PACKAGE_DUPLICATE_MEMBER: original ZIP contains duplicate/case-colliding members")
        bundle = {name: archive.read(name) for name in archive.namelist()}
    manifest = _json_mapping(bundle, "manifest.json")
    report = build_discipline_cad_truth_report(manifest, bundle)
    return {**report, "package_sha256": hashlib.sha256(package_bytes).hexdigest(),
            "export_id": str(manifest.get("export_id") or ""),
            "design_run_id": str(manifest.get("design_run_id") or "")}


def verify_elevation_pdf_against_cad(pdf_bytes: bytes, package_bytes: bytes) -> dict[str, Any]:
    """Measure actual PDF contours against independently source-checked CAD.

    This verifies facade aperture/level/scale truth, not frame/material detail
    completeness. It never calls the projection or PDF rendering algorithm.
    """
    import pymupdf
    from app.services.generators.architectural_plan_geometry import (
        ELEVATION_WALL_HEAD_GRAY, ELEVATION_WALL_HEAD_LEGEND,
    )
    from app.services.generators.elevation_pdf_contour_proof import (
        MODEL_TOLERANCE_MM, Ring, is_elevation_cover, read_closed_pdf_contours, register_facade_contours,
    )
    from app.services.generators.roof_structure_model import (
        ELEVATION_AXIS_GRAY, ELEVATION_AXIS_LEGEND, ELEVATION_AXIS_MARKER,
    )

    cad = verify_cad_package_truth(package_bytes)
    checks: list[dict[str, Any]] = []
    errors: list[str] = []

    def check(name: str, passed: bool, detail: object) -> None:
        checks.append({"check": name, "pass": passed, "detail": detail})
        if not passed:
            errors.append(name)

    check("cad_source_truth", cad["verdict"] == "PASS", cad["errors"])
    storey_checks = [row for row in cad["checks"] if ":elevation_storey_projection:" in row["check"]]
    unresolved = sorted({gap for row in storey_checks for gap in row["evidence"].get("source_gaps", [])})
    check("storey_source_readiness", len(storey_checks) == 4 and not unresolved
          and all(row["pass"] for row in storey_checks),
          {"checked_facades": len(storey_checks), "unresolved_source_gaps": unresolved})
    with zipfile.ZipFile(io.BytesIO(package_bytes)) as archive:
        document = ezdxf.read(io.StringIO(archive.read("A-ARCH.dxf").decode("utf-8")))
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
        # The four line views come first. A material and opening view may follow for each of them.
        check("facade_page_inventory", len(pdf) in {4, 8}, {"actual": len(pdf), "expected": [4, 8]})
        audit = " ".join(str(value) for value in (pdf.metadata or {}).values())
        check("same_design_run", f"run-{cad['design_run_id']}" in audit, cad["design_run_id"])
        for index, direction in enumerate(("SOUTH", "NORTH", "WEST", "EAST")):
            prefix = f"A2:{direction}"
            if index >= len(pdf):
                check(f"{prefix}:geometry", False, "Page missing")
                continue
            page = pdf[index]
            text = page.get_text()
            entities = [entity for entity in document.modelspace()
                        if _xdata_mapping(entity).get("direction") == direction]
            titles: list[str] = []
            for entity in entities:
                if ("ELEVATION_TITLE" not in _xdata_markers(entity)
                        or entity.dxftype() not in {"TEXT", "MTEXT"}
                        or not isinstance(entity, (Text, MText))):
                    continue
                title = entity.dxf.text if isinstance(entity, Text) else entity.plain_text()
                if not isinstance(title, str):
                    check(f"{prefix}:title_type", False, {"handle": entity.dxf.handle})
                    continue
                titles.append(title)
            scales = {int(value) for value in re.findall(r"SCALE 1:(\d+)", text)}
            normalized_text = " ".join(text.split())
            check(f"{prefix}:title_scale", len(titles) == 1 and " ".join(titles[0].split()) in normalized_text
                  and len(scales) == 1, {"cad_titles": titles, "pdf_text": text})
            if len(scales) != 1:
                continue
            scale = next(iter(scales))
            check(f"{prefix}:scale_policy", scale in {50, 75, 100, 150, 200, 250, 500}, scale)
            grounds = [entity for entity in entities if "ELEVATION_GROUND" in _xdata_markers(entity)]
            if len(grounds) != 1:
                check(f"{prefix}:cad_datum", False, len(grounds))
                continue
            ground_x, ground_y = grounds[0].dxf.start.x, grounds[0].dxf.start.y
            expected: list[tuple[str, Ring]] = []
            tone_expected = []
            glazing_expected = []
            roof_expected = []
            member_axes = [row for row in entities if ELEVATION_AXIS_MARKER in _xdata_markers(row)]
            roof_coverings: list[Hatch] = []
            fascia_expected: list[tuple[tuple[float, float], tuple[float, float]]] = []
            slab_ids = set()
            wall_head_expected: list[Ring] = []
            for entity in entities:
                markers = _xdata_markers(entity)
                if "ELEVATION_ROOF_PROFILE" in markers and isinstance(entity, LWPolyline):
                    roof_expected.append([(float(x)-ground_x, float(y)-ground_y) for x, y in entity.get_points("xy")])
                if "ELEVATION_ROOF_COVERING" in markers and isinstance(entity, Hatch):
                    roof_coverings.append(entity)
                if "ELEVATION_FASCIA" in markers and isinstance(entity, LWPolyline):
                    points = [(float(x)-ground_x, float(y)-ground_y) for x, y in entity.get_points("xy")]
                    fascia_expected.extend(zip(points, points[1:]+points[:1]))
                if "ELEVATION_GLAZING" in markers and entity.dxftype() == "LINE":
                    glazing_expected.append([(point.x - ground_x, point.y - ground_y)
                                             for point in (entity.dxf.start, entity.dxf.end)])
                if "ELEVATION_RECESS_TONE" in markers and isinstance(entity, Hatch):
                    points = entity.paths[0].vertices
                    tone_expected.append((min(p[0] for p in points) - ground_x,
                                          min(p[1] for p in points) - ground_y,
                                          max(p[0] for p in points) - ground_x,
                                          max(p[1] for p in points) - ground_y))
                if not markers & {"ELEVATION_WALL", "ELEVATION_WALL_HEAD", "ELEVATION_SLAB", "ELEVATION_OPENING", "ELEVATION_FRAME_INNER",
                                  "ELEVATION_PANE", "ELEVATION_LEAF", "ELEVATION_TERRACE_GUARD", "ELEVATION_ENTRY_STAIR"}:
                    continue
                if not isinstance(entity, LWPolyline):
                    check(f"{prefix}:source_contour_entity", False,
                          {"handle": entity.dxf.handle, "actual_type": entity.dxftype()})
                    continue
                contour_points = list(entity.get_points("xy"))
                data = _xdata_mapping(entity)
                identity = data.get("opening_id") or data.get("wall_id") or data.get("part_code") or "missing-id"
                if "ELEVATION_SLAB" in markers:
                    identity = f"slab:{data.get('floor_id', 'missing-id')}"
                    slab_ids.add(identity)
                ring = tuple((x-ground_x, y-ground_y) for x, y in contour_points)
                if "ELEVATION_WALL_HEAD" in markers:
                    wall_head_expected.append(ring)
                expected.append((identity, ring))
            factor = 72 / 25.4 / scale
            drawings = page.get_drawings()
            # A2 paper furniture is confined to the bands outside the elevation
            # viewport. The full-page background must precede any model ink.
            paper_pt_per_mm = 72 / 25.4
            legacy_frame = page.rect + (
                10 * paper_pt_per_mm, 10 * paper_pt_per_mm,
                -10 * paper_pt_per_mm, -10 * paper_pt_per_mm,
            )
            model_drawings = [
                path for path in drawings
                if path["rect"].y1 > 16.5 * paper_pt_per_mm + .01
                and path["rect"].y0 < page.rect.height - 82 * paper_pt_per_mm - .01
                and not (
                    len(path["items"]) == 1 and path["items"][0][0] == "re"
                    and (
                        (path["type"] == "s" and max(abs(a-b) for a, b in zip(
                            path["rect"], legacy_frame, strict=True)) < .01)
                        or (path.get("seqno") == 0 and path["type"] == "f"
                            and path.get("fill") == (1.0, 1.0, 1.0)
                            and max(abs(a-b) for a, b in zip(path["rect"], page.rect, strict=True)) < .01)
                    )
                )
            ]
            contours = read_closed_pdf_contours(model_drawings)
            bars = [item for path in drawings for item in path["items"] if item[0] == "l"
                    and abs(item[1].y - item[2].y) < .01
                    and 82 < (page.rect.height - item[1].y) * 25.4 / 72 < 95]
            check(f"{prefix}:scale_bar", sum(abs(abs(item[2].x - item[1].x) / factor - 5000) <= 1
                                            for item in bars) == 1,
                  {"model_length_mm": 5000, "bar_candidates": len(bars)})
            if not expected:
                check(f"{prefix}:geometry", False, "CAD facade has no source contours")
                check(f"{prefix}:dimension_ink", False, {"issues": ["Wall registration unproven"]})
                continue
            origin, projected_bounds, candidates, registrations = register_facade_contours(
                [ring for _, ring in expected], contours, factor,
            )
            check(f"{prefix}:geometry", origin is not None,
                  {"contours_expected": len(expected), "datum_candidates": candidates,
                   "valid_registrations": registrations, "model_tolerance_mm": MODEL_TOLERANCE_MM})
            matched_slabs = [identity for identity, _ in expected if identity in slab_ids] if origin else []
            check(f"{prefix}:storey_geometry", bool(slab_ids) and len(matched_slabs) == len(slab_ids),
                  {"expected_slabs": len(slab_ids), "matched_actual_pdf_contours": len(matched_slabs),
                   "model_tolerance_mm": MODEL_TOLERANCE_MM})
            check(f"{prefix}:contour_inventory", len(contours) == len(expected),
                  {"actual": len(contours), "expected_source": len(expected)})
            wall_head_ink = read_closed_pdf_contours([path for path in drawings if path.get("color") is not None
                and all(abs(channel-ELEVATION_WALL_HEAD_GRAY) < .003 for channel in path["color"])])
            if wall_head_expected or wall_head_ink or ELEVATION_WALL_HEAD_LEGEND in normalized_text:
                unmatched = [ShapeLine([*ring, ring[0]]) for ring in wall_head_ink]
                if origin is not None:
                    for ring in wall_head_expected:
                        projected = [(origin[0]+x*factor, origin[1]-y*factor) for x, y in ring]
                        line = ShapeLine([*projected, projected[0]])
                        match = next((i for i, row in enumerate(unmatched)
                                      if line.hausdorff_distance(row) <= MODEL_TOLERANCE_MM*factor
                                      and abs(line.length-row.length) <= MODEL_TOLERANCE_MM*factor), None)
                        if match is not None:
                            unmatched.pop(match)
                check(f"{prefix}:wall_head_ink", not unmatched and bool(wall_head_expected)
                      and len(wall_head_ink) == len(wall_head_expected)
                      and ELEVATION_WALL_HEAD_LEGEND in normalized_text,
                      {"expected": len(wall_head_expected), "actual": len(wall_head_ink)})
            spans = [span for block in page.get_text("dict")["blocks"] if "lines" in block
                     for line in block["lines"] for span in line["spans"]]
            check(f"{prefix}:text_size", bool(spans) and all(span["size"] >= 2.5 * 72 / 25.4 - .01 for span in spans),
                  {"minimum_mm": min((s["size"] * 25.4 / 72 for s in spans), default=0)})
            if origin is None:
                check(f"{prefix}:dimension_ink", False, {"issues": ["Wall registration unproven"]})
            else:
                source_checks = [row for row in cad["checks"]
                                 if row["check"] == f"A-ARCH.dxf:elevation_dimensions:{direction}"]
                dimensions = [e for e in entities if "ELEVATION_DIMENSION" in _xdata_markers(e)]
                source_ready = (len(source_checks) == 1 and source_checks[0]["pass"]
                                and len(dimensions) == source_checks[0]["evidence"]["expected"])
                check(f"{prefix}:dimension_source_truth", source_ready,
                      {"checks": source_checks, "actual_dimensions": len(dimensions)})
                if source_ready:
                    viewport = next(row for row in document.layout("A-401").query("VIEWPORT") if row.dxf.id > 1)
                    dimension_ink = _verify_elevation_pdf_dimension_ink(page, dimensions,
                        ground_origin=(ground_x, ground_y), cad_scale=viewport.dxf.view_height/viewport.dxf.height,
                        pdf_scale=scale, paper_origin=origin)
                    check(f"{prefix}:dimension_ink", not dimension_ink["issues"], dimension_ink)
                else:
                    check(f"{prefix}:dimension_ink", False, {"issues": ["Independent CAD dimension source truth failed"]})
                parapet_expected = [(entity.dxf.true_color, entity) for entity in entities
                                     if "ELEVATION_PARAPET" in _xdata_markers(entity)
                                     and isinstance(entity, Hatch)]
                fill_candidates = [(item[1], path.get("fill")) for path in model_drawings for item in path["items"]
                                   if item[0] == "re" and path["type"] in {"f", "fs"}
                                   and not is_elevation_cover(path, model_drawings, MODEL_TOLERANCE_MM * factor)]
                fills = list(fill_candidates)
                missing_parapet = []
                for rgb, entity in parapet_expected:
                    vertices = entity.paths[0].vertices
                    xs = [origin[0] + (p[0] - ground_x) * factor for p in vertices]
                    ys = [origin[1] - (p[1] - ground_y) * factor for p in vertices]
                    target = (min(xs), min(ys), max(xs), max(ys))
                    shade = (rgb & 255) / 255
                    matches = [index for index, (rect, color) in enumerate(fills)
                               if color is not None and all(abs(channel - shade) < .005 for channel in color)
                               and max(abs(a-b)/factor for a,b in zip(rect, target, strict=True)) <= 1]
                    if len(matches) != 1:
                        missing_parapet.append(entity.dxf.handle)
                    else:
                        fills.pop(matches[0])
                if parapet_expected:
                    check(f"{prefix}:parapet_ink", not missing_parapet,
                          {"expected_parapet_faces": len(parapet_expected), "missing": missing_parapet})
                expected_fills = [pymupdf.Rect(origin[0] + x0 * factor, origin[1] - y1 * factor,
                                               origin[0] + x1 * factor, origin[1] - y0 * factor)
                                  for x0, y0, x1, y1 in tone_expected]
                fill_good = len(fills) == len(expected_fills) and all(
                    sum(max(abs(a-b)/factor for a, b in zip(
                        rect, (target.x0, target.y0, target.x1, target.y1))) <= 1
                        and color is not None and all(abs(channel - .75) < .005 for channel in color)
                        for rect, color in fills) == 1 for target in expected_fills)
                lines = [(item, path.get("color")) for path in drawings for item in path["items"]
                         if item[0] == "l" and path.get("color") is not None
                         and all(abs(channel - .85) < .005 for channel in path["color"])]
                line_good = len(lines) == len(glazing_expected) and all(
                    sum(all(math.dist(tuple(actual), (origin[0] + point[0] * factor,
                                                     origin[1] - point[1] * factor)) / factor <= 1
                            for actual, point in zip(item[1:], target))
                        for item, _color in lines) == 1 for target in glazing_expected)
                check(f"{prefix}:joinery_notation", fill_good and line_good,
                      {"expected_tone_bands": len(expected_fills), "actual_tone_bands": len(fills),
                       "expected_glazing_strokes": len(glazing_expected), "actual_glazing_strokes": len(lines)})
                def paper_point(point: Sequence[float], origin_xy: tuple[float, float] = origin,
                                scale_factor: float = factor) -> tuple[float, float]:
                    return origin_xy[0] + point[0] * scale_factor, origin_xy[1] - point[1] * scale_factor

                round_frames = [row for row in entities if "ELEVATION_CIRCULAR_INFILL" in _xdata_markers(row)
                                and row.dxftype() == "CIRCLE"]
                if round_frames:
                    curves = [path["rect"] for path in model_drawings
                              if path.get("color") is not None and len(path["items"]) == 4
                              and all(item[0] == "c" for item in path["items"])]
                    missing_round = []
                    for row in round_frames:
                        center = row.dxf.center
                        x, y = paper_point((center.x - ground_x, center.y - ground_y))
                        r = row.dxf.radius * factor
                        bounds = (x - r, y - r, x + r, y + r)
                        matches = [rect for rect in curves if max(abs(a - b) for a, b in zip(rect, bounds)) <= factor]
                        if len(matches) != 1:
                            missing_round.append(row.dxf.handle)
                        else:
                            curves.remove(matches[0])
                    check(f"{prefix}:round_frame_geometry", not missing_round,
                          {"expected": len(round_frames), "missing_or_duplicate": missing_round})

                def segment_matches(actual: Any, target: Any, scale_factor: float = factor) -> bool:
                    return any(all(math.dist(tuple(a), paper_point(b)) / scale_factor <= 1
                                   for a, b in zip(ordered, target)) for ordered in (actual, actual[::-1]))

                fascia_lines: list[Sequence[pymupdf.Point]] = []
                for path in drawings:
                    if path.get("color") is None or not all(abs(channel-38/255) < .005 for channel in path["color"]):
                        continue
                    for item in path["items"]:
                        if item[0] == "l":
                            fascia_lines.append(list(item[1:]))
                        elif item[0] == "re":
                            rect = item[1]
                            rect_corner_points = [rect.tl, rect.tr, rect.br, rect.bl]
                            fascia_lines.extend(zip(rect_corner_points, rect_corner_points[1:]+rect_corner_points[:1]))
                        elif item[0] == "qu":
                            quad = item[1]
                            quad_corner_points = [quad.ul, quad.ur, quad.lr, quad.ll]
                            fascia_lines.extend(zip(quad_corner_points, quad_corner_points[1:]+quad_corner_points[:1]))
                unmatched = list(fascia_lines)
                for fascia_target in fascia_expected:
                    match = next((i for i, actual in enumerate(unmatched) if segment_matches(actual, fascia_target)), None)
                    if match is not None:
                        unmatched.pop(match)
                check(f"{prefix}:fascia_geometry", len(fascia_lines) == len(fascia_expected) and not unmatched,
                      {"expected_source_segments": len(fascia_expected), "actual_segments": len(fascia_lines),
                       "unmatched": len(unmatched), "model_tolerance_mm": 1})

                roof_lines = []
                if roof_expected:
                    points = [paper_point(point) for edge in roof_expected for point in edge]
                    min_x, max_x = min(p[0] for p in points), max(p[0] for p in points)
                    min_y, max_y = min(p[1] for p in points), max(p[1] for p in points)
                    roof_lines = [list(item[1:]) for path in drawings for item in path["items"]
                                  if item[0] == "l" and path.get("color") is not None
                                  # The same dark ink is also used for 0.13 mm FFL/dimension lines.
                                  and abs(float(path.get("width") or 0.) / paper_pt_per_mm - .35) < .01
                                  and all(abs(channel-.05) < .005 for channel in path["color"])
                                  and all(min_x-factor <= p.x <= max_x+factor and min_y-factor <= p.y <= max_y+factor
                                          for p in item[1:])]
                roof_good = len(roof_lines) == len(roof_expected) and all(
                    sum(segment_matches(actual, target) for actual in roof_lines) == 1 for target in roof_expected)
                check(f"{prefix}:roof_geometry", roof_good,
                      {"expected_visible_edges": len(roof_expected), "actual_visible_edges": len(roof_lines)})
                member_lines = [(list(item[1:]), path) for path in drawings for item in path["items"]
                                if item[0] == "l" and path.get("color")
                                and all(abs(channel-ELEVATION_AXIS_GRAY) < .001 for channel in path["color"])]
                if member_axes or member_lines or ELEVATION_AXIS_LEGEND in normalized_text:
                    dashed = [points for points, path in member_lines
                              if path.get("dashes") not in {None, "[] 0"}
                              and path.get("stroke_opacity", 0.) >= .99
                              and abs(path.get("width", 0.)-.13*72/25.4) < .005]
                    expected_axes = [[(p.x-ground_x, p.y-ground_y) for p in (row.dxf.start, row.dxf.end)]
                                     for row in member_axes if row.dxftype() == "LINE"
                                     and row.dxf.linetype.upper() == "DASHED" and not row.dxf.get("invisible", 0)]
                    unmatched_axes = list(dashed)
                    missed = []
                    for axis_target in expected_axes:
                        match = next((i for i, actual in enumerate(unmatched_axes)
                                      if segment_matches(actual, axis_target)), None)
                        if match is None:
                            missed.append(axis_target)
                        else:
                            unmatched_axes.pop(match)
                    check(f"{prefix}:roof_member_axes",
                          bool(member_axes) and len(member_axes) == len(expected_axes) == len(member_lines)
                          and len(member_lines) == len(dashed) and not unmatched_axes and not missed
                          and normalized_text.count(ELEVATION_AXIS_LEGEND) == 1,
                          {"expected_cad_axes": len(member_axes), "dashed_pdf_axes": len(dashed),
                           "missing_projected_axes": missed})
                # Refit the independently checked delivered hatch's physical
                # paper density to this PDF sheet, not the renderer's recipe.
                from ezdxf.render.hatching import hatch_entity
                viewport = next(row for row in document.layouts.get("A-401").query("VIEWPORT") if row.dxf.id > 1)
                cad_scale = viewport.dxf.view_height / viewport.dxf.height
                ratio = scale / cad_scale
                texture_expected = []
                for hatch in roof_coverings:
                    if hatch.pattern is None:
                        check(f"{prefix}:roof_covering_pattern", False, {"handle": hatch.dxf.handle})
                        continue
                    refit = hatch.copy()
                    base = hatch.pattern.lines[0].base_point
                    refit.set_pattern_definition([(line.angle, base + (line.base_point-base)*ratio,
                                                   line.offset*ratio, [dash*ratio for dash in line.dash_length_items])
                                                  for line in hatch.pattern.lines])
                    texture_expected.extend([[(p.x-ground_x, p.y-ground_y) for p in (a, b)]
                                             for a, b in hatch_entity(refit, jiggle_origin=False)
                                             if a.distance(b) > 1e-7])
                texture_lines = [list(item[1:]) for path in drawings for item in path["items"]
                                 if item[0] == "l" and path.get("color") is not None
                                 and all(abs(channel-140/255) < .005 for channel in path["color"])]
                texture_good = len(texture_lines) == len(texture_expected) and all(
                    sum(segment_matches(actual, target) for actual in texture_lines) == 1 for target in texture_expected)
                check(f"{prefix}:roof_covering", texture_good,
                      {"expected_clipped_segments": len(texture_expected), "actual_segments": len(texture_lines)})
                occupied = [pymupdf.Rect(*bounds) for bounds in projected_bounds]
                collisions = [span["text"] for span in spans
                              if any(pymupdf.Rect(span["bbox"]).intersects(rect) for rect in occupied)]
                check(f"{prefix}:text_clearance", not collisions, collisions)
            outside = [span["text"] for span in spans if not page.rect.contains(pymupdf.Rect(span["bbox"]))]
            check(f"{prefix}:text_bounds", not outside, outside)
    return {"schema": "scaffold.elevation_pdf_cad_truth/1", "verdict": "FAIL" if errors else "PASS",
            "checks": checks, "errors": errors, "design_run_id": cad["design_run_id"],
            "cad_export_id": cad["export_id"], "package_sha256": cad["package_sha256"],
            "pdf_sha256": hashlib.sha256(pdf_bytes).hexdigest(),
            "detail_completeness": "NEEDS_EVIDENCE"}


def _verify_ceiling_finish_schedules(
    *, document: Any, file_name: str, composition: Mapping[str, Any],
    contract: Mapping[str, Any], checks: list[dict[str, Any]], errors: list[str],
) -> None:
    """Compare delivered paper ink with raw frozen Room rows, not renderer labels."""
    floors = {int(row["floor_number"]): row for row in _rows(composition.get("floors"))}
    for sheet in _rows(contract.get("sheets")):
        if sheet.get("model_kind") != "lighting_rcp":
            continue
        sheet_id = str(sheet["sheet_id"])
        issues: list[str] = []
        rooms = _rows(floors.get(int(sheet["floor_number"]), {}).get("rooms"))
        if sheet.get("viewport_crop_mode") == "source_rcp_room":
            room_id = sheet.get("viewport_crop_source_id")
            rooms = [room for room in rooms if str(room["id"]) == room_id]
            if len(rooms) != 1:
                issues.append(f"INVALID_ROOM_CROP_SOURCE {room_id!r}")
        expected = {str(room["id"]): room for room in rooms
                    if isinstance(room.get("ceiling_finish"), Mapping)}
        if sheet_id not in document.layouts.names():
            issues.append("MISSING_LAYOUT")
        else:
            layout = document.layout(sheet_id)
            rows = [row for row in layout if "RCP_FINISH" in _xdata_markers(row)]
            actual: dict[str, list[Any]] = {}
            for row in rows:
                actual.setdefault(_xdata_mapping(row).get("room_id", ""), []).append(row)
            if set(actual) != set(expected):
                issues.append(f"ROOM_INVENTORY expected={sorted(expected)} actual={sorted(actual)}")
            viewports = [row for row in layout.query("VIEWPORT") if row.dxf.id > 1]
            envelopes: list[tuple[str, Any]] = []
            for identity, room in expected.items():
                candidates = actual.get(identity, [])
                if len(candidates) != 1:
                    issues.append(f"room={identity} ROW_COUNT expected=1 actual={len(candidates)}")
                    continue
                row = candidates[0]
                finish = room["ceiling_finish"]
                tags = _xdata_mapping(row)
                if row.dxftype() != "MTEXT":
                    issues.append(f"room={identity} TEXT_TYPE expected=MTEXT actual={row.dxftype()}")
                    continue
                expected_text = (f"{room['name']}: CLG "
                                 f"{float(finish['height_above_floor_mm']) / 1000:.2f}m / "
                                 f"{str(finish['material_ref']).strip()}")
                actual_text = " ".join(row.plain_text().split())
                if actual_text != " ".join(expected_text.split()):
                    issues.append(f"room={identity} PRINTED_VALUE expected={expected_text!r} actual={actual_text!r}")
                lineage = {"finish_id": finish["finish_id"], "room_id": identity,
                           "source_id": finish["source_ref"]["source_id"],
                           "source_path": finish["source_ref"]["source_path"],
                           "material_ref": str(finish["material_ref"]).strip(),
                           "source_status": finish["source_status"]}
                for key, value in lineage.items():
                    if tags.get(key) != str(value):
                        issues.append(f"room={identity} {key} expected={value!r} actual={tags.get(key)!r}")
                layer = document.layers.get(row.dxf.layer)
                if row.dxf.get("invisible", 0) or layer.is_off() or layer.is_frozen() or not layer.dxf.plot:
                    issues.append(f"room={identity} NOT_PLOTTED")
                if not math.isfinite(row.dxf.char_height) or row.dxf.char_height < 2.5 - 1e-6:
                    issues.append(f"room={identity} TEXT_HEIGHT expected>=2.5 actual={row.dxf.char_height}")
                bounds = bbox.extents((row,))
                if len(viewports) != 1 or not bounds.has_data:
                    issues.append(f"room={identity} PAPER_BOUNDS_UNPROVEN")
                    continue
                viewport = viewports[0]
                left = viewport.dxf.center.x - viewport.dxf.width / 2
                bottom = viewport.dxf.center.y - viewport.dxf.height / 2
                policy = sheet.get("viewport_policy") or {}
                low = bottom - float(policy.get("bottom_annotation_band_height_mm", 0)) + 1
                if not (bounds.extmin.x >= left + 1 - .01
                        and bounds.extmax.x <= left + viewport.dxf.width - 1 + .01
                        and bounds.extmin.y >= low - .01 and bounds.extmax.y <= bottom - 2 + .01):
                    issues.append(f"room={identity} OUTSIDE_PAPER_BAND actual={bounds.extmin},{bounds.extmax}")
                for other_id, other in envelopes:
                    if (bounds.extmin.x < other.extmax.x and bounds.extmax.x > other.extmin.x
                            and bounds.extmin.y < other.extmax.y and bounds.extmax.y > other.extmin.y):
                        issues.append(f"room={identity} TEXT_OVERLAP other_room={other_id}")
                envelopes.append((identity, bounds))
        _record_check(checks, errors, name=f"{file_name}:ceiling_finish_schedule:{sheet_id}",
                      passed=not issues, error=f"{sheet_id} ceiling finish schedule: {issues}",
                      evidence={"expected_room_ids": sorted(expected), "issues": issues})


def build_discipline_cad_truth_report(
    manifest: Mapping[str, Any],
    bundle: Mapping[str, bytes],
) -> dict[str, Any]:
    """Verify discipline DXF truth from delivered bytes, not generator claims."""

    checks: list[dict[str, Any]] = []
    errors: list[str] = []
    try:
        package_meta = manifest.get("cad_package_contract")
        if not isinstance(package_meta, Mapping):
            raise CadProofError("manifest cad_package_contract is missing")
        proof_paths = package_meta.get("proofs")
        if not isinstance(proof_paths, Mapping):
            raise CadProofError("manifest CAD proof paths are missing")
        package_contract = _json_mapping(
            bundle,
            str(proof_paths.get("package_contract") or ""),
        )
        truth_manifest = _json_mapping(
            bundle,
            str(proof_paths.get("truth_manifest") or ""),
        )
        drawing_meta = manifest.get("drawing_set")
        if not isinstance(drawing_meta, Mapping):
            raise CadProofError("manifest drawing_set is missing")
        drawing_proofs = drawing_meta.get("proofs")
        if not isinstance(drawing_proofs, Mapping):
            raise CadProofError("manifest drawing_set proof paths are missing")
        drawing_set = _json_mapping(bundle, str(drawing_proofs.get("model") or ""))
    except ValueError as exc:
        return {
            "schema": DISCIPLINE_TRUTH_SCHEMA,
            "verdict": "FAIL",
            "truth_score": 0.0,
            "checks": checks,
            "files": [],
            "errors": [str(exc)],
        }

    drawing_hash = drawing_set_semantic_hash(
        schema=drawing_set.get("schema"),
        source_status=drawing_set.get("source_status"),
        composition=drawing_set.get("composition"),
    )
    expected_hashes = {
        str(drawing_set.get("model_hash") or ""),
        str(drawing_meta.get("model_hash") or ""),
        str(package_contract.get("drawing_model_hash") or ""),
        str(truth_manifest.get("drawing_model_hash") or ""),
    }
    _record_check(
        checks,
        errors,
        name="drawing_set_semantic_hash",
        passed=expected_hashes == {drawing_hash},
        error="DrawingSet semantic hash differs across source model, contract, truth manifest, or package manifest",
        evidence={"recomputed": drawing_hash, "declared": sorted(expected_hashes)},
    )

    lineage = {
        key: str(manifest.get(key) or "")
        for key in ("project_id", "spec_id", "design_run_id", "export_id")
    }
    drawing_lineage = drawing_set.get("lineage")
    package_lineage = package_contract.get("lineage")
    truth_lineage = truth_manifest.get("lineage")
    lineage_ok = (
        isinstance(drawing_lineage, Mapping)
        and all(
            str(drawing_lineage.get(key) or "") == lineage[key]
            for key in ("project_id", "spec_id", "design_run_id")
        )
        and all(
            isinstance(source, Mapping)
            and all(
                str(source.get(key) or "") == value
                for key, value in lineage.items()
            )
            for source in (package_lineage, truth_lineage)
        )
    )
    _record_check(
        checks,
        errors,
        name="cross_proof_lineage",
        passed=lineage_ok and all(lineage.values()),
        error="Project/spec/design-run/export lineage differs across CAD proofs",
        evidence=lineage,
    )

    _verify_package_support_files(
        package_contract=package_contract,
        package_meta=package_meta,
        proof_paths=proof_paths,
        lineage=lineage,
        drawing_model_hash=drawing_hash,
        bundle=bundle,
        checks=checks,
        errors=errors,
    )

    file_contracts = _expected_file_contracts(package_contract)
    manifest_rows = _manifest_file_rows(manifest)
    file_set_ok = set(file_contracts) == set(manifest_rows)
    _record_check(
        checks,
        errors,
        name="exact_discipline_file_set",
        passed=file_set_ok,
        error=(
            f"Discipline file set mismatch: expected {sorted(file_contracts)}, "
            f"got {sorted(manifest_rows)}"
        ),
        evidence={
            "expected": sorted(file_contracts),
            "manifest": sorted(manifest_rows),
        },
    )

    exact_id_sets = truth_manifest.get("exact_id_sets")
    if not isinstance(exact_id_sets, Mapping):
        exact_id_sets = {}
    composition = drawing_set.get("composition")
    if not isinstance(composition, Mapping):
        composition = {}
    declared_tolerance = truth_manifest.get("coordinate_tolerance_mm", 1.0)
    try:
        tolerance_mm = float(declared_tolerance)
    except (TypeError, ValueError):
        tolerance_mm = math.nan
    tolerance_ok = (not isinstance(declared_tolerance, bool)
                    and math.isfinite(tolerance_mm) and 0 < tolerance_mm <= 1.0)
    _record_check(checks, errors, name="coordinate_tolerance_policy",
        passed=tolerance_ok, error="CAD coordinate tolerance must be finite, positive and <=1 mm",
        evidence={"declared_mm": tolerance_mm, "maximum_mm": 1.0})
    if not tolerance_ok:
        tolerance_mm = 1.0
    coordinate_contract = package_contract.get("coordinate_system")
    if not isinstance(coordinate_contract, Mapping):
        coordinate_contract = {}
    building_rotation_deg = float(
        coordinate_contract.get("building_rotation_deg") or 0.0
    )
    file_reports: list[dict[str, Any]] = []
    documents: dict[str, Any] = {}
    for file_name, contract in sorted(file_contracts.items()):
        file_checks_start = len(checks)
        file_errors_start = len(errors)
        discipline = str(contract.get("discipline") or "")
        content = bundle.get(file_name)
        manifest_row = manifest_rows.get(file_name, {})
        if content is None:
            errors.append(f"Required discipline DXF is missing: {file_name}")
            file_reports.append(
                {"file_name": file_name, "discipline": discipline, "verdict": "FAIL"}
            )
            continue

        actual_sha = hashlib.sha256(content).hexdigest()
        declared_sha = str(manifest_row.get("sha256") or "")
        _record_check(
            checks,
            errors,
            name=f"{file_name}:sha256",
            passed=actual_sha == declared_sha,
            error=f"{file_name} SHA256 mismatch: manifest={declared_sha}, actual={actual_sha}",
            evidence={"declared": declared_sha, "actual": actual_sha},
        )
        try:
            document = _parse_document(content, file_name)
        except ValueError as exc:
            errors.append(str(exc))
            file_reports.append(
                {"file_name": file_name, "discipline": discipline, "verdict": "FAIL"}
            )
            continue
        documents[file_name] = document

        audit_errors = [str(error) for error in document.audit().errors]
        _record_check(
            checks,
            errors,
            name=f"{file_name}:dxf_header_and_audit",
            passed=(
                document.dxfversion >= "AC1024"
                and int(document.header.get("$INSUNITS", 0)) == 4
                and not audit_errors
            ),
            error=f"{file_name} must be AC1024+, millimetres, and audit-clean: {audit_errors}",
            evidence={
                "dxfversion": document.dxfversion,
                "insunits": document.header.get("$INSUNITS"),
                "audit_errors": audit_errors,
            },
        )
        model_entities = list(document.modelspace())
        missing_xdata = [
            entity.dxf.handle
            for entity in model_entities
            if not {
                "cad_sheet_id",
                "discipline",
                "source_layer",
                "sheet_source_status",
            }
            <= set(_xdata_mapping(entity))
        ]
        _record_check(
            checks,
            errors,
            name=f"{file_name}:model_entity_lineage",
            passed=bool(model_entities) and not missing_xdata,
            error=f"{file_name} has model entities without sheet/source lineage: {missing_xdata[:8]}",
            evidence={
                "entity_count": len(model_entities),
                "missing_handles": missing_xdata[:8],
            },
        )
        bad_disciplines = sorted(
            {
                _xdata_mapping(entity).get("discipline", "")
                for entity in model_entities
                if _xdata_mapping(entity).get("discipline") != discipline
            }
        )
        bad_source_layers = sorted(
            {
                source_layer
                for entity in model_entities
                if (source_layer := _xdata_mapping(entity).get("source_layer", ""))
                and not source_layer.startswith(
                    _ALLOWED_SOURCE_LAYER_PREFIXES.get(discipline, ())
                )
            }
        )
        _record_check(
            checks,
            errors,
            name=f"{file_name}:discipline_isolation",
            passed=not bad_disciplines and not bad_source_layers,
            error=(
                f"{file_name} discipline leakage: values={bad_disciplines}, "
                f"source_layers={bad_source_layers}"
            ),
            evidence={
                "bad_disciplines": bad_disciplines,
                "bad_source_layers": bad_source_layers,
            },
        )
        forbidden_entities = sorted(
            {
                entity.dxftype()
                for entity in model_entities
                if entity.dxftype() in _FORBIDDEN_PROXY_ENTITY_TYPES
            }
        )
        xrefs = sorted(
            block.name
            for block in document.blocks
            if int(block.block.dxf.get("flags", 0)) & 4
        )
        _record_check(
            checks,
            errors,
            name=f"{file_name}:editable_no_external_reference",
            passed=not forbidden_entities and not xrefs,
            error=f"{file_name} contains proxy/underlay entities or XREFs: {forbidden_entities + xrefs}",
            evidence={"forbidden_entities": forbidden_entities, "xrefs": xrefs},
        )

        for truth_name, xdata_key in _EXPECTED_ID_KEYS.get(discipline, {}).items():
            expected = {
                str(value)
                for value in exact_id_sets.get(truth_name, [])
                if str(value)
            }
            actual = _exact_semantic_ids(document, xdata_key)
            _record_check(
                checks,
                errors,
                name=f"{file_name}:exact_{truth_name}",
                passed=actual == expected,
                error=(
                    f"{file_name} exact {truth_name} mismatch: "
                    f"missing={sorted(expected - actual)}, unexpected={sorted(actual - expected)}"
                ),
                evidence={"expected": sorted(expected), "actual": sorted(actual)},
            )

        if discipline == "structural":
            _verify_structural_footings(document=document, file_name=file_name,
                composition=composition, building_rotation_deg=building_rotation_deg,
                tolerance_mm=tolerance_mm, checks=checks, errors=errors)
        elif discipline == "architecture":
            _verify_site_frontage_compass(document=document, file_name=file_name,
                composition=composition, coordinate_contract=coordinate_contract, checks=checks, errors=errors)
            _verify_rcp_room_annotations(
                document=document, file_name=file_name, composition=composition,
                contract=contract, building_rotation_deg=building_rotation_deg,
                tolerance_mm=tolerance_mm, checks=checks, errors=errors, architecture=True,
            )
            try:
                _verify_section_joinery(document=document, file_name=file_name, composition=composition,
                    tolerance_mm=tolerance_mm, checks=checks, errors=errors)
            except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
                _record_check(checks, errors, name=f"{file_name}:section_joinery:source", passed=False,
                    error=f"{file_name} section joinery source is invalid: {exc}")
            try:
                _verify_section_host_projection(
                    document=document, file_name=file_name, composition=composition,
                    tolerance_mm=tolerance_mm, checks=checks, errors=errors,
                )
            except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
                _record_check(checks, errors, name=f"{file_name}:section_host_projection:source",
                    passed=False, error=f"{file_name} section host source is invalid: {exc}")
            try:
                _verify_section_slab_projection(
                    document=document, file_name=file_name, composition=composition,
                    tolerance_mm=tolerance_mm, checks=checks, errors=errors,
                )
            except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
                _record_check(checks, errors, name=f"{file_name}:section_slab_projection:source",
                    passed=False, error=f"{file_name} section slab source is invalid: {exc}")
            try:
                _verify_section_foundations(
                    document=document, file_name=file_name, composition=composition,
                    tolerance_mm=tolerance_mm, checks=checks, errors=errors,
                )
            except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
                _record_check(checks, errors, name=f"{file_name}:section_foundations:source",
                    passed=False, error=f"{file_name} section foundation source is invalid: {exc}")
            try:
                _verify_section_dimensions(
                    document=document, file_name=file_name, composition=composition,
                    tolerance_mm=tolerance_mm, checks=checks, errors=errors,
                )
            except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
                _record_check(checks, errors, name=f"{file_name}:section_dimensions:source",
                    passed=False, error=f"{file_name} section dimension source is invalid: {exc}")
            try:
                _verify_section_closure_marks(
                    document=document, file_name=file_name, composition=composition,
                    tolerance_mm=tolerance_mm, checks=checks, errors=errors,
                )
            except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
                _record_check(checks, errors, name=f"{file_name}:section_closure_marks:source",
                    passed=False, error=f"{file_name} section closure source is invalid: {exc}")
            _verify_section_cut_poche(document=document, file_name=file_name,
                checks=checks, errors=errors)
            try:
                from app.services.generators.stair_section_proof import check_stair_section_ink
                stair_errors = check_stair_section_ink(document, composition, tolerance_mm=tolerance_mm,
                                                       plotted=_section_entity_is_plotted)
                _record_check(checks, errors, name=f"{file_name}:section_stair_surface_projection",
                    passed=not stair_errors, error="; ".join(stair_errors),
                    evidence={"policy": "scaffold.stair_section_truth/1", "issues": stair_errors})
            except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
                _record_check(checks, errors, name=f"{file_name}:section_stair_surface_projection",
                    passed=False, error=f"{file_name} stair section source is invalid: {exc}")
            try:
                _verify_section_roof_projection(document=document, file_name=file_name,
                    composition=composition, tolerance_mm=tolerance_mm, checks=checks, errors=errors)
            except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
                _record_check(checks, errors, name=f"{file_name}:section_roof_projection:source",
                    passed=False, error=f"{file_name} roof section source is invalid: {exc}")
            try:
                _verify_elevation_opening_projection(
                    document=document, file_name=file_name, composition=composition,
                    tolerance_mm=tolerance_mm, checks=checks, errors=errors,
                )
            except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
                _record_check(checks, errors,
                    name=f"{file_name}:elevation_opening_projection:source",
                    passed=False, error=f"{file_name} elevation projection source is invalid: {exc}")
        elif discipline == "electrical":
            _verify_ceiling_finish_schedules(document=document, file_name=file_name,
                composition=composition, contract=contract, checks=checks, errors=errors)
            devices = _rows(composition.get("devices"))
            _verify_exact_entity_fields(
                document=document,
                file_name=file_name,
                composition_rows=[row for row in devices if row.get("circuit_id")],
                marker=("DEVICE", "RCP_LIGHT"),
                id_key="circuit_id",
                field_types=_ELECTRICAL_EXACT_FIELDS,
                checks=checks,
                errors=errors,
            )
            _verify_device_coordinates(
                document=document,
                file_name=file_name,
                devices=devices,
                contract=contract,
                composition=composition,
                tolerance_mm=tolerance_mm,
                building_rotation_deg=building_rotation_deg,
                checks=checks,
                errors=errors,
            )
            _verify_rcp_room_annotations(
                document=document, file_name=file_name, composition=composition,
                contract=contract, building_rotation_deg=building_rotation_deg,
                tolerance_mm=tolerance_mm, checks=checks, errors=errors,
            )
            _verify_rcp_linked_overviews(document=document, file_name=file_name,
                composition=composition, contract=contract, checks=checks, errors=errors)
            _verify_rcp_room_annotations(
                document=document, file_name=file_name, composition=composition,
                contract=contract, building_rotation_deg=building_rotation_deg,
                tolerance_mm=tolerance_mm, checks=checks, errors=errors, power_plan=True,
            )
        elif discipline == "sanitary":
            _verify_sanitary_room_context(
                document=document, file_name=file_name, composition=composition,
                contract=contract, building_rotation_deg=building_rotation_deg,
                tolerance_mm=tolerance_mm, checks=checks, errors=errors,
            )
            fixtures = _rows(composition.get("fixtures"))
            _verify_sanitary_contours(
                document=document, file_name=file_name, fixtures=fixtures,
                building_rotation_deg=building_rotation_deg, checks=checks, errors=errors,
            )
            routes = [
                {
                    **row,
                    "route_id": row.get("source_route_id") or row.get("route_id"),
                }
                for row in _rows(composition.get("routes"))
            ]
            _verify_exact_entity_fields(
                document=document,
                file_name=file_name,
                composition_rows=fixtures,
                marker="SANITARY_FIXTURE",
                id_key="fixture_id",
                field_types=_SANITARY_FIXTURE_EXACT_FIELDS,
                checks=checks,
                errors=errors,
            )
            _verify_exact_entity_fields(
                document=document,
                file_name=file_name,
                composition_rows=routes,
                marker=("ROUTE", "SANITARY_RISER"),
                id_key="route_id",
                field_types=_SANITARY_ROUTE_EXACT_FIELDS,
                checks=checks,
                errors=errors,
            )
            _verify_fixture_coordinates(
                document=document,
                file_name=file_name,
                fixtures=fixtures,
                contract=contract,
                tolerance_mm=tolerance_mm,
                building_rotation_deg=building_rotation_deg,
                checks=checks,
                errors=errors,
            )
            _verify_route_coordinates(
                document=document,
                file_name=file_name,
                routes=routes,
                contract=contract,
                tolerance_mm=tolerance_mm,
                building_rotation_deg=building_rotation_deg,
                checks=checks,
                errors=errors,
            )
            _verify_sanitary_references(
                document=document, file_name=file_name,
                fixtures=fixtures, routes=routes, checks=checks, errors=errors,
            )
            _verify_sanitary_schedule_content(
                document=document, file_name=file_name, composition=composition,
                contract=contract, checks=checks, errors=errors,
            )
            _verify_sanitary_leader_targets(document=document, file_name=file_name,
                                           checks=checks, errors=errors)

        _verify_wcs_projection_contract(
            document=document,
            file_name=file_name,
            contract=contract,
            building_rotation_deg=building_rotation_deg,
            checks=checks,
            errors=errors,
        )

        _verify_sheet_contracts(
            document=document,
            file_name=file_name,
            discipline=discipline,
            contract=contract,
            sheet_summaries=_rows(manifest_row.get("sheets")),
            lineage=lineage,
            drawing_model_hash=drawing_hash,
            composition=composition,
            checks=checks,
            errors=errors,
        )
        if discipline == "sanitary":
            _verify_connected_wet_openings(document=document, file_name=file_name,
                composition=composition, contract=contract, building_rotation_deg=building_rotation_deg,
                tolerance_mm=tolerance_mm, checks=checks, errors=errors)
        file_reports.append(
            {
                "file_name": file_name,
                "discipline": discipline,
                "verdict": "PASS" if len(errors) == file_errors_start else "FAIL",
                "check_count": len(checks) - file_checks_start,
                "error_count": len(errors) - file_errors_start,
                "sha256": actual_sha,
            }
        )

    _verify_plan_coordinate_parity(
        documents=documents,
        contracts=file_contracts,
        sanitary_fixture_types=frozenset(
            (str(row["room_id"]), str(row["fixture_type"]))
            for row in _rows(composition.get("fixtures"))
            if row.get("room_id") and row.get("fixture_type")
        ),
        tolerance_mm=tolerance_mm,
        building_rotation_deg=building_rotation_deg,
        checks=checks,
        errors=errors,
    )
    for row in file_reports:
        file_name = str(row["file_name"])
        file_checks = [
            check
            for check in checks
            if str(check["check"]).startswith(f"{file_name}:")
        ]
        row["check_count"] = len(file_checks)
        row["error_count"] = sum(not bool(check["pass"]) for check in file_checks)
        row["verdict"] = "PASS" if row["error_count"] == 0 else "FAIL"

    truth_score = round(
        (sum(bool(check["pass"]) for check in checks) / len(checks)) * 100.0,
        2,
    ) if checks else 0.0
    return {
        "schema": DISCIPLINE_TRUTH_SCHEMA,
        "verdict": "FAIL" if errors else "PASS",
        "truth_score": truth_score,
        "checks": checks,
        "files": file_reports,
        "errors": errors,
    }
