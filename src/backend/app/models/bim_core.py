"""
BIM Core + Chat Models — Phase 3
=================================
Project-scoped tables in the `bim` schema:

  - Project             — Root project entity
  - ProjectMember       — Multi-user project access
  - ProjectSpec         — Versioned source of truth (ADR-002)
  - Assumption          — Per-field assumptions (child of project_specs)
  - MissingInput        — Missing field tracker (child of project_specs)
  - Floor               — Floor hierarchy
  - Room                — Primary BIM unit (ADR-011)
  - RoomElement         — Architectural elements
  - DefaultValue        — Reference table of all smart defaults (Phase 11)
  - Conversation        — Chat sessions
  - Message             — Chat messages (NOT source of truth per ADR-002)
  - MessageAttachment   — File references

Design:
  - All tables are project-scoped (have project_id FK except child tables
    that reach project through their parent).
  - NO ORM-side cascade that bypasses DB RESTRICT — only cascade="all,
    delete-orphan" where the DB FK is ON DELETE CASCADE.
  - project_specs is the canonical source of truth (ADR-002). Assumptions
    and missing_inputs are documentation/audit child tables.
  - Rooms have both floor_id and project_id for query flexibility (ADR-011).
  - DefaultValue (Phase 11) is a global reference table listing ALL default
    values for Thai residential BIM with standard citations.

References:
  - ADR-001: UUID PKs via gen_random_uuid()
  - ADR-002: TIMESTAMPTZ timestamps, project_specs as source of truth
  - ADR-011: Room as primary BIM unit
  - ADR-012: JSONB for polymorphic data
"""
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import SQLAlchemyBase, TimestampMixin, UUIDMixin


