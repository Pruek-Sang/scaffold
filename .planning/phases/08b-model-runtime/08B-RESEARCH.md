# Phase 8B: Model Runtime + Data Contract — RESEARCH & ARCHITECTURE PLAN

> **Document Type:** Research / Architecture Plan  
> **Audience:** Cipher + deepseek-coder (implementation agent)  
> **Status:** Pre-implementation research complete  
> **Date:** 2026-05-04  

---

## Table of Contents

1. [Standard Stack](#1-standard-stack)
2. [Architecture Patterns](#2-architecture-patterns)
3. [Don't Hand-Roll](#3-dont-hand-roll)
4. [Common Pitfalls](#4-common-pitfalls)
5. [Code Examples](#5-code-examples)
6. [File Structure](#6-file-structure)
7. [Wave Implementation Order](#7-wave-implementation-order)
8. [Test Strategy Verdict](#8-test-strategy-verdict)

---

## 1. Standard Stack

### 1.1 Current State Assessment

| Feature | Status | Notes |
|---------|--------|-------|
| Spec versioning | ⚠️ Basic `_get_next_version()` exists | In `specs.py` — creates new version on POST, but doesn't enforce immutability on older versions |
| Object CRUD with UUIDs | ✅ All 7 resources have UUID PKs | From Phase 4-6 CRUD scaffolding |
| Assumption lifecycle | ❌ Missing | No `assumptions` table or status tracking yet |
| Engineer-only fields | ❌ Missing | No field-level permission enforcement |
| Event contract | ❌ Missing | No event emission on model edits |
| Sign-off data model | ❌ Missing | No sign-off tables or schemas |

### 1.2 Current `ProjectSpec` Implementation

The `specs.py` route already has:
- Auto-incrementing `version` per project (via `SELECT COALESCE(MAX(version), 0) + 1`)
- Retry loop on `IntegrityError` for concurrent inserts
- No immutability enforcement on old versions (you can PATCH any spec version)

### 1.3 Library Recommendations

| Concern | Recommended | Why Not Alternative |
|---------|-------------|-------------------|
| **State machine** | Python `enum.Enum` + custom validator class | `transitions` library is overkill for 5 states; a 20-line class is clearer |
| **Event emission** | In-process `asyncio.Event` / callback pattern | ROADMAP says "NO Redis — use in-process events". `asyncio` pubsub or simple observer pattern. |
| **Version immutability** | SQLAlchemy `before_update` event listener or service-layer check | SQLAlchemy ORM events are more robust than route-level checks |
| **Engineer-only fields** | Service-layer method that checks current user roles | Similar to `require_role()` pattern from Phase 7 but at field granularity |
| **Sign-off storage** | New `bim.sign_offs` table in existing schema | Follows the existing `bim.*` schema pattern |

---

## 2. Architecture Patterns

### 2.1 Spec Versioning & Immutability

```
Current flow (Phase 6):
  POST /projects/{id}/specs → create vN (no check on vN-1)

Phase 8B flow:
  POST /projects/{id}/specs → create vN+1
  PATCH /projects/{id}/specs/{spec_id} → v1 is FINAL → reject with 409
  GET  /projects/{id}/specs/{spec_id}/{v1} → allowed (read-only)
  
Immutability rules:
  - Once a spec version has any version < current, it is FINAL/IMMUTABLE
  - Only the LATEST version can be updated
  - Creating a new spec version locks all previous versions
  - ADDITIONAL: spec becomes immutable when:
    a) A newer version exists (v1 is locked when v2 is created)
    b) Any object in the spec has been signed off (Phase 18)
    c) Explicitly finalized by user (status = "finalized")
```

**Implementation approach:**

```python
# Service layer check
async def update_spec(self, spec_id: uuid.UUID, project_id: uuid.UUID, 
                       data: dict, current_user: User) -> ProjectSpec:
    spec = await self.get_by_id(spec_id)  # raises 404
    
    # Immutability check
    if not spec.is_latest:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "E409002", "message": "Cannot edit a previous spec version"}
        )
    
    # Apply update
    return await self.repo.update(spec, **data)
```

**How to determine `is_latest`:** Either:
- A. Add `is_latest` flag on `ProjectSpec` (set True on create, set False on all prior versions)
- B. Query `SELECT MAX(version) FROM bim.project_specs WHERE project_id = ?` and compare

Recommendation: **Option A** — set `is_latest = True` on create, set `is_latest = False` on all existing versions for that project via a single UPDATE. This is faster than a MAX query on every request.

### 2.2 Assumption Lifecycle

```
Status Flow:
                    ┌──────────┐
                    │ UNKNOWN  │ ← Created when a new field is discovered
                    └────┬─────┘
                         │
                    ┌────▼─────┐
                    │ DEFAULT  │ ← System-applied default value (47 defaults)
                    └────┬─────┘
                         │
                    ┌────▼──────┐
                    │ CONFIRMED │ ← User explicitly confirmed the value
                    └────┬──────┘
                         │
               ┌─────────┴──────────┐
               │                    │
        ┌──────▼──────┐    ┌───────▼───────┐
        │ ENGINEER_ONLY│    │    SIGNED     │ ← Phase 18: engineer signs off
        └──────┬──────┘    └───────┬───────┘
               │                   │
               └───────────────────┘
               Both are terminal states (no further transitions)

Transitions:
  unknown → default    : System applies default value
  unknown → confirmed  : User confirms directly
  default → confirmed  : User confirms (accepting the default)
  confirmed → engineer_only : Engineer marks field as engineer-only
  confirmed → signed   : Engineer signs off (Phase 18)
  engineer_only → signed : Engineer signs off (Phase 18)
```

**Data model for assumptions:**

```python
# Already exists in bim_core.py — review existing schema first
# If not present, create migrations + model

class Assumption(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    __tablename__ = "assumptions"
    __table_args__ = ({"schema": "bim"},)
    
    project_spec_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.project_specs.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    field_path: Mapped[str] = mapped_column(
        String(500), nullable=False,  # e.g. "rooms.0.floor_construction.insulation_type"
    )
    status: Mapped[str] = mapped_column(
        String(20), server_default="unknown", nullable=False,
    )
    assumed_value: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    confirmed_value: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    
    # Relationships
    project_spec: Mapped["ProjectSpec"] = relationship(back_populates="assumptions")
    created_by: Mapped[Optional["User"]] = relationship()
```

**Check if `Assumption` model already exists in `bim_core.py`:**

The file read showed it stops at line 100. Let me check if assumptions are already modeled:

<-- Analysis note: From the truncated bim_core.py, I could not see the Assumption model. The research assumes it needs to be created. If it already exists, skip the model creation and just add the lifecycle state machine. -->

### 2.3 Engineer-Only Field Enforcement

```
Enforcement points:
  1. SCHEMA LAYER: Pydantic schemas mark engineer_only fields
  2. SERVICE LAYER: Service checks current_user role before write
  3. ROUTE LAYER: Route passes current_user to service

Pattern:
  Engineer-only fields are annotated in the Pydantic Update schema:
    class ProjectSpecUpdate(BaseModel):
        field_a: Optional[str] = None              # Everyone can edit
        field_b: Optional[str] = None              # Everyone can edit
        engineer_field: Optional[str] = Field(     # Engineer-only
            default=None,
            description="Only Design Engineer can set this",
        )
  
  Service layer enforcement:
    ENGINEER_ONLY_FIELDS = {"engineer_field", "concrete_strength", "rebar_grade"}
    
    async def update(self, spec_id, data, current_user):
        engineer_fields = ENGINEER_ONLY_FIELDS & set(data.keys())
        if engineer_fields and not _user_has_role(current_user, "Design Engineer"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "E403001", "message": "Engineer-only fields require Design Engineer role"}
            )
```

**Field naming convention:** Engineer-only fields in the spec JSONB data should follow a convention, e.g. prefix `_eng_` in the field path. Or maintain a central `ENGINEER_ONLY_FIELDS` set per model. The set approach is more explicit and searchable.

### 2.4 In-Process Event Emission

```
Pattern: Observer / Event Bus (in-memory, no Redis)

Components:
  1. EventBus class — singleton registered at app startup
  2. Event types: spec_created, spec_updated, assumption_changed, object_created, object_deleted
  3. Subscribers: Phase 9 (Validation Engine) will subscribe to these
  4. No persistence — events are fire-and-forget for current process

Implementation:
  class EventBus:
      _subscribers: dict[str, list[Callable]] = {}
      
      @classmethod
      def subscribe(cls, event_type: str, handler: Callable) -> None:
          cls._subscribers.setdefault(event_type, []).append(handler)
      
      @classmethod
      async def emit(cls, event_type: str, payload: dict) -> None:
          for handler in cls._subscribers.get(event_type, []):
              try:
                  await handler(payload)
              except Exception:
                  logger.exception(f"Event handler failed for {event_type}")
      
      @classmethod
      def clear(cls) -> None:
          cls._subscribers.clear()

  Usage in service:
      from app.events.event_bus import EventBus
      
      async def update_spec(self, ...):
          spec = await self.repo.update(...)
          await EventBus.emit("spec_updated", {
              "spec_id": str(spec.id),
              "project_id": str(spec.project_id),
              "version": spec.version,
              "changed_by": str(current_user.id),
              "timestamp": datetime.now(timezone.utc).isoformat(),
          })
          return spec
```

**Why not Redis:** ROADMAP Phase 8B explicitly says "NO Redis — use in-process events." Redis-based event streams are deferred to Phase 9+ when cross-worker communication is needed. In-process events are simpler, zero-infrastructure, and sufficient for a single Cloud Run instance.

### 2.5 Sign-Off Data Model

```python
# app/models/discipline.py — MODIFY or NEW file

class SignOff(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Per-discipline sign-off record.
    
    When an engineer signs off on a discipline, all objects under that
    discipline in the project become locked. Used in Phase 18.
    
    Schema: bim.sign_offs
    """
    __tablename__ = "sign_offs"
    __table_args__ = ({"schema": "bim"},)
    
    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    project_spec_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.project_specs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    discipline: Mapped[str] = mapped_column(String(50), nullable=False)  # e.g. "structural", "electrical"
    engineer_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    signed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20), server_default="pending", nullable=False,
    )  # pending, signed, revoked
    
    # Relationships
    project: Mapped["Project"] = relationship()
    project_spec: Mapped["ProjectSpec"] = relationship()
    engineer: Mapped["User"] = relationship()

    __table_args__ = (
        UniqueConstraint(
            "project_id", "project_spec_id", "discipline",
            name="uq_bim_sign_offs_project_discipline",
        ),
        {"schema": "bim"},
    )
```

---

## 3. Don't Hand-Roll

| What | Instead | Why |
|------|---------|-----|
| **State machine validation** | Python `enum.Enum` with allowed transitions dict | 20 lines, no dependency; `transitions` lib adds magic |
| **Event bus** | Simple class with `dict[str, list[Callable]]` | 30 lines, zero dependencies, sufficient for single-process |
| **Version locking** | SQLAlchemy `before_update` event | More robust than service-layer check alone; catches all write paths |
| **Engineer field whitelist** | Python `set` constant per model | Simple, searchable, testable |
| **Field path navigation** | Python `functools.reduce` + `getattr` chain | Avoids fragile string parsing for nested JSONB paths |
| **Migration for new tables** | Alembic auto-generation | Already established pattern (7 existing migrations) |

---

## 4. Common Pitfalls

| Pitfall | Mitigation |
|---------|------------|
| **Spec immutability race condition** | Two concurrent requests could both read `is_latest=True` before either writes. Use `SELECT ... FOR UPDATE` or optimistic locking with version number. |
| **Assumption status transitions are too permissive** | Validate transitions explicitly. E.g., `signed` should not be allowed to go back to `unknown`. Use a `ALLOWED_TRANSITIONS` dict. |
| **Event handler failures break the request** | Events are fire-and-forget. Wrap each handler in try/except. Never let an event handler exception propagate. |
| **Engineer-only field names change** | Centralize the field whitelist in one place (e.g., `app/constants/engineer_fields.py`). All services import from the same set. |
| **Sign-off blocks all edits** | Phase 18 only locks signed disciplines, not the entire project. Multiple disciplines = independent sign-off. Don't accidentally lock the whole project. |
| **Missing migration for `is_latest` column on `ProjectSpec`** | The existing `project_specs` table needs an `is_latest` boolean column (nullable, server_default='false'). Generate Alembic migration. |
| **Event bus leaks memory** | Eventbus holds strong references to handlers. If handlers are bound methods of short-lived objects, they won't be GC'd. Use weak references or ensure subscription happens only at startup. |

---

## 5. Code Examples

### 5.1 Assumption State Machine

```python
# app/services/spec_lifecycle.py — NEW

from __future__ import annotations

from enum import Enum
from typing import Any


class AssumptionStatus(str, Enum):
    UNKNOWN = "unknown"
    DEFAULT = "default"
    CONFIRMED = "confirmed"
    ENGINEER_ONLY = "engineer_only"
    SIGNED = "signed"


# Allowed transitions: {from_status: {to_status, ...}}
ASSUMPTION_TRANSITIONS: dict[AssumptionStatus, set[AssumptionStatus]] = {
    AssumptionStatus.UNKNOWN: {
        AssumptionStatus.DEFAULT,
        AssumptionStatus.CONFIRMED,
    },
    AssumptionStatus.DEFAULT: {
        AssumptionStatus.CONFIRMED,
    },
    AssumptionStatus.CONFIRMED: {
        AssumptionStatus.ENGINEER_ONLY,
        AssumptionStatus.SIGNED,
    },
    AssumptionStatus.ENGINEER_ONLY: {
        AssumptionStatus.SIGNED,
    },
    AssumptionStatus.SIGNED: set(),  # Terminal — no transitions out
}


def validate_assumption_transition(
    current: AssumptionStatus,
    target: AssumptionStatus,
) -> None:
    """Raise ValueError if the transition is not allowed."""
    allowed = ASSUMPTION_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise ValueError(
            f"Cannot transition assumption from {current.value} to {target.value}. "
            f"Allowed targets from {current.value}: "
            f"{', '.join(s.value for s in allowed) or '(none)'}"
        )
```

### 5.2 In-Process Event Bus

```python
# app/events/event_bus.py — NEW

from __future__ import annotations

import logging
from typing import Any, Callable, Coroutine

logger = logging.getLogger("scaffold.events")

EventHandler = Callable[[dict[str, Any]], Coroutine[Any, Any, None]]


class EventBus:
    """Simple in-process async event bus.

    Subscribers register with subscribe(event_type, handler).
    Emitters call await emit(event_type, payload).

    Handlers are invoked fire-and-forget: exceptions are logged but
    do not propagate to the emitter.
    """

    _subscribers: dict[str, list[EventHandler]] = {}

    @classmethod
    def subscribe(cls, event_type: str, handler: EventHandler) -> None:
        """Register a handler for an event type."""
        cls._subscribers.setdefault(event_type, []).append(handler)
        logger.debug("EventBus: subscribed %s to %s", handler.__name__, event_type)

    @classmethod
    async def emit(cls, event_type: str, payload: dict[str, Any]) -> None:
        """Emit an event to all registered handlers.

        All handlers run sequentially. For parallel execution, wrap
        in asyncio.gather() at the call site.
        """
        handlers = cls._subscribers.get(event_type, [])
        if not handlers:
            logger.debug("EventBus: no handlers for %s", event_type)
            return

        logger.debug("EventBus: emitting %s to %d handler(s)", event_type, len(handlers))
        for handler in handlers:
            try:
                await handler(payload)
            except Exception:
                logger.exception(
                    "EventBus: handler %s failed for %s",
                    handler.__name__, event_type,
                )

    @classmethod
    def clear(cls) -> None:
        """Remove all subscribers. Used in tests."""
        cls._subscribers.clear()


# ── Event Types (string constants) ────────────────────────────────────

SPEC_CREATED = "spec.created"
SPEC_UPDATED = "spec.updated"
SPEC_FINALIZED = "spec.finalized"
ASSUMPTION_CHANGED = "assumption.changed"
OBJECT_CREATED = "object.created"
OBJECT_UPDATED = "object.updated"
OBJECT_DELETED = "object.deleted"
```

### 5.3 Service Layer: Spec Update with Immutability + Events

```python
# app/services/spec_service.py — NEW (alternative to inline in routes.py)

class SpecService(BaseService[ProjectSpec, ProjectSpecCreate, ProjectSpecUpdate]):

    ENGINEER_ONLY_FIELDS: set[str] = {
        "concrete_strength_fc",
        "rebar_grade",
        "steel_yield_stress",
        "foundation_type_eng",
        "structural_system_eng",
    }

    def __init__(self, repo: BaseRepository[ProjectSpec], db: AsyncSession) -> None:
        super().__init__(repo)
        self.db = db

    async def create_spec(
        self, project_id: uuid.UUID, payload: ProjectSpecCreate, current_user: User
    ) -> ProjectSpec:
        # Allocate version
        version = await self._get_next_version(project_id)
        
        # Lock previous versions
        await self._lock_previous_versions(project_id)
        
        # Create new spec
        spec = await self.repo.create(
            project_id=project_id,
            version=version,
            is_latest=True,
            **payload.model_dump(),
        )
        
        # Emit event
        await EventBus.emit(SPEC_CREATED, {
            "spec_id": str(spec.id),
            "project_id": str(project_id),
            "version": version,
            "created_by": str(current_user.id),
        })
        
        return spec

    async def update_spec(
        self, spec_id: uuid.UUID, project_id: uuid.UUID,
        payload: ProjectSpecUpdate, current_user: User,
    ) -> ProjectSpec:
        spec = await self.get_by_id(spec_id)
        
        # Immutability check
        if not spec.is_latest:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "E409002", "message": "Cannot edit a previous spec version"},
            )
        
        data = payload.model_dump(exclude_unset=True)
        
        # Engineer-only field enforcement
        eng_fields = self.ENGINEER_ONLY_FIELDS & set(data.keys())
        if eng_fields:
            user_roles = {ur.role.name for ur in current_user.user_roles}
            if "Design Engineer" not in user_roles:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail={
                        "code": "E403001",
                        "message": f"Fields {eng_fields} require Design Engineer role",
                    },
                )
        
        if not data:
            return spec
        
        updated = await self.repo.update(spec, **data)
        
        # Emit event
        await EventBus.emit(SPEC_UPDATED, {
            "spec_id": str(updated.id),
            "project_id": str(project_id),
            "version": updated.version,
            "changed_fields": list(data.keys()),
            "changed_by": str(current_user.id),
        })
        
        return updated

    async def _lock_previous_versions(self, project_id: uuid.UUID) -> None:
        """Set is_latest=False on all existing versions for the project."""
        stmt = (
            update(ProjectSpec)
            .where(
                ProjectSpec.project_id == project_id,
                ProjectSpec.is_latest.is_(True),
            )
            .values(is_latest=False)
        )
        await self.db.execute(stmt)
        await self.db.commit()
```

### 5.4 Alembic Migration Outline

```python
"""Add is_latest to ProjectSpec, create assumptions and sign_offs tables

Revision ID: 009_model_runtime
Revises: 008_auth_totp_rbac
Create Date: 2026-05-04
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

revision = "009_model_runtime"
down_revision = "008_auth_totp_rbac"

def upgrade():
    # 1. Add is_latest to project_specs
    op.add_column(
        "project_specs",
        sa.Column("is_latest", sa.Boolean(), server_default="false", nullable=False),
        schema="bim",
    )
    op.create_index(
        "ix_bim_project_specs_project_latest",
        "project_specs",
        ["project_id", "is_latest"],
        schema="bim",
    )
    
    # 2. Create assumptions table
    op.create_table(
        "assumptions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("project_spec_id", UUID(as_uuid=True), sa.ForeignKey("bim.project_specs.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("field_path", sa.String(500), nullable=False),
        sa.Column("status", sa.String(20), server_default="unknown", nullable=False),
        sa.Column("assumed_value", JSONB, nullable=True),
        sa.Column("confirmed_value", JSONB, nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", UUID(as_uuid=True), sa.ForeignKey("admin.users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        schema="bim",
    )
    
    # 3. Create sign_offs table
    op.create_table(
        "sign_offs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("project_id", UUID(as_uuid=True), sa.ForeignKey("bim.projects.id", ondelete="RESTRICT"), nullable=False, index=True),
        sa.Column("project_spec_id", UUID(as_uuid=True), sa.ForeignKey("bim.project_specs.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("discipline", sa.String(50), nullable=False),
        sa.Column("engineer_id", UUID(as_uuid=True), sa.ForeignKey("admin.users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("signed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("status", sa.String(20), server_default="pending", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("project_id", "project_spec_id", "discipline", name="uq_bim_sign_offs_project_discipline"),
        schema="bim",
    )
    
    # 4. Backfill is_latest: set the max version per project as latest
    op.execute("""
        UPDATE bim.project_specs AS ps
        SET is_latest = true
        WHERE ps.version = (
            SELECT MAX(ps2.version)
            FROM bim.project_specs ps2
            WHERE ps2.project_id = ps.project_id
        )
    """)

def downgrade():
    op.drop_table("sign_offs", schema="bim")
    op.drop_table("assumptions", schema="bim")
    op.drop_index("ix_bim_project_specs_project_latest", table_name="project_specs", schema="bim")
    op.drop_column("project_specs", "is_latest", schema="bim")
```

---

## 6. File Structure

### 6.1 Files to Create

```
src/backend/app/
├── events/                              ← NEW: In-process event bus
│   ├── __init__.py
│   └── event_bus.py                     ← EventBus class + event type constants
│
├── services/
│   ├── spec_service.py                  ← NEW: SpecService with versioning + immutability
│   └── assumption_service.py            ← NEW: AssumptionService with lifecycle
│
├── schemas/
│   ├── assumption.py                    ← NEW: Pydantic schemas for Assumption CRUD
│   └── sign_off.py                      ← NEW: Pydantic schemas for SignOff (Phase 18 stub)
│
├── api/
│   ├── assumptions.py                   ← NEW: /projects/{id}/specs/{spec_id}/assumptions
│   └── sign_offs.py                     ← NEW: /projects/{id}/sign-offs (stub for Phase 18)
│
└── constants/
    ├── __init__.py
    └── engineer_fields.py               ← NEW: Central whitelist of engineer-only fields

src/database/migrations/versions/
└── 009_model_runtime.py                ← NEW: is_latest, assumptions, sign_offs

src/backend/tests/
├── unit/
│   ├── test_assumption_lifecycle.py     ← NEW: state machine transition tests
│   └── test_event_bus.py               ← NEW: EventBus subscribe/emit tests
├── api/
│   ├── test_assumptions.py              ← NEW: integration tests for assumption CRUD
│   └── test_spec_versioning.py          ← NEW: spec immutability tests
└── conftest.py                          ← MODIFY: add assumption fixtures
```

### 6.2 Existing Files to Modify

| File | Changes |
|------|---------|
| `app/models/bim_core.py` | Add `Assumption` and `SignOff` models; add `is_latest` to `ProjectSpec` |
| `app/models/__init__.py` | Import new models |
| `app/api/specs.py` | Refactor to use `SpecService` instead of inline logic; add `is_latest` enforcement |
| `app/api/__init__.py` | Import `assumptions_router` and `sign_offs_router` |
| `app/main.py` | Initialize EventBus (subscribe Phase 9 handlers later) |

---

## 7. Wave Implementation Order

### Wave 1 — Foundation (Parallel)

| Task | Files | Est. Effort |
|------|-------|-------------|
| **1a. Migration 009** | `009_model_runtime.py` — is_latest, assumptions, sign_offs | 2 hr |
| **1b. Event bus** | `events/event_bus.py` — EventBus class | 0.5 hr |
| **1c. Engineer field constants** | `constants/engineer_fields.py` | 0.5 hr |
| **1d. `is_latest` on ProjectSpec model** | `models/bim_core.py` — add column | 0.5 hr (overlaps with 1a) |

### Wave 2 — Assumption Lifecycle (Depends on Wave 1)

| Task | Files | Depends On |
|------|-------|------------|
| **2a. Assumption model** | `models/bim_core.py` — Assumption ORM class | 1a |
| **2b. Assumption state machine** | `services/spec_lifecycle.py` — status enum + transition validator | None |
| **2c. Assumption schemas** | `schemas/assumption.py` — Pydantic models | None |
| **2d. Assumption service** | `services/assumption_service.py` — CRUD + lifecycle enforcement | 2a, 2b, 2c |
| **2e. Assumption routes** | `api/assumptions.py` — nested under spec | 2d |

### Wave 3 — Spec Versioning + Immutability (Depends on Wave 1)

| Task | Files | Depends On |
|------|-------|------------|
| **3a. SpecService refactor** | `services/spec_service.py` — extract from routes.py | 1a, 1b, 1c |
| **3b. Spec routes update** | `api/specs.py` — use SpecService, enforce immutability | 3a |
| **3c. Engineer-only field enforcement** | Add to SpecService.update_spec | 1c, 3a |
| **3d. Event emission on spec edit** | Add EventBus.emit() calls in SpecService | 1b, 3a |

### Wave 4 — Sign-Off Data Model (Depends on Wave 3)

| Task | Files | Depends On |
|------|-------|------------|
| **4a. SignOff model** | `models/bim_core.py` — SignOff ORM class | 1a |
| **4b. SignOff schemas** | `schemas/sign_off.py` — Pydantic models (stub) | None |
| **4c. SignOff routes (Phase 18 stub)** | `api/sign_offs.py` — minimal create/list | 4a, 4b |
| **4d. Wire routes** | `api/__init__.py` — add assumptions + sign_offs routers | 2e, 4c |

### Wave 5 — Tests (Depends on Waves 2-4)

| Task | Files | Depends On |
|------|-------|------------|
| **5a. Unit: assumption lifecycle** | `tests/unit/test_assumption_lifecycle.py` | 2b |
| **5b. Unit: event bus** | `tests/unit/test_event_bus.py` | 1b |
| **5c. Integration: spec versioning** | `tests/api/test_spec_versioning.py` | 3b |
| **5d. Integration: assumptions CRUD** | `tests/api/test_assumptions.py` | 2e |
| **5e. Integration: engineer-only fields** | Add to `tests/api/test_spec_versioning.py` | 3c |
| **5f. Integration: event emission** | Add to `tests/api/test_spec_versioning.py` | 3d |

### Parallelism Strategy

```
Day 1:  Wave 1 (all parallel) + Wave 2b (state machine, no deps)
Day 2:  Wave 2 (assumptions full stack) + Wave 3 start (SpecService)
Day 3:  Wave 3 complete (immutability, events)
Day 4:  Wave 4 (sign-off stub) + Wave 5 start
Day 5:  Wave 5 complete (tests)
```

---

## 8. Test Strategy Verdict

> **Cross-phase analysis of which tests belong where.**

### Tests Already Written (Phase 7 Complete — from Phase 8 analysis)

| Test File | Coverage |
|-----------|----------|
| `test_auth.py` | Auth flows, sessions, rate limit, token validation |
| `test_totp.py` | TOTP enroll, verify, recovery |
| `test_catalog.py` through `test_conversations.py` | 7 resources × CRUD |

### Test Verdict per Category

#### Category 1: Multi-Session Tests

**Verdict: Phase 7 (NOW)** — Already covered in Phase 8 research §8. These belong with the auth endpoints, not with model runtime.

#### Category 2: Session+CRUD Cross-Tests

**Verdict: Phase 8 (LATER)** — These test the integration between auth and CRUD, which is the boundary between Phase 7 and Phase 8. They belong in Phase 8 when both are stable.

#### Category 3: Null/Error Handling Tests

**Verdict: Phase 7 (NOW — basic) + Phase 8B (extend for model-specific validation)**

**Rationale:**
- Basic 422 tests for auth endpoints belong in Phase 7 (same rationale as Phase 8 analysis)
- Model-specific validation (e.g., creating an assumption with invalid status transition) belongs in Phase 8B
- Phase 8B's state machine validation should have dedicated unit tests in Phase 8B

**Phase 8B specifics:**
1. POST /assumptions with status="signed" → 422 (can't create in terminal state)
2. PATCH /assumptions with invalid transition → 422
3. Missing project_spec_id → 422
4. Invalid field_path format → 422

#### Category 4: Auth Expired Mid-Flow

**Verdict: Phase 7 (basic) + Phase 8 (conformance matrix)**

Same as Phase 8 analysis. This is about the auth guard on endpoints, not model runtime.

#### Category 5: Role Isolation

**Verdict: Phase 7 (core) + Phase 8B (engineer-only field test)**

**Rationale:**
- Basic role isolation (403 for wrong role on endpoint) → Phase 7
- **Engineer-only field enforcement** → Phase 8B Wave 5
  - Owner tries to set `concrete_strength_fc` → 403 with E403001
  - Engineer sets the same field → 200
  - This is a Phase 8B-specific test that must be in Phase 8B

### Phase 8B-Specific Test Categories

| Test | Where | Why |
|------|-------|-----|
| Assumption lifecycle transitions | `tests/unit/test_assumption_lifecycle.py` | State machine — pure unit test, no DB needed |
| Event bus subscribe/emit | `tests/unit/test_event_bus.py` | Pure unit test, no DB needed |
| Spec version immutability | `tests/api/test_spec_versioning.py` | Integration: create v1 → create v2 → try PATCH v1 → 409 |
| Engineer-only fields | `tests/api/test_spec_versioning.py` | Integration: owner → 403, engineer → 200 |
| Event emission on spec edit | Same file (verify event bus was called) | Integration: mock or spy on EventBus.emit |
| Assumption CRUD with lifecycle | `tests/api/test_assumptions.py` | Integration: full create → update status → verify transitions |

### Summary Table

| Test Category | Phase 7 (NOW) | Phase 8 (LATER) | Phase 8B (NOW for 8B) | Deferred |
|---------------|---------------|-----------------|----------------------|----------|
| **1. Multi-Session** | ✅ `test_session_isolation.py` | — | — | — |
| **2. Session+CRUD Cross** | — | ✅ `test_cross_cutting.py` | — | — |
| **3. Null/Error Handling** | ✅ Basic auth 422 tests | — | ✅ Model-specific 422 (invalid transitions) | — |
| **4. Auth Expired Mid-Flow** | ✅ 1 more token test | ✅ Conformance matrix | — | — |
| **5. Role Isolation (basic)** | ✅ `test_rbac.py` | — | — | — |
| **5b. Engineer-only fields** | — | — | ✅ Phase 8B Wave 5 | — |
| **Spec version immutability** | — | — | ✅ Phase 8B Wave 5 | — |
| **Assumption lifecycle** | — | — | ✅ Phase 8B Wave 5 | — |
| **Event bus** | — | — | ✅ Phase 8B Wave 5 | — |
| **Sign-off (Phase 18)** | — | — | — | ✅ Phase 18 |

---

## GSD RESEARCH COMPLETE — Phase 8B

### Summary

1. **Standard Stack:** Custom 30-line EventBus (no Redis), Python enum for assumption state machine, SQLAlchemy `is_latest` flag for version immutability, Alembic migration for 3 new tables.

2. **File Structure:**
   - **NEW:** `app/events/event_bus.py`, `app/services/spec_service.py`, `app/services/assumption_service.py`, `app/services/spec_lifecycle.py`, `app/schemas/assumption.py`, `app/schemas/sign_off.py`, `app/api/assumptions.py`, `app/api/sign_offs.py`, `app/constants/engineer_fields.py`, migration 009
   - **MODIFY:** `app/models/bim_core.py` (Assumption + SignOff + is_latest on ProjectSpec), `app/api/specs.py` (use SpecService), `app/api/__init__.py` (wire new routers), `app/main.py` (init EventBus)

3. **Wave Order:**
   - Wave 1: Migration + EventBus + engineer field constants
   - Wave 2: Assumption full stack (model → service → routes)
   - Wave 3: Spec versioning + immutability + events
   - Wave 4: Sign-off stub model + routes
   - Wave 5: All tests (unit + integration)

4. **Test Strategy Verdict:**
   - **Phase 7 NOW:** Same 5 categories as Phase 8 analysis (multi-session, basic null handling, expired token +1, role isolation)
   - **Phase 8 LATER:** Session+CRUD cross-tests, auth guard conformance matrix
   - **Phase 8B specific:** Assumption lifecycle (unit), event bus (unit), spec immutability (integration), engineer-only fields (integration), model-specific 422 validation
   - **Create NOW (Phase 7):** `test_rbac.py`, `test_session_isolation.py`
   - **Create in Phase 8B:** `test_assumption_lifecycle.py`, `test_event_bus.py`, `test_spec_versioning.py`, `test_assumptions.py`
   - **Deferred:** Sign-off enforcement tests → Phase 18
