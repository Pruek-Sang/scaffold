"""
SQLAlchemy Declarative Base with common column mixins
=====================================================
All model classes inherit from SQLAlchemyBase.
Common mixins (TimestampMixin, UUIDMixin) provide reuse for Wave 0+ tables.
"""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class SQLAlchemyBase(DeclarativeBase):
    """Declarative base for all SCAFFOLD models."""
    pass


class UUIDMixin:
    """Mixin adding a UUID primary key `id` with server default gen_random_uuid()."""

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=func.gen_random_uuid(),
        nullable=False,
    )


class TimestampMixin:
    """Mixin adding created_at and updated_at TIMESTAMPTZ columns."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
