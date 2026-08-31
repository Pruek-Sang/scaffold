"""Renderer-neutral, discipline-based CAD package contract for Phase 28I."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping, Sequence

from app.services.generators.cad_standards_registry import (
    StandardsAuthorityRef,
    authority_refs_for,
)


SCHEMA = "scaffold.cad_package_contract/1"
TRUTH_MANIFEST_SCHEMA = "scaffold.cad_truth_manifest/1"
ALLOWED_SOURCE_STATUSES = {
    "calculated",
    "explicit_design_input",
    "profile_default",
    "derived_preliminary",
    "needs_engineer_input",
}


@dataclass(frozen=True)
class EngineeringGap:
    code: str
    discipline: str
    severity: str
    message: str
    source_path: str | None = None
    blocks_final: bool = True


@dataclass(frozen=True)
class CadCoordinateContract:
    units: str
    x_axis: str
    y_axis: str
    origin: tuple[float, float, float]
    orientation: str
    building_rotation_deg: float
    source_status: str
    export_tolerance_mm: float = 1.0


@dataclass(frozen=True)
class CadSheetContract:
    sheet_id: str
    sheet_number: str
    drawing_title: str
    model_kind: str
    floor_number: int | None
    required_features: tuple[str, ...]
    source_status: str
    scale: str
    watermark: str = "NOT FOR CONSTRUCTION"
    gap_codes: tuple[str, ...] = ()


@dataclass(frozen=True)
class CadDisciplineFileContract:
    discipline: str
    file_name: str
    sheets: tuple[CadSheetContract, ...]
    standards: tuple[StandardsAuthorityRef, ...]
    gaps: tuple[EngineeringGap, ...]
    final_status: str


@dataclass(frozen=True)
class CadDisciplineOmission:
    discipline: str
    status: str
    reason: str


@dataclass(frozen=True)
class CadTruthManifest:
    schema: str
    lineage: Mapping[str, str]
    drawing_model_hash: str
    exact_id_sets: Mapping[str, tuple[str, ...]]
    exact_counts: Mapping[str, int]
    coordinate_tolerance_mm: float
    money_tolerance_thb: float
    source_status: str

    def to_payload(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "lineage": dict(self.lineage),
            "drawing_model_hash": self.drawing_model_hash,
            "exact_id_sets": {
                key: list(values) for key, values in self.exact_id_sets.items()
            },
            "exact_counts": dict(self.exact_counts),
            "coordinate_tolerance_mm": self.coordinate_tolerance_mm,
            "money_tolerance_thb": self.money_tolerance_thb,
            "source_status": self.source_status,
        }


@dataclass(frozen=True)
class CadPackageContract:
    schema: str
    lineage: Mapping[str, str]
    drawing_model_hash: str
    source_status: str
    coordinate_system: CadCoordinateContract
    files: tuple[CadDisciplineFileContract, ...]
    not_generated: tuple[CadDisciplineOmission, ...]
    truth_manifest: CadTruthManifest
    unsupported_capabilities: tuple[str, ...]
    required_package_files: tuple[str, ...]

    def to_payload(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "lineage": dict(self.lineage),
            "drawing_model_hash": self.drawing_model_hash,
            "source_status": self.source_status,
            "coordinate_system": asdict(self.coordinate_system),
            "files": [
                {
                    "discipline": item.discipline,
                    "file_name": item.file_name,
                    "sheets": [asdict(sheet) for sheet in item.sheets],
                    "standards": [standard.to_payload() for standard in item.standards],
                    "gaps": [asdict(gap) for gap in item.gaps],
                    "final_status": item.final_status,
                }
                for item in self.files
            ],
            "not_generated": [asdict(item) for item in self.not_generated],
            "truth_manifest": self.truth_manifest.to_payload(),
            "unsupported_capabilities": list(self.unsupported_capabilities),
            "required_package_files": list(self.required_package_files),
        }


_ORIENTATION_ROTATION = {
    "north": 0.0,
    "northeast": 45.0,
    "east": 90.0,
    "southeast": 135.0,
    "south": 180.0,
    "southwest": 225.0,
    "west": 270.0,
    "northwest": 315.0,
}


def _sheet(
    sheet_id: str,
    number: str,
    title: str,
    model_kind: str,
    features: Sequence[str],
    *,
    floor: int | None = None,
    status: str = "derived_preliminary",
    scale: str = "AUTO_STANDARD",
    gaps: Sequence[str] = (),
) -> CadSheetContract:
    return CadSheetContract(
        sheet_id=sheet_id,
        sheet_number=number,
        drawing_title=title,
        model_kind=model_kind,
        floor_number=floor,
        required_features=tuple(features),
        source_status=status,
        scale=scale,
        gap_codes=tuple(gaps),
    )


def _mapping(value: object) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _rows(value: object) -> list[Mapping[str, Any]]:
    return [row for row in value if isinstance(row, Mapping)] if isinstance(value, list) else []


def _floor_numbers(composition: Mapping[str, Any]) -> tuple[int, ...]:
    numbers = {
        int(row["floor_number"])
        for row in _rows(composition.get("floors"))
        if isinstance(row.get("floor_number"), int)
        and not isinstance(row.get("floor_number"), bool)
        and int(row["floor_number"]) > 0
    }
    return tuple(sorted(numbers))


def _semantic_ids(rows: Sequence[Mapping[str, Any]], *keys: str) -> tuple[str, ...]:
    values: set[str] = set()
    for row in rows:
        for key in keys:
            value = row.get(key)
            if value is not None and str(value).strip():
                values.add(str(value).strip())
                break
    return tuple(sorted(values))


def _architecture_contract(
    composition: Mapping[str, Any],
    floors: tuple[int, ...],
) -> CadDisciplineFileContract:
    floor_rows = _rows(composition.get("floors"))
    gaps: list[EngineeringGap] = []
    sheets: list[CadSheetContract] = [
        _sheet(
            "A-000",
            "A-000",
            "ARCHITECTURAL INDEX, BASIS AND GAPS",
            "architecture_index",
            ("sheet_index", "design_basis", "assumptions", "gaps", "legend"),
            scale="NTS",
        )
    ]
    if _mapping(composition.get("site_boundary")):
        sheets.append(
            _sheet(
                "A-101",
                "A-101",
                "SITE PLAN",
                "site_plan",
                ("lot", "north", "building_footprint", "setbacks", "access", "utilities", "dimensions"),
                scale="1:200",
            )
        )
    for floor in floors:
        sheets.append(
            _sheet(
                f"A-2{floor:02d}",
                f"A-2{floor:02d}",
                f"FLOOR PLAN - LEVEL {floor}",
                "floor_plan",
                ("rooms", "walls", "openings", "dimensions", "levels", "room_schedule_refs"),
                floor=floor,
            )
        )
    roof = _mapping(composition.get("roof"))
    if _rows(roof.get("planes")):
        sheets.append(
            _sheet(
                "A-301",
                "A-301",
                "ROOF PLAN",
                "roof_plan",
                ("roof_planes", "ridge_hip", "slope", "drainage", "dimensions"),
            )
        )
    has_elevation_source = any(
        _rows(floor.get("wall_segments")) for floor in floor_rows
    )
    if floors and has_elevation_source:
        sheets.append(
            _sheet(
                "A-401",
                "A-401",
                "BUILDING ELEVATIONS",
                "building_elevations",
                ("north_elevation", "east_elevation", "south_elevation", "west_elevation", "levels", "openings"),
            )
        )
    elif floors:
        gaps.append(
            EngineeringGap(
                code="ARCH_ELEVATION_SOURCE_GAP",
                discipline="architecture",
                severity="warning",
                message="Elevation sheet omitted: no source-proven wall segments.",
                source_path="drawing_set.composition.floors[*].wall_segments",
            )
        )
    for index, section in enumerate(_rows(composition.get("section_lines")), start=1):
        section_id = str(section.get("section_id") or index)
        sheets.append(
            _sheet(
                f"A-50{index}",
                f"A-50{index}",
                f"BUILDING SECTION {section_id}",
                "building_section",
                ("section_line", "levels", "slabs", "walls", "openings", "roof", "foundations"),
            )
        )
    if any(_rows(floor.get("openings")) for floor in floor_rows):
        sheets.append(
            _sheet(
                "A-601",
                "A-601",
                "OPENING SCHEDULE AND DETAILS",
                "opening_schedule",
                ("opening_ids", "types", "width_height", "host_walls", "sills", "schedule"),
                scale="NTS",
            )
        )
    return CadDisciplineFileContract(
        discipline="architecture",
        file_name="A-ARCH.dxf",
        sheets=tuple(sheets),
        standards=authority_refs_for("architecture"),
        gaps=tuple(gaps),
        final_status="NEEDS_ENGINEER_REVIEW",
    )


def _electrical_contract(
    composition: Mapping[str, Any],
    floors: tuple[int, ...],
) -> CadDisciplineFileContract | None:
    devices = _rows(composition.get("devices"))
    circuits = _semantic_ids(devices, "circuit_id")
    if not devices and not circuits:
        return None
    sheets: list[CadSheetContract] = [
        _sheet(
            "E-000",
            "E-000",
            "ELECTRICAL LEGEND AND DESIGN BASIS",
            "electrical_basis",
            ("legend", "service", "standards", "assumptions", "gaps"),
            scale="NTS",
        )
    ]
    for floor in floors:
        sheets.extend(
            (
                _sheet(
                    f"E-1{floor:02d}",
                    f"E-1{floor:02d}",
                    f"LIGHTING / RCP - LEVEL {floor}",
                    "lighting_rcp",
                    ("rooms", "lights", "switches", "controls", "circuit_ids", "legend"),
                    floor=floor,
                ),
                _sheet(
                    f"E-2{floor:02d}",
                    f"E-2{floor:02d}",
                    f"POWER PLAN - LEVEL {floor}",
                    "power_plan",
                    ("rooms", "receptacles", "dedicated_loads", "circuit_ids", "panel_home_runs"),
                    floor=floor,
                ),
            )
        )
    sheets.extend(
        (
            _sheet(
                "E-601",
                "E-601",
                "SINGLE LINE DIAGRAM",
                "electrical_single_line_diagram",
                ("utility", "meter", "main_protection", "panel_bus", "branches", "neutral_ground", "earth", "solar_state"),
                scale="NTS",
            ),
            _sheet(
                "E-602",
                "E-602",
                "PANEL AND LOAD SCHEDULE",
                "panel_load_schedule",
                ("circuit_ids", "phases", "loads", "breakers", "wires", "conduits", "totals", "demand"),
                scale="NTS",
            ),
        )
    )
    return CadDisciplineFileContract(
        discipline="electrical",
        file_name="E-ELECTRICAL.dxf",
        sheets=tuple(sheets),
        standards=authority_refs_for("electrical"),
        gaps=(),
        final_status="NEEDS_ENGINEER_REVIEW",
    )


def _sanitary_contract(
    composition: Mapping[str, Any],
    floors: tuple[int, ...],
) -> CadDisciplineFileContract | None:
    fixtures = _rows(composition.get("fixtures"))
    routes = _rows(composition.get("routes"))
    if not fixtures and not routes:
        return None
    sheets: list[CadSheetContract] = [
        _sheet(
            "P-000",
            "P-000",
            "SANITARY LEGEND AND DESIGN BASIS",
            "sanitary_basis",
            ("legend", "pipe_classes", "standards", "assumptions", "gaps"),
            scale="NTS",
        )
    ]
    gaps: list[EngineeringGap] = []
    route_floors = {
        int(route["floor_number"])
        for route in routes
        if isinstance(route.get("floor_number"), int)
        and not isinstance(route.get("floor_number"), bool)
    }
    for floor in floors:
        gap_codes: tuple[str, ...] = ()
        status = "derived_preliminary"
        if floor not in route_floors:
            code = f"SANITARY_ROUTE_SOURCE_MISSING_F{floor}"
            gaps.append(
                EngineeringGap(
                    code=code,
                    discipline="sanitary",
                    severity="warning",
                    message=f"No source sanitary route is available for floor {floor}; sheet must display the gap and no invented route.",
                    source_path=f"drawing_set.composition.routes[floor={floor}]",
                )
            )
            gap_codes = (code,)
            status = "needs_engineer_input"
        sheets.append(
            _sheet(
                f"P-2{floor:02d}",
                f"P-2{floor:02d}",
                f"SANITARY AND WATER SUPPLY PLAN - LEVEL {floor}",
                "sanitary_plan",
                ("rooms", "fixtures", "traps", "drain", "vent", "supply", "diameters", "slopes", "flow"),
                floor=floor,
                status=status,
                gaps=gap_codes,
            )
        )
    sheets.extend(
        (
            _sheet(
                "P-401",
                "P-401",
                "SANITARY RISER DIAGRAM",
                "sanitary_riser_diagram",
                ("floor_levels", "fixtures", "branches", "stacks", "vents", "diameters", "flow"),
                scale="NTS",
            ),
            _sheet(
                "P-601",
                "P-601",
                "FIXTURE SCHEDULE",
                "fixture_schedule",
                ("fixture_ids", "fixture_types", "room_ids", "dfu", "wsfu"),
                scale="NTS",
            ),
            _sheet(
                "P-602",
                "P-602",
                "PIPE ROUTE SCHEDULE",
                "pipe_route_schedule",
                ("pipe_ids", "systems", "diameters", "materials", "slopes", "source_status"),
                scale="NTS",
            ),
        )
    )
    if any(fixture.get("room_id") for fixture in fixtures):
        sheets.append(
            _sheet(
                "P-701",
                "P-701",
                "WET-ROOM COORDINATION DETAIL",
                "wet_room_detail",
                ("room_boundary", "fixtures", "traps", "branches", "stack", "cleanout", "dimensions"),
                scale="1:50",
            )
        )
    return CadDisciplineFileContract(
        discipline="sanitary",
        file_name="P-SANITARY.dxf",
        sheets=tuple(sheets),
        standards=authority_refs_for("sanitary"),
        gaps=tuple(gaps),
        final_status="NEEDS_ENGINEER_REVIEW" if not gaps else "NEEDS_ENGINEER_INPUT",
    )


def _structural_contract(
    composition: Mapping[str, Any],
    validation: Mapping[str, Any],
) -> CadDisciplineFileContract | None:
    footings = _rows(_mapping(composition.get("footings")).get("footings"))
    if not footings:
        return None
    gaps = [
        EngineeringGap(
            code="STRUCTURAL_PRELIMINARY_ONLY",
            discipline="structural",
            severity="blocking",
            message="Structural output contains only source-proven preliminary geometry and cannot receive final PASS.",
        )
    ]
    for warning in _rows(validation.get("warnings")):
        gaps.append(
            EngineeringGap(
                code=str(warning.get("code") or "STRUCTURAL_SOURCE_GAP"),
                discipline="structural",
                severity="warning",
                message=str(warning.get("message") or "Structural source gap"),
                source_path=str(warning.get("source_path") or "") or None,
            )
        )
    return CadDisciplineFileContract(
        discipline="structural",
        file_name="S-STRUCTURAL-PRELIM.dxf",
        sheets=(
            _sheet(
                "S-000",
                "S-000",
                "STRUCTURAL PRELIMINARY BASIS AND GAPS",
                "structural_basis",
                ("basis", "source_inventory", "assumptions", "engineering_gaps"),
                status="needs_engineer_input",
                scale="NTS",
                gaps=tuple(gap.code for gap in gaps),
            ),
            _sheet(
                "S-101",
                "S-101",
                "GRID, COLUMN AND FOUNDATION PRELIMINARY PLAN",
                "foundation_preliminary",
                ("grid", "source_footings", "source_references", "dimensions", "gaps"),
                status="needs_engineer_input",
                gaps=tuple(gap.code for gap in gaps),
            ),
        ),
        standards=authority_refs_for("structural"),
        gaps=tuple(gaps),
        final_status="NEEDS_ENGINEER_INPUT",
    )


def orientation_source_status_from_spec(spec_json: object) -> str:
    """Classify orientation provenance without interpreting its value."""

    if not isinstance(spec_json, Mapping):
        return "derived_preliminary"
    candidates: list[object] = [
        spec_json.get("orientation"),
        spec_json.get("front_orientation"),
        spec_json.get("site_orientation"),
    ]
    for group_name in ("site", "brief"):
        group = spec_json.get(group_name)
        if isinstance(group, Mapping):
            candidates.extend(
                (
                    group.get("orientation"),
                    group.get("front_orientation"),
                    group.get("frontage_orientation"),
                    group.get("facing"),
                )
            )
    for candidate in candidates:
        if candidate is None:
            continue
        if isinstance(candidate, Mapping):
            raw_status = str(
                candidate.get("source_status")
                or candidate.get("status")
                or candidate.get("source")
                or ""
            ).strip().lower()
            if "calc" in raw_status:
                return "calculated"
            if "profile" in raw_status or "default" in raw_status:
                return "profile_default"
            if (
                "engineer" in raw_status
                or "user" in raw_status
                or "explicit" in raw_status
            ):
                return "explicit_design_input"
        return "explicit_design_input"
    return "derived_preliminary"


def build_cad_package_contract(
    drawing_model: object,
    *,
    orientation: str | None = None,
    orientation_source_status: str | None = None,
    lineage_override: Mapping[str, object] | None = None,
) -> CadPackageContract:
    """Build sheet obligations from available source models, never from quotas."""

    payload = (
        drawing_model.to_payload()
        if hasattr(drawing_model, "to_payload")
        else drawing_model
    )
    if not isinstance(payload, Mapping):
        raise TypeError("drawing_model must be a DrawingSetModel or mapping payload")
    lineage = {
        str(key): str(value)
        for key, value in _mapping(payload.get("lineage")).items()
        if value is not None and str(value)
    }
    if lineage_override:
        lineage.update(
            {
                str(key): str(value)
                for key, value in lineage_override.items()
                if value is not None and str(value)
            }
        )
    missing_lineage = {
        key
        for key in ("project_id", "spec_id", "design_run_id", "export_id")
        if not lineage.get(key)
    }
    if missing_lineage:
        raise ValueError(
            "CAD package contract requires lineage fields: "
            + ", ".join(sorted(missing_lineage))
        )
    composition = _mapping(payload.get("composition"))
    validation = _mapping(payload.get("validation"))
    floors = _floor_numbers(composition)
    if not floors:
        raise ValueError("CAD package contract requires at least one drawing floor")

    normalized_orientation = str(orientation or "north").strip().lower()
    if normalized_orientation not in _ORIENTATION_ROTATION:
        raise ValueError(f"Unsupported CAD orientation: {normalized_orientation}")
    source_status = str(orientation_source_status or "derived_preliminary")
    if source_status not in ALLOWED_SOURCE_STATUSES:
        raise ValueError(f"Unsupported orientation source status: {source_status}")

    files: list[CadDisciplineFileContract] = [
        _architecture_contract(composition, floors)
    ]
    not_generated: list[CadDisciplineOmission] = []
    electrical = _electrical_contract(composition, floors)
    if electrical is None:
        not_generated.append(
            CadDisciplineOmission(
                discipline="electrical",
                status="NOT_GENERATED",
                reason="No electrical devices/circuits exist in the DrawingSet.",
            )
        )
    else:
        files.append(electrical)
    sanitary = _sanitary_contract(composition, floors)
    if sanitary is None:
        not_generated.append(
            CadDisciplineOmission(
                discipline="sanitary",
                status="NOT_GENERATED",
                reason="No sanitary fixtures/routes exist in the DrawingSet.",
            )
        )
    else:
        files.append(sanitary)
    structural = _structural_contract(composition, validation)
    if structural is None:
        not_generated.append(
            CadDisciplineOmission(
                discipline="structural",
                status="NOT_GENERATED",
                reason="No source-proven structural model exists; a synthetic structural drawing is forbidden.",
            )
        )
    else:
        files.append(structural)

    floor_rows = _rows(composition.get("floors"))
    rooms = [room for floor in floor_rows for room in _rows(floor.get("rooms"))]
    openings = [row for floor in floor_rows for row in _rows(floor.get("openings"))]
    devices = _rows(composition.get("devices"))
    fixtures = _rows(composition.get("fixtures"))
    routes = _rows(composition.get("routes"))
    exact_ids = {
        "rooms": _semantic_ids(rooms, "id"),
        "openings": _semantic_ids(openings, "id"),
        "circuits": _semantic_ids(devices, "circuit_id"),
        "fixtures": _semantic_ids(fixtures, "fixture_id", "plumbing_fixture_id", "id"),
        "routes": _semantic_ids(routes, "source_route_id", "route_id"),
    }
    truth = CadTruthManifest(
        schema=TRUTH_MANIFEST_SCHEMA,
        lineage=lineage,
        drawing_model_hash=str(payload.get("model_hash") or ""),
        exact_id_sets=exact_ids,
        exact_counts={key: len(values) for key, values in exact_ids.items()},
        coordinate_tolerance_mm=1.0,
        money_tolerance_thb=0.01,
        source_status=str(payload.get("source_status") or "needs_engineer_input"),
    )
    return CadPackageContract(
        schema=SCHEMA,
        lineage=lineage,
        drawing_model_hash=str(payload.get("model_hash") or ""),
        source_status=str(payload.get("source_status") or "needs_engineer_input"),
        coordinate_system=CadCoordinateContract(
            units="millimeters",
            x_axis="EAST",
            y_axis="NORTH",
            origin=(0.0, 0.0, 0.0),
            orientation=normalized_orientation,
            building_rotation_deg=_ORIENTATION_ROTATION[normalized_orientation],
            source_status=source_status,
        ),
        files=tuple(files),
        not_generated=tuple(not_generated),
        truth_manifest=truth,
        unsupported_capabilities=("HVAC", "FIRE_PROTECTION", "GEOTECHNICAL"),
        required_package_files=(
            "manifest.json",
            "cross-artifact-trace.json",
            "standards-report.json",
            "assumptions-and-gaps.pdf",
            "SCAFFOLD.dws",
            "plot-styles/SCAFFOLD-MONO.ctb",
        ),
    )