class Project(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Root project entity.

    All project-scoped data (floors, rooms, specs, chat) belongs to a
    project. owner_id FK uses ON DELETE RESTRICT to prevent silent
    deletion of a user who owns projects.
    """
    __tablename__ = "projects"
    __table_args__ = ({"schema": "bim"},)

    owner_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin.users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(
        String(50), unique=True, nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), server_default="draft", nullable=False
    )

    # Relationships
    members: Mapped[list["ProjectMember"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    project_specs: Mapped[list["ProjectSpec"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    floors: Mapped[list["Floor"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    rooms: Mapped[list["Room"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    conversations: Mapped[list["Conversation"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    brief_mapping_runs: Mapped[list["BriefMappingRun"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Project id={self.id} code={self.code} name={self.name}>"


class ProjectMember(UUIDMixin, SQLAlchemyBase):
    """
    Multi-user project access.

    UK on (project_id, user_id) ensures a user can have only one role
    per project. ON DELETE CASCADE on both FKs — membership is meaningless
    when either parent is removed.
    """
    __tablename__ = "project_members"
    __table_args__ = (
        UniqueConstraint(
            "project_id", "user_id", name="uq_bim_project_members_project_user"
        ),
        {"schema": "bim"},
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin.users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(
        String(50), server_default="viewer", nullable=False
    )
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    project: Mapped["Project"] = relationship(back_populates="members")
    # NOTE: user relationship is not defined here — it would cross schemas.
    # Access user data through the User model directly.

    def __repr__(self) -> str:
        return (
            f"<ProjectMember id={self.id} "
            f"project_id={self.project_id} user_id={self.user_id} role={self.role}>"
        )


class ProjectSpec(UUIDMixin, SQLAlchemyBase):
    """
    Versioned source of truth per ADR-002.

    Each version is a complete snapshot of the structured BIM specification
    for a project at a point in time. source_message_id optionally links
    back to the chat message that triggered this spec version.
    """
    __tablename__ = "project_specs"
    __table_args__ = (
        UniqueConstraint(
            "project_id", "version", name="uq_bim_project_specs_project_version"
        ),
        {"schema": "bim"},
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), server_default="draft", nullable=False
    )
    lod_level: Mapped[Optional[int]] = mapped_column(
        Integer, server_default=sa.text("100"), nullable=True
    )
    spec_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=func.cast("{}", JSONB)
    )
    source_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    source_message_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), nullable=True
    )
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin.users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    is_latest: Mapped[bool] = mapped_column(
        Boolean, server_default=sa.text("true"), nullable=False, default=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    project: Mapped["Project"] = relationship(back_populates="project_specs")
    assumptions: Mapped[list["Assumption"]] = relationship(
        back_populates="project_spec", cascade="all, delete-orphan"
    )
    missing_inputs: Mapped[list["MissingInput"]] = relationship(
        back_populates="project_spec", cascade="all, delete-orphan"
    )
    sign_offs: Mapped[list["SignOff"]] = relationship(
        back_populates="project_spec", cascade="all, delete-orphan"
    )
    brief_mapping_runs: Mapped[list["BriefMappingRun"]] = relationship(
        back_populates="resulting_project_spec"
    )

    def __repr__(self) -> str:
        return (
            f"<ProjectSpec id={self.id} "
            f"project_id={self.project_id} version={self.version}>"
        )


class BriefMappingRun(UUIDMixin, SQLAlchemyBase):
    """
    Audit record for AI-assisted design brief mapping.

    Catalog keys are controlled by bim.catalog_entries. This table stores the
    AI mapping proposal, unresolved fields, and confidence before a user
    confirms the result into project_specs.
    """
    __tablename__ = "brief_mapping_runs"
    __table_args__ = (
        Index("ix_bim_brief_mapping_runs_project_created", "project_id", "created_at"),
        Index("ix_bim_brief_mapping_runs_status", "status"),
        Index("ix_bim_brief_mapping_runs_source_message", "source_message_id"),
        Index(
            "ix_bim_brief_mapping_runs_project_spec",
            "resulting_project_spec_id",
        ),
        {"schema": "bim"},
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_message_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    mapping_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=func.cast("{}", JSONB)
    )
    unresolved_json: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, server_default=func.cast("[]", JSONB)
    )
    confidence_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=func.cast("{}", JSONB)
    )
    status: Mapped[str] = mapped_column(
        String(20), server_default="draft", nullable=False
    )
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resulting_project_spec_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.project_specs.id", ondelete="SET NULL"),
        nullable=True,
    )

    project: Mapped["Project"] = relationship(back_populates="brief_mapping_runs")
    source_message: Mapped[Optional["Message"]] = relationship()
    resulting_project_spec: Mapped[Optional["ProjectSpec"]] = relationship(
        back_populates="brief_mapping_runs"
    )

    def __repr__(self) -> str:
        return (
            f"<BriefMappingRun id={self.id} "
            f"project_id={self.project_id} status={self.status}>"
        )


class Assumption(UUIDMixin, SQLAlchemyBase):
    """
    Per-field assumptions documenting design decisions.

    Child of project_specs. Tracks confidence and source for each
    assumption about a specific field in the spec.
    """
    __tablename__ = "assumptions"
    __table_args__ = ({"schema": "bim"},)

    project_spec_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.project_specs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    field_path: Mapped[str] = mapped_column(Text, nullable=False)
    assumption_text: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(3, 2), nullable=True
    )
    source: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), server_default="unknown", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    project_spec: Mapped["ProjectSpec"] = relationship(
        back_populates="assumptions"
    )

    def __repr__(self) -> str:
        return (
            f"<Assumption id={self.id} "
            f"field_path={self.field_path} confidence={self.confidence}>"
        )


class MissingInput(UUIDMixin, SQLAlchemyBase):
    """
    Missing field tracker.

    Child of project_specs. Records fields that could not be resolved
    and why. Severity determines whether the gap blocks design.
    """
    __tablename__ = "missing_inputs"
    __table_args__ = ({"schema": "bim"},)

    project_spec_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.project_specs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    field_path: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(
        String(20), server_default="warning", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    project_spec: Mapped["ProjectSpec"] = relationship(
        back_populates="missing_inputs"
    )

    def __repr__(self) -> str:
        return (
            f"<MissingInput id={self.id} "
            f"field_path={self.field_path} severity={self.severity}>"
        )


class SignOff(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Engineer sign-off on specific spec fields.

    Records field-level sign-off by discipline engineers. Used in Phase 18
    to lock signed fields against further edits. Each sign-off is unique
    per (project_spec_id, field_path, role_at_signing).

    Schema: bim.sign_offs
    """
    __tablename__ = "sign_offs"
    __table_args__ = (
        UniqueConstraint(
            "project_spec_id", "field_path", "role_at_signing",
            name="uq_bim_sign_offs_spec_field_role",
        ),
        Index("ix_bim_sign_offs_spec_field", "project_spec_id", "field_path"),
        {"schema": "bim"},
    )

    project_spec_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.project_specs.id", ondelete="CASCADE"),
        nullable=False,
    )
    field_path: Mapped[str] = mapped_column(Text, nullable=False)
    signed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    role_at_signing: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), server_default="pending", nullable=False
    )
    signed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    project_spec: Mapped["ProjectSpec"] = relationship(
        back_populates="sign_offs"
    )

    def __repr__(self) -> str:
        return (
            f"<SignOff id={self.id} "
            f"field_path={self.field_path} status={self.status}>"
        )


