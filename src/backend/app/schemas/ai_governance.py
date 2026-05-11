"""Pydantic schemas for AI governance endpoints."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class AiQuotaRead(BaseModel):
    """Current daily AI edit quota for the authenticated user."""

    quota_date: date
    reset_at: datetime
    role_name: str
    quota_limit: int = Field(ge=0)
    used_count: int = Field(ge=0)
    remaining_count: int = Field(ge=0)
    blocked_count: int = Field(ge=0)


class AiUsageRead(BaseModel):
    """AI usage summary for one day."""

    usage_date: date
    user_id: uuid.UUID
    role_name: str
    request_count: int = Field(ge=0)
    blocked_count: int = Field(ge=0)
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)


class AiProjectUsageRead(BaseModel):
    """Project-scoped AI usage summary."""

    project_id: uuid.UUID
    role_name: str
    request_count: int = Field(ge=0)
    blocked_count: int = Field(ge=0)
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)


class GovernanceDecisionRead(BaseModel):
    """Result emitted by the rule-based governance gate."""

    decision: Literal["allowed", "blocked"]
    role_name: str
    quota_limit: int = Field(ge=0)
    quota_used_before: int = Field(ge=0)
    quota_used_after: int = Field(ge=0)
    remaining_count: int = Field(ge=0)
    status_code: int
    block_reason: str | None = None
