"""
SCAFFOLD Canonical Artifact IR (CAIR) Schema v1.1
===================================================
Single source of truth for all artifact generation pipelines.

Every dataclass is frozen (immutable) to guarantee round-trip
determinism. All types use ``from __future__ import annotations``
for forward reference support.

Reference: SCAFFOLD Artifact Golden Test Strategy v1.1, sections 3.2 + 11.1
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Optional


# ═══════════════════════════════════════════════════════════════════════════
# Top-level CAIR
# ═══════════════════════════════════════════════════════════════════════════


@dataclass(frozen=True)
class CoordinateSystem:
    """Coordinate system metadata for the building project."""

    origin_type: str  # "building" | "floor"
    axis_convention: str  # "right_hand_z_up"
    units: str  # "mm"


@dataclass(frozen=True)
class RevisionChain:
    """Tracks derivation history of a CAIR instance."""

    parent_ir_id: Optional[str]
    revision_index: int
    derivation_diff: tuple[tuple[str, object], ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class TolerancePolicy:
    """Numeric tolerance and rounding configuration."""

    geometry_mm: float = 1.0
    currency_thb: float = 0.01
    area_sqm: float = 0.01
    rounding_policy: str = "bankers"


@dataclass(frozen=True)
class CanonicalArtifactIR:
    """Top-level Canonical Artifact Intermediate Representation.

    Aggregates all discipline-specific IRs into a single immutable
    structure.
    """

    # ── Metadata (v1.1 additions) ──────────────────────────────────────
    ir_version: str  # "1.1"
    generator_version: str
    seed: int
    generated_at: str  # ISO 8601 UTC
    brief_hash: str  # SHA-256
    brief_text: str  # v1.1: canonical normalized text
    brief_language: str  # v1.1: "th", "en"
    coordinate_system: CoordinateSystem  # v1.1
    revision_chain: RevisionChain  # v1.1
    unresolved_fields: tuple[str, ...]  # v1.1
    must_ask_questions: tuple[str, ...]  # v1.1
    tolerance_policy: TolerancePolicy  # v1.1
    catalog_snapshot_hash: str  # v1.1
    currency_code: str  # v1.1: default "THB"

    # ── Discipline IRs ──────────────────────────────────────────────────
    spatial_ir: SpatialIR
    component_ir: ComponentIR
    load_ir: LoadIR
    boq_ir: BoqIR
    report_ir: ReportIR
    engineering_ir: EngineeringIR


# ═══════════════════════════════════════════════════════════════════════════
# Spatial IR
# ═══════════════════════════════════════════════════════════════════════════


@dataclass(frozen=True)
class Point3D:
    x: float  # mm
    y: float  # mm
    z: float  # mm


@dataclass(frozen=True)
class Opening:
    opening_id: str
    opening_type: str  # "door" | "window"
    width_mm: float
    height_mm: float
    sill_height_mm: float
    wall_ref: str
    position_ratio: float  # 0.0–1.0 along wall length


@dataclass(frozen=True)
class Wall:
    wall_id: str
    start: Point3D
    end: Point3D
    thickness_mm: float
    wall_type: str  # "exterior" | "interior"
    openings: tuple[Opening, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Room:
    room_id: str
    room_code: str  # e.g. "R-01"
    room_type: str  # "living_room", "bedroom", "kitchen", "bathroom", "hallway"
    floor_number: int
    area_sqm: float
    walls: tuple[Wall, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Floor:
    floor_id: str
    floor_number: int
    name: str
    elevation_mm: float
    rooms: tuple[Room, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class SpatialIR:
    floors: tuple[Floor, ...] = field(default_factory=tuple)


# ═══════════════════════════════════════════════════════════════════════════
# Component IR
# ═══════════════════════════════════════════════════════════════════════════


@dataclass(frozen=True)
class Component:
    component_id: str
    object_type: str  # e.g. "light_fixture", "outlet", "switch", "ac_unit"
    room_id: str
    source: str  # "brief" | "template" | "default"
    confidence: str  # "high" | "medium" | "low"
    discipline: str  # "arch" | "elec" | "plumb" | "structural"
    quantity: int = 1
    description: str = ""
    catalog_item_id: Optional[str] = None
    unit_price_thb: float = 0.0
    installation_method: str = ""
    notes: str = ""


@dataclass(frozen=True)
class ComponentIR:
    components: tuple[Component, ...] = field(default_factory=tuple)

    @property
    def by_source(self) -> dict[str, list[Component]]:
        result: dict[str, list[Component]] = {}
        for c in self.components:
            result.setdefault(c.source, []).append(c)
        return result

    @property
    def by_discipline(self) -> dict[str, list[Component]]:
        result: dict[str, list[Component]] = {}
        for c in self.components:
            result.setdefault(c.discipline, []).append(c)
        return result


# ═══════════════════════════════════════════════════════════════════════════
# Load IR
# ═══════════════════════════════════════════════════════════════════════════


@dataclass(frozen=True)
class Load:
    load_id: str
    load_type: str  # "lighting", "convenience_outlet", "ac", "water_heater", "pump"
    room_id: str
    component_id: str
    nominal_w: float
    quantity: int = 1
    demand_factor: float = 1.0
    load_category: str = "general"  # "lighting" | "power" | "hvac" | "special"


@dataclass(frozen=True)
class Circuit:
    circuit_id: str
    circuit_number: int
    circuit_type: str  # "lighting", "power", "ac", "special"
    voltage_v: float = 220.0
    phases: int = 1
    connected_load_ids: tuple[str, ...] = field(default_factory=tuple)
    total_demand_w: float = 0.0


@dataclass(frozen=True)
class LoadSummary:
    total_connected_w: float
    total_demand_w: float
    total_apparent_va: float
    total_ac_btu: float
    lighting_load_w: float
    power_load_w: float
    hvac_load_w: float
    special_load_w: float


@dataclass(frozen=True)
class LoadAuditTrail:
    generated_by: str
    calculation_method: str
    assumptions: tuple[str, ...] = field(default_factory=tuple)
    warnings: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class LoadIR:
    loads: tuple[Load, ...] = field(default_factory=tuple)
    circuits: tuple[Circuit, ...] = field(default_factory=tuple)
    summary: Optional[LoadSummary] = None
    audit_trail: Optional[LoadAuditTrail] = None


# ═══════════════════════════════════════════════════════════════════════════
# BOQ IR
# ═══════════════════════════════════════════════════════════════════════════


@dataclass(frozen=True)
class BoqItem:
    item_id: str
    section: str  # "structural", "architectural", "electrical", "plumbing", "finishing"
    description_th: str
    description_en: str
    unit: str  # "ea", "m", "sqm", "set", "lump_sum"
    quantity: float
    unit_price_thb: float
    total_price_thb: float
    discipline: str
    notes: str = ""


@dataclass(frozen=True)
class BoqIR:
    items: tuple[BoqItem, ...] = field(default_factory=tuple)
    section_totals: tuple[tuple[str, float], ...] = field(default_factory=tuple)
    grand_total_thb: float = 0.0
    currency_code: str = "THB"


# ═══════════════════════════════════════════════════════════════════════════
# Report IR
# ═══════════════════════════════════════════════════════════════════════════


@dataclass(frozen=True)
class ReportSection:
    section_id: str
    title_th: str
    title_en: str
    content_markdown: str
    sort_order: int = 0


@dataclass(frozen=True)
class ComplianceNote:
    regulation_ref: str
    status: str  # "compliant" | "non_compliant" | "needs_review"
    detail: str = ""


@dataclass(frozen=True)
class SignOffData:
    engineer_name: str
    engineer_license: str
    signed_at: Optional[str] = None  # ISO 8601


@dataclass(frozen=True)
class ReportMetadata:
    project_name: str
    document_number: str
    revision: str
    prepared_by: str
    reviewed_by: str
    date_issued: str  # ISO 8601


@dataclass(frozen=True)
class ReportIR:
    sections: tuple[ReportSection, ...] = field(default_factory=tuple)
    compliance_notes: tuple[ComplianceNote, ...] = field(default_factory=tuple)
    sign_off_data: Optional[SignOffData] = None
    metadata: Optional[ReportMetadata] = None


# ═══════════════════════════════════════════════════════════════════════════
# Engineering IR
# ═══════════════════════════════════════════════════════════════════════════


@dataclass(frozen=True)
class EngineeringIR:
    floor_to_floor_m: float = 3.0
    ceiling_height_m: float = 2.7
    wall_exterior_mm: int = 200
    wall_interior_mm: int = 100
    slab_thickness_mm: int = 150
    beam_size_mm: str = "200x400"
    column_size_mm: str = "200x200"
    foundation_type: str = "strip_footing"
    roof_type: str = "gable_roof"
    roof_pitch_deg: float = 30.0
    concrete_grade: str = "fc24"
    steel_grade: str = "SD40"
    seismic_zone: int = 1
    wind_zone: int = 2
    soil_bearing_capacity_kpa: float = 120.0
    design_life_years: int = 50
    building_height_m: float = 6.0
    building_area_sqm: float = 0.0
    total_livable_area_sqm: float = 0.0
    notes: str = ""
