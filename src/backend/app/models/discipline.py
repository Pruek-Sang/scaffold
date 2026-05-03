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
from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import (
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from typing import TYPE_CHECKING

from app.models.base import SQLAlchemyBase, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.run_results import DesignRun


class ElectricalLoad(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Per-room electrical loads.

    Each row represents a single load entry (e.g. lighting, receptacle,
    appliance) within a room. design_run_id is a plain UUID column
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
    load_type: Mapped[str] = mapped_column(String(50), nullable=False)
    catalog_ref: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True
    )
    quantity: Mapped[int] = mapped_column(
        Integer, server_default="1", nullable=False
    )
    source: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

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
    circuit_label: Mapped[str] = mapped_column(String(100), nullable=False)
    circuit_type: Mapped[str] = mapped_column(String(50), nullable=False)
    breaker_amps: Mapped[int] = mapped_column(Integer, nullable=False)
    cable_spec: Mapped[str] = mapped_column(String(100), nullable=False)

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
