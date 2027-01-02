"""
Base Generator — Abstract class for all document generators
=============================================================
All generators (BOQ XLSX, PDF, DXF, LSP) inherit from BaseGenerator
and implement the `generate()` method. Common header/footer, audit
tagging, and disclaimer logic is shared here.

อ้างอิง: วสท. มาตรฐานงานเอกสาร
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    pass


def source_feature_flag(value: Any, *, field_name: str) -> bool:
    """Read a scalar or provenance leaf without treating false leaves as true."""
    if isinstance(value, dict):
        if "value" not in value:
            raise ValueError(f"{field_name} requires a boolean source value")
        value = value["value"]
    if value is None:
        return False
    if not isinstance(value, bool):
        raise ValueError(f"{field_name} requires a boolean source value")
    return value


@dataclass
class DXFDeviceInput:
    id: uuid.UUID
    device_type: str
    mounting: str
    x_mm: float
    y_mm: float
    z_mm: float | None = None
    label: str | None = None
    floor_number: int | None = None
    source_status: str = "needs_data"
    topology_device_id: str | None = None
    semantic_type: str | None = None
    circuit_id: str | None = None
    circuit_no: int | None = None
    phase: str | None = None
    breaker_a: float | None = None
    wire_size_mm2: float | None = None
    conductor_count: int | None = None
    ground_wire_mm2: float | None = None
    load_va: float | None = None
    description: str | None = None
    load_type: str | None = None
    poles: int | None = None
    current_a: float | None = None
    breaker_type: str | None = None
    ic_ka: float | None = None
    demand_factor: float | None = None
    demand_load_va: float | None = None
    wire_label: str | None = None
    conduit_label: str | None = None
    conduit_size_mm: float | None = None
    route_length_m: float | None = None
    voltage_drop_pct: float | None = None
    rcd_type: str | None = None
    requires_rcd: bool | None = None
    room_id: str | None = None
    host_wall_segment_id: str | None = None
    mounting_height_mm: float | None = None
    catalog_ref: str | None = None
    properties: dict[str, Any] = field(default_factory=dict)
    source_ref: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DXFDeviceInput:
        return cls(
            id=uuid.UUID(str(data["id"])),
            device_type=str(data["device_type"]),
            mounting=str(data["mounting"]),
            x_mm=float(data["x_mm"]),
            y_mm=float(data["y_mm"]),
            z_mm=float(data["z_mm"]) if data.get("z_mm") is not None else None,
            label=str(data["label"]) if data.get("label") is not None else None,
            floor_number=int(data["floor_number"])
            if data.get("floor_number") is not None
            else None,
            source_status=str(data.get("source_status") or "needs_data"),
            topology_device_id=(
                str(data["topology_device_id"])
                if data.get("topology_device_id") is not None
                else None
            ),
            semantic_type=(
                str(data["semantic_type"])
                if data.get("semantic_type") is not None
                else None
            ),
            circuit_id=(
                str(data["circuit_id"]) if data.get("circuit_id") is not None else None
            ),
            circuit_no=(
                int(data["circuit_no"])
                if data.get("circuit_no") is not None
                else None
            ),
            phase=str(data["phase"]) if data.get("phase") is not None else None,
            breaker_a=(
                float(data["breaker_a"]) if data.get("breaker_a") is not None else None
            ),
            wire_size_mm2=(
                float(data["wire_size_mm2"])
                if data.get("wire_size_mm2") is not None
                else None
            ),
            conductor_count=(
                int(data["conductor_count"])
                if data.get("conductor_count") is not None
                else None
            ),
            ground_wire_mm2=(
                float(data["ground_wire_mm2"])
                if data.get("ground_wire_mm2") is not None
                else None
            ),
            load_va=(
                float(data["load_va"]) if data.get("load_va") is not None else None
            ),
            description=(
                str(data["description"])
                if data.get("description") is not None
                else None
            ),
            load_type=(
                str(data["load_type"])
                if data.get("load_type") is not None
                else None
            ),
            poles=int(data["poles"]) if data.get("poles") is not None else None,
            current_a=(
                float(data["current_a"])
                if data.get("current_a") is not None
                else None
            ),
            breaker_type=(
                str(data["breaker_type"])
                if data.get("breaker_type") is not None
                else None
            ),
            ic_ka=float(data["ic_ka"]) if data.get("ic_ka") is not None else None,
            demand_factor=(
                float(data["demand_factor"])
                if data.get("demand_factor") is not None
                else None
            ),
            demand_load_va=(
                float(data["demand_load_va"])
                if data.get("demand_load_va") is not None
                else None
            ),
            wire_label=(
                str(data["wire_label"])
                if data.get("wire_label") is not None
                else None
            ),
            conduit_label=(
                str(data["conduit_label"])
                if data.get("conduit_label") is not None
                else None
            ),
            conduit_size_mm=(
                float(data["conduit_size_mm"])
                if data.get("conduit_size_mm") is not None
                else None
            ),
            route_length_m=(
                float(data["route_length_m"])
                if data.get("route_length_m") is not None
                else None
            ),
            voltage_drop_pct=(
                float(data["voltage_drop_pct"])
                if data.get("voltage_drop_pct") is not None
                else None
            ),
            rcd_type=(
                str(data["rcd_type"])
                if data.get("rcd_type") is not None
                else None
            ),
            requires_rcd=(
                bool(data["requires_rcd"])
                if data.get("requires_rcd") is not None
                else None
            ),
            room_id=str(data["room_id"]) if data.get("room_id") is not None else None,
            host_wall_segment_id=(
                str(data["host_wall_segment_id"])
                if data.get("host_wall_segment_id") is not None
                else None
            ),
            mounting_height_mm=(
                float(data["mounting_height_mm"])
                if data.get("mounting_height_mm") is not None
                else None
            ),
            catalog_ref=(
                str(data["catalog_ref"])
                if data.get("catalog_ref") is not None
                else None
            ),
            properties=dict(data.get("properties", {})),
            source_ref=dict(data.get("source_ref", {})),
        )


@dataclass
class DXFFixtureInput:
    id: uuid.UUID
    fixture_type: str
    x_mm: float
    y_mm: float
    rotation_deg: float = 0.0
    floor_number: int | None = None
    room_id: str | None = None
    plumbing_fixture_id: str | None = None
    catalog_ref: str | None = None
    supply_type: str | None = None
    drain_size_mm: float | None = None
    supply_size_mm: float | None = None
    vent_size_mm: float | None = None
    dfu: float | None = None
    wsfu: float | None = None
    slope_label: str | None = None
    source_status: str = "needs_data"
    source_ref: dict[str, Any] = field(default_factory=dict)
    fixture_id: str | None = None
    presentation: dict[str, Any] = field(default_factory=dict)
    # Selected-product record of this exact point. See sanitary_installation_evidence.
    installation_evidence: Any = None

    def __post_init__(self) -> None:
        from app.services.generators.sanitary_fixture_presentation import resolve_fixture_presentation

        self.presentation = resolve_fixture_presentation(
            self.fixture_type, {"presentation": self.presentation, "rotation_deg": self.rotation_deg}
        )
        self.rotation_deg = float(self.presentation["rotation_deg"])

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DXFFixtureInput:
        return cls(
            id=uuid.UUID(str(data["id"])),
            fixture_type=str(data["fixture_type"]),
            x_mm=float(data["x_mm"]),
            y_mm=float(data["y_mm"]),
            rotation_deg=float(data.get("rotation_deg", 0.0)),
            floor_number=(
                int(data["floor_number"])
                if data.get("floor_number") is not None
                else None
            ),
            room_id=str(data["room_id"]) if data.get("room_id") is not None else None,
            plumbing_fixture_id=(
                str(data["plumbing_fixture_id"])
                if data.get("plumbing_fixture_id") is not None
                else None
            ),
            catalog_ref=(
                str(data["catalog_ref"])
                if data.get("catalog_ref") is not None
                else None
            ),
            supply_type=(
                str(data["supply_type"])
                if data.get("supply_type") is not None
                else None
            ),
            drain_size_mm=(
                float(data["drain_size_mm"])
                if data.get("drain_size_mm") is not None
                else None
            ),
            supply_size_mm=(
                float(data["supply_size_mm"])
                if data.get("supply_size_mm") is not None
                else None
            ),
            vent_size_mm=(
                float(data["vent_size_mm"])
                if data.get("vent_size_mm") is not None
                else None
            ),
            dfu=float(data["dfu"]) if data.get("dfu") is not None else None,
            wsfu=float(data["wsfu"]) if data.get("wsfu") is not None else None,
            slope_label=(
                str(data["slope_label"])
                if data.get("slope_label") is not None
                else None
            ),
            source_status=str(data.get("source_status") or "needs_data"),
            source_ref=dict(data.get("source_ref", {})),
            fixture_id=(
                str(data["fixture_id"]) if data.get("fixture_id") is not None else None
            ),
            presentation=dict(data.get("presentation") or {}),
            installation_evidence=data.get("installation_evidence"),
        )


@dataclass
class DXFRouteInput:
    route_id: uuid.UUID
    route_type: str
    diameter_mm: float
    slope_percent: float | None
    vertices: list[dict[str, Any]]
    source_route_id: str | None = None
    floor_number: int | None = None
    material: str | None = None
    label: str | None = None
    fixture_id: str | None = None
    direction_label: str | None = None
    start_floor_number: int | None = None
    end_floor_number: int | None = None
    source_status: str = "needs_data"
    source_ref: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DXFRouteInput:
        return cls(
            route_id=uuid.UUID(str(data["route_id"])),
            route_type=str(data["route_type"]),
            diameter_mm=float(data["diameter_mm"]),
            slope_percent=float(data["slope_percent"])
            if data.get("slope_percent") is not None
            else None,
            vertices=list(data.get("vertices", [])),
            source_route_id=str(data.get("source_route_id") or data["route_id"]),
            floor_number=int(data["floor_number"])
            if data.get("floor_number") is not None
            else None,
            material=str(data["material"])
            if data.get("material") is not None
            else None,
            label=str(data["label"]) if data.get("label") is not None else None,
            fixture_id=str(data["fixture_id"])
            if data.get("fixture_id") is not None
            else None,
            direction_label=(
                str(data["direction_label"])
                if data.get("direction_label") is not None
                else None
            ),
            start_floor_number=(
                int(data["start_floor_number"])
                if data.get("start_floor_number") is not None
                else None
            ),
            end_floor_number=(
                int(data["end_floor_number"])
                if data.get("end_floor_number") is not None
                else None
            ),
            source_status=str(data.get("source_status") or "needs_data"),
            source_ref=dict(data.get("source_ref", {})),
        )


@dataclass
class DXFFloorInput:
    floor_id: uuid.UUID
    floor_number: int
    level_z_mm: float
    footprint: list[tuple[float, float]]
    rooms: list[dict[str, Any]]
    wall_segments: list[dict[str, Any]]
    openings: list[dict[str, Any]]
    slab_thickness_mm: float | None = None
    floor_plate_source: dict[str, object] | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DXFFloorInput:
        profile = data.get("floor_plate_source")
        if profile is not None and not isinstance(profile, dict):
            raise ValueError("FLOOR_PLATE_SOURCE: expected a floor profile mapping")
        return cls(
            floor_id=uuid.UUID(str(data["floor_id"])),
            floor_number=int(data["floor_number"]),
            level_z_mm=float(data["level_z_mm"]),
            footprint=[
                (float(pt[0]), float(pt[1])) for pt in data.get("footprint", [])
            ],
            rooms=list(data.get("rooms", [])),
            wall_segments=list(data.get("wall_segments", [])),
            openings=list(data.get("openings", [])),
            slab_thickness_mm=(
                float(data["slab_thickness_mm"])
                if data.get("slab_thickness_mm") is not None
                else None
            ),
            floor_plate_source=deepcopy(profile),
        )


@dataclass
class DXFSiteBoundaryInput:
    vertices: list[tuple[float, float]]
    road_frontage_edges: list[tuple[int, int]] = field(default_factory=list)
    road_frontages: list[dict[str, Any]] = field(default_factory=list)
    utility_connections: list[dict[str, Any]] = field(default_factory=list)
    access_points: list[dict[str, Any]] = field(default_factory=list)
    drainage_routes: list[dict[str, Any]] = field(default_factory=list)
    setback_rules: dict[str, float] = field(default_factory=dict)
    source_status: str = "needs_data"
    source_ref: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DXFSiteBoundaryInput:
        return cls(
            vertices=[(float(pt[0]), float(pt[1])) for pt in data.get("vertices", [])],
            road_frontage_edges=[
                (int(edge[0]), int(edge[1]))
                for edge in data.get("road_frontage_edges", [])
            ],
            road_frontages=[
                dict(item)
                for item in data.get("road_frontages", [])
                if isinstance(item, dict)
            ],
            utility_connections=[
                dict(item)
                for item in data.get("utility_connections", [])
                if isinstance(item, dict)
            ],
            access_points=[
                dict(item)
                for item in data.get("access_points", [])
                if isinstance(item, dict)
            ],
            drainage_routes=[
                dict(item)
                for item in data.get("drainage_routes", [])
                if isinstance(item, dict)
            ],
            setback_rules={
                str(key): float(rule)
                for key, rule in dict(data.get("setback_rules", {})).items()
                if isinstance(rule, (int, float))
            },
            source_status=str(data.get("source_status") or "needs_data"),
            source_ref=dict(data.get("source_ref", {})),
        )


@dataclass
class DXFRoofInput:
    planes: list[dict[str, Any]]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DXFRoofInput:
        return cls(planes=list(data.get("planes", [])))


@dataclass
class DXFFootingInput:
    footings: list[dict[str, Any]]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DXFFootingInput:
        return cls(footings=list(data.get("footings", [])))


@dataclass
class DXFSectionLineInput:
    section_id: str
    start_x_mm: float
    start_y_mm: float
    end_x_mm: float
    end_y_mm: float
    view_direction: str
    source_status: str = "needs_data"
    source_ref: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DXFSectionLineInput:
        return cls(
            section_id=str(data["section_id"]),
            start_x_mm=float(data["start_x_mm"]),
            start_y_mm=float(data["start_y_mm"]),
            end_x_mm=float(data["end_x_mm"]),
            end_y_mm=float(data["end_y_mm"]),
            view_direction=str(data.get("view_direction") or "unspecified"),
            source_status=str(data.get("source_status") or "needs_data"),
            source_ref=dict(data.get("source_ref", {})),
        )


@dataclass
class DXFColumnInput:
    id: uuid.UUID
    floor_id: uuid.UUID
    column_label: str
    x_mm: float
    y_mm: float
    width_mm: float
    depth_mm: float
    height_mm: float
    source_status: str
    source_ref: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DXFColumnInput:
        return cls(
            id=uuid.UUID(str(data["id"])), floor_id=uuid.UUID(str(data["floor_id"])),
            column_label=str(data["column_label"]),
            x_mm=data["x_mm"], y_mm=data["y_mm"], width_mm=data["width_mm"],
            depth_mm=data["depth_mm"], height_mm=data["height_mm"],
            source_status=str(data.get("source_status") or "needs_data"),
            source_ref=deepcopy(data.get("source_ref", {})),
        )


@dataclass
class DXFCompositionInput:
    building_id: uuid.UUID
    profile: str
    floor_count: int
    stair_shaft: dict[str, Any] | None
    riser_zones: list[dict[str, Any]]
    source_status: str
    floors: list[DXFFloorInput] = field(default_factory=list)
    devices: list[DXFDeviceInput] = field(default_factory=list)
    fixtures: list[DXFFixtureInput] = field(default_factory=list)
    routes: list[DXFRouteInput] = field(default_factory=list)
    site_boundary: DXFSiteBoundaryInput | None = None
    roof: DXFRoofInput | None = None
    footings: DXFFootingInput | None = None
    section_lines: list[DXFSectionLineInput] = field(default_factory=list)
    stair_shafts: list[dict[str, Any]] = field(default_factory=list)
    columns: list[DXFColumnInput] = field(default_factory=list)

    @property
    def stair_sources(self) -> list[dict[str, Any]]:
        """Read the plural contract, accepting the previous singular transport."""
        return self.stair_shafts or ([self.stair_shaft] if self.stair_shaft is not None else [])

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DXFCompositionInput:
        sb = data.get("site_boundary")
        rf = data.get("roof")
        ft = data.get("footings")
        stairs = deepcopy(data.get("stair_shafts", []))
        legacy_stair = deepcopy(data.get("stair_shaft"))
        if legacy_stair is None and stairs:
            legacy_stair = deepcopy(stairs[0])
        elif legacy_stair is not None and not stairs:
            stairs = [deepcopy(legacy_stair)]
        return cls(
            building_id=uuid.UUID(str(data["building_id"])),
            profile=str(data["profile"]),
            floor_count=int(data["floor_count"]),
            stair_shaft=legacy_stair,
            riser_zones=list(data.get("riser_zones", [])),
            source_status=str(data["source_status"]),
            floors=[DXFFloorInput.from_dict(f) for f in data.get("floors", [])],
            devices=[DXFDeviceInput.from_dict(d) for d in data.get("devices", [])],
            fixtures=[DXFFixtureInput.from_dict(f) for f in data.get("fixtures", [])],
            routes=[DXFRouteInput.from_dict(r) for r in data.get("routes", [])],
            site_boundary=DXFSiteBoundaryInput.from_dict(sb)
            if sb is not None
            else None,
            roof=DXFRoofInput.from_dict(rf) if rf is not None else None,
            footings=DXFFootingInput.from_dict(ft) if ft is not None else None,
            section_lines=[
                DXFSectionLineInput.from_dict(row)
                for row in data.get("section_lines", [])
            ],
            stair_shafts=stairs,
            columns=[DXFColumnInput.from_dict(row) for row in data.get("columns", [])],
        )


@dataclass
class GeneratorInput:
    """Input data for a single document generation request.

    Each dict in ``boq_items`` may include:
        - discipline (str)
        - section (str)
        - description (str)
        - quantity (float)
        - unit (str)
        - unit_price_thb (float)
        - total_price_thb (float)
        - quantity_trace (dict, optional): Traceability info mapping quantity
          sources, e.g. ``{"living_room_wall": 45.0, "master_bedroom_wall": 30.0}``.
          When present, BOQ generators should include a "Trace" column.
    """

    project_id: uuid.UUID
    project_name: str
    project_code: str
    design_run_id: uuid.UUID
    spec_version: int
    spec_id: uuid.UUID | None = None
    export_id: uuid.UUID | None = None
    rooms: list[dict[str, Any]] = field(default_factory=list)
    calc_results: dict[str, Any] = field(default_factory=dict)
    boq_items: list[dict[str, Any]] = field(default_factory=list)
    has_solar: bool = False
    has_ev: bool = False
    spec_json: dict[str, Any] = field(default_factory=dict)
    dxf_composition: DXFCompositionInput | None = None
    geometry_data: Any | None = None  # GeometryData from DB loader (construction-grade)
    document_contracts: dict[str, Any] = field(default_factory=dict)
    document_contract: dict[str, Any] | None = None
    house_ledger: dict[str, Any] = field(default_factory=dict)
    house_manifest: dict[str, Any] = field(default_factory=dict)
    mep_design_basis: dict[str, Any] = field(default_factory=dict)

    drawing_index_files: tuple[tuple[str, str], ...] = ()
    drawing_index_sheets: dict[str, int | None] = field(default_factory=dict)
    design_source_time: datetime | None = None
    # The files that this Run issued before X2. Only X2 opens them.
    issued_files: dict[str, bytes] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GeneratorInput:
        """Create from a flat dict (e.g. from API payload)."""
        dxf_comp = data.get("dxf_composition")
        if isinstance(dxf_comp, dict):
            dxf_comp = DXFCompositionInput.from_dict(dxf_comp)
        elif dxf_comp is not None and not isinstance(dxf_comp, DXFCompositionInput):
            # Fallback/ignore if type is weird
            dxf_comp = None

        return cls(
            project_id=uuid.UUID(str(data["project_id"])),
            project_name=str(data.get("project_name", "")),
            project_code=str(data.get("project_code", "")),
            design_run_id=uuid.UUID(str(data["design_run_id"])),
            spec_version=int(data.get("spec_version", 1)),
            spec_id=(
                uuid.UUID(str(data["spec_id"]))
                if data.get("spec_id") is not None
                else None
            ),
            export_id=(
                uuid.UUID(str(data["export_id"]))
                if data.get("export_id") is not None
                else None
            ),
            rooms=list(data.get("rooms", [])),
            calc_results=dict(data.get("calc_results", {})),
            boq_items=list(data.get("boq_items", [])),
            has_solar=source_feature_flag(data.get("has_solar", False), field_name="has_solar"),
            has_ev=source_feature_flag(data.get("has_ev", False), field_name="has_ev"),
            spec_json=dict(data.get("spec_json", {})),
            dxf_composition=dxf_comp,
            geometry_data=data.get("geometry_data"),
            document_contracts=dict(data.get("document_contracts") or {}),
            document_contract=(
                dict(data["document_contract"])
                if isinstance(data.get("document_contract"), dict)
                else None
            ),
            house_ledger=dict(data.get("house_ledger") or {}),
            house_manifest=dict(data.get("house_manifest") or {}),
            mep_design_basis=dict(data.get("mep_design_basis") or {}),
            design_source_time=(
                datetime.fromisoformat(str(data["design_source_time"]))
                if data.get("design_source_time") is not None else None
            ),
        )


def required_generator_lineage(input_data: GeneratorInput) -> dict[str, str]:
    """Return immutable workbook lineage or fail before bytes are generated."""
    if input_data.spec_id is None:
        raise ValueError(
            "GeneratorInput.spec_id is required for verifiable document generation"
        )
    return {
        "project_id": str(input_data.project_id),
        "spec_id": str(input_data.spec_id),
        "design_run_id": str(input_data.design_run_id),
    }


@dataclass
class GeneratorResult:
    """Result of a single document generation."""

    document_code: str
    document_name: str
    file_format: str
    content: bytes
    file_size_bytes: int
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseGenerator(ABC):
    """Abstract base generator for all document types."""

    @abstractmethod
    def document_code(self) -> str:
        """Return the unique document code (e.g. 'BOQ-ARCH', 'STR-CALC')."""
        ...

    @abstractmethod
    def document_name(self) -> str:
        """Return the human-readable document name in Thai/English."""
        ...

    @abstractmethod
    def file_format(self) -> str:
        """Return the file format extension (e.g. 'xlsx', 'pdf', 'dxf', 'lsp')."""
        ...

    def get_common_header(
        self,
        project_name: str,
        project_code: str,
        design_run_id: uuid.UUID,
        spec_version: int,
    ) -> dict[str, Any]:
        """Return common header metadata for all documents.

        Includes project info, generation timestamp, audit tag, and spec version.
        """
        from app.services.generators.artifact_render import render_source_time
        from app.services.generators.document_labels import short_ids

        return {
            "project_name": short_ids(project_name),
            "project_code": short_ids(project_code),
            "generated_at": render_source_time().isoformat(),
            "spec_version": spec_version,
            "run_id": str(design_run_id),
            "audit_tag": (
                f"SCAFFOLD-RUN:{project_code}:v{spec_version}:run-{design_run_id}"
            ),
        }

    def get_disclaimer(self) -> str:
        """Return Thai disclaimer text for all documents.

        "เอกสารนี้จัดทำโดยระบบ SCAFFOLD — ยังไม่ได้รับการรับรองจากวิศวกรผู้มีใบอนุญาต"
        """
        return "เอกสารนี้จัดทำโดยระบบ SCAFFOLD — ยังไม่ได้รับการรับรองจากวิศวกรผู้มีใบอนุญาต"

    def is_preliminary(self, spec_json: dict[str, Any]) -> bool:
        """Check if the spec is at a preliminary LOD (< 300).

        Returns True if LOD is less than 300 or not specified (default 100).
        Returns False when LOD >= 300.
        """
        lod = spec_json.get("lod_level", 100)
        if isinstance(lod, (int, float)) and lod >= 300:
            return False
        return True

    @staticmethod
    def _compute_source_status(
        required_checks: dict[str, bool],
        geo: Any | None = None,
        required_source_tables: tuple[str, ...] = (),
    ) -> str:
        """Compute source_status based on required data availability.

        Args:
            required_checks: dict of check_name → bool (True if present).
            geo: optional GeometryData (used for DB-derived source_status).

        Returns:
            "verified" — all required data present with non-zero coords
            "needs_data" — required data absent (or DB says needs_data)
            "preliminary" — some data present but no DB verification
        """
        for key, present in required_checks.items():
            if not present:
                return "needs_data"

        # A document must be gated by the source tables it consumes. A missing
        # sanitary route must not downgrade a complete roof or foundation.
        if geo is not None and required_source_tables:
            table_statuses = getattr(geo, "db_row_statuses", {})
            is_db_backed = bool(getattr(geo, "is_db_backed", False))
            has_complete_scope = isinstance(table_statuses, dict) and all(
                table in table_statuses for table in required_source_tables
            )
            if is_db_backed and not has_complete_scope:
                return "needs_data"
            if has_complete_scope:
                scoped_statuses = [
                    str(table_statuses[table]) for table in required_source_tables
                ]
                if scoped_statuses:
                    trusted = {
                        "engineer_verified",
                        "verified",
                    }
                    preliminary = {
                        "user_provided",
                        "derived_preliminary",
                        "preliminary",
                        "profile_default",
                        "calculated",
                    }
                    if any(status == "needs_data" for status in scoped_statuses):
                        return "needs_data"
                    if any(
                        status not in trusted | preliminary
                        for status in scoped_statuses
                    ):
                        return "needs_data"
                    if all(status in trusted for status in scoped_statuses):
                        return "verified"
                    return "preliminary"

        # Backward-compatible fallback for spec fixtures and generators that
        # have not declared document-scoped source tables yet.
        if geo is not None and hasattr(geo, "source_status"):
            if geo.source_status == "needs_data":
                return "needs_data"
        # If DB says verified AND all checks pass → verified
        if (
            geo is not None
            and hasattr(geo, "source_status")
            and geo.source_status == "verified"
        ):
            return "verified"
        return "preliminary"

    @abstractmethod
    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate the document from input data.

        Args:
            input_data: All data needed for generation.

        Returns:
            GeneratorResult with the binary content and metadata.
        """
        ...
