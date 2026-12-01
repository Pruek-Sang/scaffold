"""
Discipline Runtime Models — Phase 4
====================================
Project-scoped discipline runtime tables in the `bim` schema:

  - ElectricalLoad         — Per-room electrical loads
  - ElectricalCircuit      — Grouped circuits
  - ElectricalCircuitLoad  — Junction: circuit ↔ load
  - PlumbingFixture        — Per-room plumbing fixtures
  - PlumbingSegment        — Pipe network edges
  - StructuralElement      — Beams, columns, slabs
  - SolarComponent         — Panels, inverters, mounting

Design:
  - All tables are project-scoped (have project_id FK).
  - All tables have room_id FK (room-level granularity) and floor_id FK
    (denormalized per ADR-011 for query convenience).
  - design_run_id is a plain UUID column (no FK relationship) until Phase 5.
  - electrical_circuit_loads is a pure junction table — UUIDMixin only (no
    timestamps). All other discipline tables use TimestampMixin.
  - NO ORM-side cascade that bypasses DB RESTRICT — only cascade="all,
    delete-orphan" where the DB FK is ON DELETE CASCADE.
"""
import uuid
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import (
    ForeignKey,
    Boolean,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from typing import TYPE_CHECKING

from app.models.base import SQLAlchemyBase, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.run_results import DesignRun


class ElectricalLoad(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Electrical loads with floor ownership and an optional physical room.

    Each row represents a single load entry (e.g. lighting, receptacle,
    appliance). Site/stair/shared loads need not belong to a room.
    design_run_id is a plain UUID column
    (nullable) until Phase 5 creates bim.design_runs.
    """
    __tablename__ = "electrical_loads"
    __table_args__ = ({"schema": "bim"},)

    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    room_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.rooms.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    design_run_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), nullable=True, index=True
    )
    floor_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.floors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    load_type: Mapped[str] = mapped_column(String(50), nullable=False)
    catalog_ref: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True
    )
    quantity: Mapped[int] = mapped_column(
        Integer, server_default="1", nullable=False
    )
    source: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    load_code: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    connected_load_w: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    connected_load_va: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    demand_factor: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 4), nullable=True)
    demand_load_va: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    voltage_v: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 2), nullable=True)
    phase: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    power_factor: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 3), nullable=True)
    is_dedicated: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    requires_rcd: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    source_status: Mapped[str] = mapped_column(String(30), nullable=False, server_default="needs_data")
    properties: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default="{}")

    # Relationships
    circuits: Mapped[list["ElectricalCircuitLoad"]] = relationship(
        back_populates="electrical_load", cascade="all, delete-orphan"
    )
    design_run: Mapped[Optional["DesignRun"]] = relationship(
        foreign_keys=[design_run_id],
        primaryjoin="remote(DesignRun.id) == ElectricalLoad.design_run_id",
        uselist=False,
    )

    def __repr__(self) -> str:
        return (
            f"<ElectricalLoad id={self.id} "
            f"load_type={self.load_type} quantity={self.quantity}>"
        )


class ElectricalCircuit(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Grouped circuits.

    Each circuit aggregates one or more electrical loads via the
    electrical_circuit_loads junction table. breaker_amps and cable_spec
    define the circuit capacity and wiring requirement.
    """
    __tablename__ = "electrical_circuits"
    __table_args__ = ({"schema": "bim"},)

    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    room_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.rooms.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    design_run_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), nullable=True, index=True
    )
    floor_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.floors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    circuit_label: Mapped[str] = mapped_column(String(100), nullable=False)
    circuit_type: Mapped[str] = mapped_column(String(50), nullable=False)
    breaker_amps: Mapped[int] = mapped_column(Integer, nullable=False)
    cable_spec: Mapped[str] = mapped_column(String(100), nullable=False)
    panel_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    phase: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    poles: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    connected_load_va: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    demand_load_va: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    wire_size_mm2: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 3), nullable=True)
    ground_size_mm2: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 3), nullable=True)
    conduit_size_mm: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 2), nullable=True)
    conduit_fill_pct: Mapped[Optional[Decimal]] = mapped_column(Numeric(7, 3), nullable=True)
    conduit_within_limit: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    route_length_m: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    voltage_drop_pct: Mapped[Optional[Decimal]] = mapped_column(Numeric(7, 3), nullable=True)
    rcd_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    interrupting_capacity_ka: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2), nullable=True)
    source_status: Mapped[str] = mapped_column(String(30), nullable=False, server_default="needs_data")
    result_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default="{}")

    # Relationships
    loads: Mapped[list["ElectricalCircuitLoad"]] = relationship(
        back_populates="electrical_circuit", cascade="all, delete-orphan"
    )
    design_run: Mapped[Optional["DesignRun"]] = relationship(
        foreign_keys=[design_run_id],
        primaryjoin="remote(DesignRun.id) == ElectricalCircuit.design_run_id",
        uselist=False,
    )

    def __repr__(self) -> str:
        return (
            f"<ElectricalCircuit id={self.id} "
            f"circuit_label={self.circuit_label} circuit_type={self.circuit_type}>"
        )