class Floor(UUIDMixin, SQLAlchemyBase):
    """
    Floor hierarchy within a project.

    UK on (project_id, floor_number) ensures one floor per number per
    project. area_sqm is the total floor area. ``status`` and
    ``source_spec_id`` track provenance for Wave 2 data correctness.
    """
    __tablename__ = "floors"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "floor_number",
            name="uq_bim_floors_project_floor_number",
        ),
        {"schema": "bim"},
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    floor_number: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    area_sqm: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(10, 2), nullable=True
    )
    level_z_m: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(6, 3), nullable=True,
        comment="Finished floor level elevation in meters (MSL)",
    )
    z_top_m: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(6, 3), nullable=True,
        comment="Top of structural slab elevation in meters",
    )
    slab_thickness_m: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(6, 3), nullable=True,
        server_default=sa.text("0.150"),
        comment="Structural slab thickness in meters",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # ── Wave 2 provenance fields ──────────────────────────────────────────
    status: Mapped[str] = mapped_column(
        String(20), server_default="preliminary", nullable=False
    )
    source_spec_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.project_specs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Relationships
    project: Mapped["Project"] = relationship(back_populates="floors")
    rooms: Mapped[list["Room"]] = relationship(
        back_populates="floor", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return (
            f"<Floor id={self.id} "
            f"floor_number={self.floor_number} name={self.name}>"
        )


class Room(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Primary BIM unit per ADR-011.

    Has both floor_id FK (hierarchy) and project_id FK (direct access)
    for query flexibility. room_type classifies the space. room_code is
    a human-readable identifier unique within a floor.

    Wave 2 adds provenance fields: status, source, confidence,
    source_spec_id, source_mapping_run_id, name_th.
    """
    __tablename__ = "rooms"
    __table_args__ = (
        UniqueConstraint("floor_id", "room_code", name="uq_bim_rooms_floor_room_code"),
        Index("ix_bim_rooms_floor_id_room_code", "floor_id", "room_code"),
        {"schema": "bim"},
    )

    floor_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.floors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    room_code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    room_type: Mapped[str] = mapped_column(String(50), nullable=False)
    area_sqm: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(10, 2), nullable=True
    )
    width_m: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(6, 2), nullable=True
    )
    length_m: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(6, 2), nullable=True
    )
    sort_order: Mapped[int] = mapped_column(
        Integer, server_default="0", nullable=False
    )
    lod_level_override: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True
    )

    # ── Wave 2 provenance fields ──────────────────────────────────────────
    status: Mapped[str] = mapped_column(
        String(20), server_default="preliminary", nullable=False
    )
    source: Mapped[str] = mapped_column(
        String(20), server_default="ai", nullable=False
    )
    confidence: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(3, 2), nullable=True
    )
    source_spec_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.project_specs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source_mapping_run_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.brief_mapping_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    name_th: Mapped[Optional[str]] = mapped_column(
        String(200), nullable=True
    )

    # Relationships
    floor: Mapped["Floor"] = relationship(back_populates="rooms")
    project: Mapped["Project"] = relationship(back_populates="rooms")
    elements: Mapped[list["RoomElement"]] = relationship(
        back_populates="room", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return (
            f"<Room id={self.id} "
            f"room_code={self.room_code} name={self.name} type={self.room_type}>"
        )


class RoomElement(UUIDMixin, SQLAlchemyBase):
    """
    Architectural/engineering elements within a room.

    element_type categorises the element (e.g. wall, window, door, outlet).
    catalog_ref optionally links to a catalog entry for standardised specs.
    """
    __tablename__ = "room_elements"
    __table_args__ = ({"schema": "bim"},)

    room_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.rooms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    element_type: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True
    )
    catalog_ref: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True
    )
    quantity: Mapped[int] = mapped_column(
        Integer, server_default="1", nullable=False
    )

    # Relationships
    room: Mapped["Room"] = relationship(back_populates="elements")

    def __repr__(self) -> str:
        return (
            f"<RoomElement id={self.id} "
            f"room_id={self.room_id} element_type={self.element_type}>"
        )


class Conversation(UUIDMixin, SQLAlchemyBase):
    """
    Chat session scoped to a project.

    UK on (project_id, conversation_no) ensures sequential numbering per
    project. ON DELETE CASCADE — chat is meaningless without its project.
    """
    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "conversation_no",
            name="uq_bim_conversations_project_number",
        ),
        {"schema": "bim"},
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    conversation_no: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    project: Mapped["Project"] = relationship(back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return (
            f"<Conversation id={self.id} "
            f"conversation_no={self.conversation_no} title={self.title}>"
        )


class Message(UUIDMixin, SQLAlchemyBase):
    """
    Chat message.

    NOT the source of truth per ADR-002 — they are ephemeral chat logs.
    Structured BIM data lives in bim.project_specs. Messages are retained
    for audit and traceability.
    """
    __tablename__ = "messages"
    __table_args__ = ({"schema": "bim"},)

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    author_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin.users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    message_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, server_default=func.cast("{}", JSONB)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    conversation: Mapped["Conversation"] = relationship(back_populates="messages")
    attachments: Mapped[list["MessageAttachment"]] = relationship(
        back_populates="message", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return (
            f"<Message id={self.id} "
            f"role={self.role} conversation_id={self.conversation_id}>"
        )


class MessageAttachment(UUIDMixin, SQLAlchemyBase):
    """
    File reference attached to a chat message.

    Stores file metadata for download and display. ON DELETE CASCADE —
    attachments are meaningless without their parent message.
    """
    __tablename__ = "message_attachments"
    __table_args__ = ({"schema": "bim"},)

    message_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.messages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    content_type: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True
    )
    file_size_bytes: Mapped[Optional[int]] = mapped_column(
        BigInteger, nullable=True
    )

    # Relationships
    message: Mapped["Message"] = relationship(back_populates="attachments")

    def __repr__(self) -> str:
        return (
            f"<MessageAttachment id={self.id} "
            f"file_name={self.file_name} message_id={self.message_id}>"
        )


class DefaultValue(UUIDMixin, SQLAlchemyBase):
    """
    Global reference table of BIM smart defaults (Phase 11).

    Every row is a single default value for a spec_json key path, sourced
    from a specific Thai standard (วสท., มยผ., มอก., พ.ร.บ.ควบคุมอาคาร,
    DEDE, EGAT, etc.). This is the single source of truth for Brief Mode's
    smart defaults — the app reads from here rather than hardcoding constants.

    Only row-level changes (INSERT/UPDATE/DELETE) are permitted; the table
    must never be dropped in production after initial seed.

    Schema: bim.default_values
    """
    __tablename__ = "default_values"
    __table_args__ = (
        UniqueConstraint(
            "key", name="uq_bim_default_values_key"
        ),
        {"schema": "bim"},
    )

    key: Mapped[str] = mapped_column(
        String(200), nullable=False, index=True
    )
    default_value: Mapped[str] = mapped_column(
        String(500), nullable=False
    )
    unit: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True
    )
    data_type: Mapped[str] = mapped_column(
        String(20), nullable=False
    )
    discipline: Mapped[str] = mapped_column(
        String(30), nullable=False, index=True
    )
    subcategory: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True
    )
    source_standard: Mapped[Optional[str]] = mapped_column(
        String(200), nullable=True
    )
    source_article: Mapped[Optional[str]] = mapped_column(
        String(200), nullable=True
    )
    applicability: Mapped[str] = mapped_column(
        String(50), server_default="always", nullable=False
    )
    confidence: Mapped[str] = mapped_column(
        String(10), server_default="medium", nullable=False
    )
    notes_th: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True
    )
    is_engineer_only: Mapped[bool] = mapped_column(
        Boolean, server_default=sa.text("false"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return (
            f"<DefaultValue key={self.key} "
            f"value={self.default_value} discipline={self.discipline}>"
        )
