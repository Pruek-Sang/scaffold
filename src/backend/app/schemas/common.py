"""
Common Pydantic schemas — pagination, common response wrappers.
================================================================

Shared across all API endpoints for consistent pagination and generic
response envelopes.
"""
from __future__ import annotations

from typing import Generic, Sequence, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PaginationParams(BaseModel):
    """Standard pagination query parameters."""
    offset: int = Field(default=0, ge=0, description="Number of records to skip")
    limit: int = Field(default=100, ge=1, le=1000, description="Max records to return")


class PaginatedResponse(BaseModel, Generic[T]):
    """Generic paginated response envelope."""
    items: Sequence[T]
    total: int
    offset: int
    limit: int