class ElectricalCircuitLoad(UUIDMixin, SQLAlchemyBase):
    """
    Junction table linking circuits to loads.

    UK on (circuit_id, load_id) ensures a load is assigned to a circuit
    at most once. No timestamps — this is a pure many-to-many association.
    """
    __tablename__ = "electrical_circuit_loads"
    __table_args__ = (
        UniqueConstraint(
            "circuit_id", "load_id", name="uq_bim_electrical_circuit_loads"
        ),
        {"schema": "bim"},
    )

    circuit_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.electrical_circuits.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    load_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.electrical_loads.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Relationships
    electrical_circuit: Mapped["ElectricalCircuit"] = relationship(
        back_populates="loads"
    )
    electrical_load: Mapped["ElectricalLoad"] = relationship(
        back_populates="circuits"
    )

    def __repr__(self) -> str:
        return (
            f"<ElectricalCircuitLoad id={self.id} "
            f"circuit_id={self.circuit_id} load_id={self.load_id}>"
        )


class PlumbingFixture(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Per-room plumbing fixtures.

    Each fixture represents an endpoint in the plumbing network (sink,
    toilet, shower, washing machine, etc.). design_run_id is a plain UUID
    column (nullable) until Phase 5 creates bim.design_runs.
    """
    __tablename__ = "plumbing_fixtures"
    __table_args__ = ({"schema": "bim"},)

    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    room_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.rooms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    design_run_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), nullable=True, index=True
    )
    floor_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.floors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    fixture_type: Mapped[str] = mapped_column(String(50), nullable=False)
    catalog_ref: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True
    )
    quantity: Mapped[int] = mapped_column(
        Integer, server_default="1", nullable=False
    )
    source: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    fixture_code: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    wsfu: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 2), nullable=True)
    dfu: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 2), nullable=True)
    supply_size_mm: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 2), nullable=True)
    drain_size_mm: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 2), nullable=True)
    vent_size_mm: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 2), nullable=True)
    source_status: Mapped[str] = mapped_column(String(30), nullable=False, server_default="needs_data")
    properties: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default="{}")

    # Relationships
    design_run: Mapped[Optional["DesignRun"]] = relationship(
        foreign_keys=[design_run_id],
        primaryjoin="remote(DesignRun.id) == PlumbingFixture.design_run_id",
        uselist=False,
    )

    def __repr__(self) -> str:
        return (
            f"<PlumbingFixture id={self.id} "
            f"fixture_type={self.fixture_type} quantity={self.quantity}>"
        )


class PlumbingSegment(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Pipe network edges.

    Each segment connects two points in the plumbing network with a
    specific pipe material, diameter, and length. segment_type
    distinguishes supply, drainage, and vent lines.
    """
    __tablename__ = "plumbing_segments"
    __table_args__ = ({"schema": "bim"},)

    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    room_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.rooms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    design_run_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), nullable=True, index=True
    )
    floor_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.floors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    pipe_material: Mapped[str] = mapped_column(String(50), nullable=False)
    diameter_mm: Mapped[Decimal] = mapped_column(
        Numeric(6, 2), nullable=False
    )
    length_m: Mapped[Decimal] = mapped_column(
        Numeric(8, 2), nullable=False
    )
    segment_type: Mapped[str] = mapped_column(String(50), nullable=False)
    slope_percent: Mapped[Optional[Decimal]] = mapped_column(Numeric(7, 3), nullable=True)
    flow_basis: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default="{}")
    source_status: Mapped[str] = mapped_column(String(30), nullable=False, server_default="needs_data")
    properties: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default="{}")

    # Relationships
    design_run: Mapped[Optional["DesignRun"]] = relationship(
        foreign_keys=[design_run_id],
        primaryjoin="remote(DesignRun.id) == PlumbingSegment.design_run_id",
        uselist=False,
    )

    def __repr__(self) -> str:
        return (
            f"<PlumbingSegment id={self.id} "
            f"pipe_material={self.pipe_material} "
            f"diameter_mm={self.diameter_mm} length_m={self.length_m}>"
        )


class StructuralElement(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Beams, columns, slabs, and other structural components within a room.

    element_type categorises the structural member. catalog_ref optionally
    links to a catalog entry for standardised specs and pricing.
    """
    __tablename__ = "structural_elements"
    __table_args__ = ({"schema": "bim"},)

    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    room_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.rooms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    design_run_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), nullable=True, index=True
    )
    floor_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.floors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    element_type: Mapped[str] = mapped_column(String(50), nullable=False)
    catalog_ref: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True
    )
    quantity: Mapped[int] = mapped_column(
        Integer, server_default="1", nullable=False
    )
    source: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Relationships
    design_run: Mapped[Optional["DesignRun"]] = relationship(
        foreign_keys=[design_run_id],
        primaryjoin="remote(DesignRun.id) == StructuralElement.design_run_id",
        uselist=False,
    )

    def __repr__(self) -> str:
        return (
            f"<StructuralElement id={self.id} "
            f"element_type={self.element_type} quantity={self.quantity}>"
        )


class SolarComponent(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Solar panels, inverters, mounting hardware, and other solar components.

    component_type categorises the equipment. catalog_ref optionally links
    to a catalog entry for standardised specs and pricing.
    """
    __tablename__ = "solar_components"
    __table_args__ = ({"schema": "bim"},)

    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    room_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.rooms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    design_run_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), nullable=True, index=True
    )
    floor_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.floors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    component_type: Mapped[str] = mapped_column(String(50), nullable=False)
    catalog_ref: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True
    )
    quantity: Mapped[int] = mapped_column(
        Integer, server_default="1", nullable=False
    )
    source: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Relationships
    design_run: Mapped[Optional["DesignRun"]] = relationship(
        foreign_keys=[design_run_id],
        primaryjoin="remote(DesignRun.id) == SolarComponent.design_run_id",
        uselist=False,
    )

    def __repr__(self) -> str:
        return (
            f"<SolarComponent id={self.id} "
            f"component_type={self.component_type} quantity={self.quantity}>"
        )
