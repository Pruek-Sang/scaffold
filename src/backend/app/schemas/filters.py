"""
Per-entity FilterParams and SortParams schemas.
================================================

Each CRUD resource gets its own set of filter and sort parameters that
reflect the columns available on the corresponding SQLAlchemy model.

FilterParams use ``Optional`` fields — ``None`` means "do not filter by
this column".  SortParams use ``Literal`` for type-safe column selection.
"""

from typing import Literal, Optional

from pydantic import BaseModel, Field


# ── Catalog ──────────────────────────────────────────────────────────

class CatalogFilterParams(BaseModel):
    """Filterable fields for CatalogEntry."""
    kind: Optional[str] = Field(
        None, description="Filter by catalog entry kind"
    )
    discipline: Optional[str] = Field(
        None, description="Filter by engineering discipline"
    )
    is_active: Optional[bool] = Field(
        None, description="Filter by active status"
    )
    manufacturer: Optional[str] = Field(
        None, description="Filter by manufacturer name"
    )


class CatalogSortParams(BaseModel):
    """Sort options for CatalogEntry."""
    sort_by: Literal[
        "code", "name", "kind", "discipline", "manufacturer", "unit",
        "created_at", "updated_at",
    ] = "code"
    order: Literal["asc", "desc"] = "asc"


# ── Projects ─────────────────────────────────────────────────────────

class ProjectFilterParams(BaseModel):
    """Filterable fields for Project."""
    name: Optional[str] = Field(
        None, description="Filter by project name (substring match)"
    )
    code: Optional[str] = Field(
        None, description="Filter by project code"
    )


class ProjectSortParams(BaseModel):
    """Sort options for Project."""
    sort_by: Literal["name", "code", "created_at", "updated_at"] = "name"
    order: Literal["asc", "desc"] = "asc"


# ── Floors ───────────────────────────────────────────────────────────

class FloorFilterParams(BaseModel):
    """Filterable fields for Floor."""
    project_id: Optional[str] = Field(
        None, description="Filter by project ID (UUID)"
    )
    floor_number: Optional[int] = Field(
        None, description="Filter by floor number"
    )


class FloorSortParams(BaseModel):
    """Sort options for Floor.

    NOTE: ``updated_at`` is intentionally absent — the Floor model
    (``UUIDMixin`` only) does not carry that column.
    """
    sort_by: Literal["floor_number", "name", "created_at"] = "floor_number"
    order: Literal["asc", "desc"] = "asc"


# ── Rooms ────────────────────────────────────────────────────────────

class RoomFilterParams(BaseModel):
    """Filterable fields for Room."""
    project_id: Optional[str] = Field(
        None, description="Filter by project ID"
    )
    floor_id: Optional[str] = Field(
        None, description="Filter by floor ID"
    )
    name: Optional[str] = Field(
        None, description="Filter by room name (substring match)"
    )


class RoomSortParams(BaseModel):
    """Sort options for Room."""
    sort_by: Literal[
        "name", "room_code", "area_sqm", "created_at", "updated_at",
    ] = "name"
    order: Literal["asc", "desc"] = "asc"


# ── Elements (RoomElement) ──────────────────────────────────────────

class ElementFilterParams(BaseModel):
    """Filterable fields for RoomElement."""
    project_id: Optional[str] = Field(
        None, description="Filter by project ID"
    )
    room_id: Optional[str] = Field(
        None, description="Filter by room ID"
    )
    kind: Optional[str] = Field(
        None, description="Filter by element type"
    )


class ElementSortParams(BaseModel):
    """Sort options for RoomElement.

    Only columns that exist on the RoomElement model are exposed.
    RoomElement (``UUIDMixin`` only) does not carry ``name``,
    ``created_at``, or ``updated_at`` — use ``element_type`` instead.
    """
    sort_by: Literal["element_type", "quantity"] = "element_type"
    order: Literal["asc", "desc"] = "asc"


# ── Specs (ProjectSpec) ─────────────────────────────────────────────

class SpecFilterParams(BaseModel):
    """Filterable fields for ProjectSpec."""
    project_id: Optional[str] = Field(
        None, description="Filter by project ID"
    )
    version: Optional[int] = Field(
        None, description="Filter by version number"
    )


class SpecSortParams(BaseModel):
    """Sort options for ProjectSpec.

    NOTE: ``updated_at`` is intentionally absent — the ProjectSpec model
    (``UUIDMixin`` only) does not carry that column.
    """
    sort_by: Literal["version", "created_at"] = "version"
    order: Literal["asc", "desc"] = "asc"


# ── Conversations ────────────────────────────────────────────────────

class ConversationFilterParams(BaseModel):
    """Filterable fields for Conversation."""
    project_id: Optional[str] = Field(
        None, description="Filter by project ID"
    )
    conversation_no: Optional[int] = Field(
        None, description="Filter by conversation number"
    )


class ConversationSortParams(BaseModel):
    """Sort options for Conversation.

    NOTE: ``updated_at`` is intentionally absent — the Conversation model
    (``UUIDMixin`` only) does not carry that column.
    """
    sort_by: Literal["conversation_no", "title", "created_at"] = "conversation_no"
    order: Literal["asc", "desc"] = "asc"
