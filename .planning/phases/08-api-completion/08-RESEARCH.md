# Phase 8: Backend API Completion — RESEARCH & ARCHITECTURE PLAN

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
| CRUD endpoints (7 resources) | ✅ 28 raw endpoints exist | Each has basic C, R, U, D |
| Auth guards | ✅ Phase 7 complete | `require_role()` factory + `get_current_user` |
| Pagination (offset+limit) | ✅ Basic impl exists | Via `PaginationParams` + `PaginatedResponse` schemas |
| Filtering on list endpoints | ❌ Partial | Only `catalog.py` has `kind` filter; others have none |
| Sorting on list endpoints | ❌ Missing | No `sort_by`/`order` params anywhere |
| Error code registry | ❌ Missing | Only auth has error codes (E401xxx, E403001, E429xxx) |
| OpenAPI spec frozen | ❌ Missing | No dedicated docs/OAS output |
| `max_100` enforcement | ⚠️ `le=1000` in schema | Must change to `le=100` per spec |

### 1.2 Library Recommendations

| Concern | Recommended | Why Not Alternative |
|---------|-------------|-------------------|
| **Filtering** | Custom Pydantic `FilterParams` per entity | `fastapi-filter` is unmaintained; SQLAlchemy-filtering libs add magic that breaks type safety. Custom is ~30 lines per entity. |
| **Sorting** | Custom `SortParams` (`sort_by`, `order`) enum-validated | `fastapi-query` is overkill; a 15-line Pydantic model with validated sort fields is cleaner. |
| **Pagination limit** | Change `PaginationParams.limit` `le=1000` → `le=100` | FastAPI spec says max 100; existing `le=1000` is a bug. |
| **Error codes** | Centralized `app/errors/registry.py` enum | FastAPI `exception_handlers` dict for global 404/422/500 |
| **OpenAPI** | FastAPI's built-in `/openapi.json` + `app/docs` for human-readable | No need for `redoc` or `swagger` — FastAPI ships both. Just freeze schema version. |

### 1.3 Pagination Fix

Current `PaginationParams` in `app/schemas/common.py`:
```python
class PaginationParams(BaseModel):
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=100, ge=1, le=1000)  # BUG: should be le=100
```

**Fix:** Change `le=1000` → `le=100`. This is a one-line change but affects all 7 list endpoints. Verify downstream consumers.

---

## 2. Architecture Patterns

### 2.1 Filtering Architecture

```
Request: GET /api/v1/catalog?kind=material&discipline=electrical&is_active=true
                                    │
                                    ▼
                        ┌─────────────────────┐
                        │  FilterParams model  │  1. Pydantic validates param names & types
                        │  (per-entity or      │  2. Converts to SQLAlchemy filter clauses
                        │   generic dict-based)│  3. Restricts to allowed filterable columns
                        └──────────┬──────────┘
                                   │
                                   ▼
                        ┌─────────────────────┐
                        │  BaseRepository     │  4. apply_filters(stmt, filters) → WHERE clauses
                        │  .get_multi_filtered │  5. Union of all filters (AND logic)
                        └─────────────────────┘
```

**Two approaches considered:**

| Approach | Pro | Con | Recommendation |
|----------|-----|-----|----------------|
| **A: Generic dict filter** | Single code path for all entities | Loses type safety; column name injection risk | ❌ Reject — too risky |
| **B: Per-entity `FilterParams` Pydantic model** | Type-safe; validated at edge; explicit allowed columns | 7 models to write (but each is ~5-10 lines) | ✅ **RECOMMENDED** |

### 2.2 Sorting Architecture

```
Request: GET /api/v1/catalog?sort_by=code&order=asc
                                    │
                                    ▼
                        ┌─────────────────────┐
                        │  SortParams(BaseModel)│  1. sort_by: Literal[field1, field2, ...]
                        │                      │  2. order: Literal["asc", "desc"]
                        └──────────┬──────────┘
                                   │
                                   ▼
                        ┌─────────────────────┐
                        │  apply_sorting()    │  3. Validate sort_by is in approved list
                        │  helper function    │  4. Apply .order_by(getattr(Model, sort_by).asc()|desc())
                        └─────────────────────┘
```

**Key constraint:** `sort_by` must be validated against a whitelist per model to prevent SQL injection through column names (SQLAlchemy's `order_by` is safe since it uses descriptors, but good practice to validate).

### 2.3 Error Code Registry

```
app/errors/
├── __init__.py
├── registry.py           ← Centralized error code definitions
└── handlers.py           ← FastAPI exception_handlers for global codes

Error code format: E[Layer][Category][Number]
  Layer: 4=API/HTTP, 0=Auth
  Category: 01=Not Found, 02=Validation, 03=Conflict, 04=Permission
  Number: 001-999 sequential per category

Examples:
  E404001 — Resource not found
  E422001 — Validation error  
  E409001 — Conflict (duplicate / version collision)
  E500001 — Internal server error
  E500002 — Database error
```

**Why FastAPI exception handlers instead of per-route code:** FastAPI allows global `exception_handler` registration for `HTTPException`, `RequestValidationError`, and `IntegrityError`. This means:
- 404 errors automatically get `E404001` code — no need to write it per route
- 422 validation errors automatically get `E422001` code
- Per-route errors can still override with custom codes where business logic demands it

### 2.4 OpenAPI Freezing

```
Strategy:
  1. Run the app, fetch /openapi.json
  2. Save to src/docs/openapi/scaffold-v1.0.0.json
  3. Commit to repo as the "frozen" spec
  4. Frontend Phase 10 generates client from this file
  5. Future API changes increment the spec version
  
Implementation:
  - Add a CLI command: python -m app.cli freeze_openapi
  - Or use pytest: test that current /openapi.json matches frozen file
```

---

## 3. Don't Hand-Roll

| What | Instead | Why |
|------|---------|-----|
| **Global 404/422 handling** | FastAPI `exception_handler` in `main.py` | Single place, not per-route |
| **Pydantic validation** | FastAPI's built-in `RequestValidationError` | Already works, just format the response |
| **OpenAPI export** | FastAPI's `app.openapi()` method | Zero code, one CLI call |
| **Pagination envelope** | Existing `PaginatedResponse` generic | Already works, just fix the max limit |
| **Dependency injection** | FastAPI `Depends()` for params | Already used — just add `FilterParams` / `SortParams` as dependencies |
| **Error code uniqueness** | Python `enum.Enum` or `enum.StrEnum` | Ensures no duplicate codes, IDE autocomplete |

---

## 4. Common Pitfalls

| Pitfall | Mitigation |
|---------|------------|
| **`sort_by` SQL injection via column name** | Validate against a `Literal` type or set of allowed column names. SQLAlchemy `order_by` is safe from injection, but invalid column names raise `AttributeError` at runtime. |
| **`limit` inconsistency** | ROADMAP says max 100; current code has `le=1000`. Fix `PaginationParams` and verify all tests still pass with `le=100`. |
| **N+1 on filtered list endpoints** | If filters reference relationships, use `selectinload` or `joinedload`. Current code has no eager loading — add it. |
| **Changing PaginatedResponse format** | As-is is fine. Don't change field names (`items`, `total`, `offset`, `limit`) until Phase 10 frontend is built. |
| **Over-filtering vs under-filtering** | String filters should use `ilike` for partial match, not `==` for exact match. Numeric and boolean filters should use `==`. |
| **Sort on computed/JSONB columns** | JSONB sort is expensive and complex. Whitelist only indexed/primitive columns for `sort_by`. |
| **OpenAPI drift** | After freezing, add a CI check: `python -c "from app.main import app; spec=app.openapi(); import json; frozen=json.load(open('src/docs/openapi/scaffold-v1.0.0.json')); assert spec == frozen"` |

---

## 5. Code Examples

### 5.1 Generic Filter/Sort Parameter Models

```python
# app/schemas/filters.py — NEW

from typing import Literal, Optional
from pydantic import BaseModel, Field

class SortParams(BaseModel):
    """Generic sort parameters."""
    sort_by: str = Field(default="created_at", description="Field to sort by")
    order: Literal["asc", "desc"] = Field(default="desc", description="Sort direction")

class CatalogFilterParams(BaseModel):
    """Filterable fields for CatalogEntry list endpoint."""
    kind: Optional[str] = Field(default=None, description="Filter by entry kind")
    discipline: Optional[str] = Field(default=None, description="Filter by discipline")
    is_active: Optional[bool] = Field(default=None, description="Filter by active status")

    ALLOWED_SORT_COLUMNS: set[str] = {"code", "name", "kind", "discipline", "created_at", "updated_at"}

class ProjectFilterParams(BaseModel):
    """Filterable fields for Project list endpoint."""
    status: Optional[str] = Field(default=None, description="Filter by status")
    code: Optional[str] = Field(default=None, description="Filter by code (partial match)")

    ALLOWED_SORT_COLUMNS: set[str] = {"code", "name", "status", "created_at", "updated_at"}

class FloorFilterParams(BaseModel):
    """Filterable fields for Floor list endpoint."""
    floor_number: Optional[int] = Field(default=None, description="Filter by floor number")

    ALLOWED_SORT_COLUMNS: set[str] = {"floor_number", "name", "created_at"}

class RoomFilterParams(BaseModel):
    """Filterable fields for Room list endpoint."""
    floor_id: Optional[str] = Field(default=None, description="Filter by floor UUID")
    room_type: Optional[str] = Field(default=None, description="Filter by room type")
    room_code: Optional[str] = Field(default=None, description="Filter by room code")

    ALLOWED_SORT_COLUMNS: set[str] = {"room_code", "name", "room_type", "area_sqm", "created_at", "sort_order"}

class ElementFilterParams(BaseModel):
    """Filterable fields for RoomElement list endpoint."""
    kind: Optional[str] = Field(default=None, description="Filter by element kind")
    element_type: Optional[str] = Field(default=None, description="Filter by element type")

    ALLOWED_SORT_COLUMNS: set[str] = {"kind", "element_type", "created_at"}

class SpecFilterParams(BaseModel):
    """Filterable fields for ProjectSpec list endpoint."""
    version: Optional[int] = Field(default=None, description="Filter by version number")
    status: Optional[str] = Field(default=None, description="Filter by spec status")

    ALLOWED_SORT_COLUMNS: set[str] = {"version", "status", "created_at"}

class ConversationFilterParams(BaseModel):
    """Filterable fields for Conversation list endpoint."""
    topic: Optional[str] = Field(default=None, description="Filter by topic")

    ALLOWED_SORT_COLUMNS: set[str] = {"conversation_no", "topic", "created_at", "updated_at"}
```

### 5.2 Repository Helper for Filtering and Sorting

```python
# app/repositories/base.py — MODIFY: add apply_filters and apply_sorting

from typing import Any, Sequence
from sqlalchemy import Select, asc, desc

class BaseRepository(Generic[ModelType]):
    # ... existing methods ...

    def _apply_filters(
        self, stmt: Select, filters: dict[str, Any]
    ) -> Select:
        """Apply AND filters to a SELECT statement.
        
        Strings use ilike for partial match; exact match for others.
        Skips None values (unset filters).
        """
        model = self.model
        for field, value in filters.items():
            if value is None:
                continue
            column = getattr(model, field, None)
            if column is None:
                continue
            if isinstance(value, str):
                stmt = stmt.where(column.ilike(f"%{value}%"))
            else:
                stmt = stmt.where(column == value)
        return stmt

    def _apply_sorting(
        self, stmt: Select, sort_by: str, order: str = "desc",
        allowed_columns: set[str] | None = None,
    ) -> Select:
        """Apply ORDER BY with column whitelist validation."""
        model = self.model
        column = getattr(model, sort_by, None)
        if column is None:
            return stmt  # fall back to default ordering
        
        if allowed_columns and sort_by not in allowed_columns:
            return stmt  # column not in whitelist — skip
        
        order_func = asc if order == "asc" else desc
        stmt = stmt.order_by(order_func(column))
        return stmt

    async def get_multi_filtered(
        self, *, offset: int = 0, limit: int = 100,
        filters: dict[str, Any] | None = None,
        sort_by: str = "created_at", order: str = "desc",
        allowed_sort_columns: set[str] | None = None,
        extra_where: list[Any] | None = None,
    ) -> tuple[Sequence[ModelType], int]:
        """Paginated listing with filters and sorting.
        
        Args:
            filters: dict of {field_name: value} for WHERE clauses
            sort_by: column name to sort by
            order: "asc" or "desc"
            allowed_sort_columns: whitelist for sort_by validation
            extra_where: additional WHERE clauses (e.g. for project scoping)
        """
        model = self.model
        
        # Base query
        base_stmt = select(model)
        if extra_where:
            base_stmt = base_stmt.where(*extra_where)
        
        # Apply filters
        if filters:
            base_stmt = self._apply_filters(base_stmt, filters)
        
        # Apply sorting
        base_stmt = self._apply_sorting(
            base_stmt, sort_by, order, allowed_sort_columns
        )
        
        # Count
        count_stmt = select(func.count()).select_from(model)
        if extra_where:
            count_stmt = count_stmt.where(*extra_where)
        if filters:
            for field, value in filters.items():
                if value is None:
                    continue
                column = getattr(model, field, None)
                if column is None:
                    continue
                if isinstance(value, str):
                    count_stmt = count_stmt.where(column.ilike(f"%{value}%"))
                else:
                    count_stmt = count_stmt.where(column == value)
        count_result = await self.db.execute(count_stmt)
        total: int = count_result.scalar_one()
        
        # Paginate
        stmt = base_stmt.offset(offset).limit(limit)
        result = await self.db.execute(stmt)
        items = result.scalars().all()
        
        return items, total
```

### 5.3 Error Code Registry

```python
# app/errors/registry.py — NEW

from enum import StrEnum

class ErrorCode(StrEnum):
    # --- 401 Unauthorized ---
    E401000 = "E401000"  # Missing authorization header
    E401001 = "E401001"  # Token expired or invalid
    E401002 = "E401002"  # User not found or inactive
    E401003 = "E401003"  # Session revoked — token theft
    E401004 = "E401004"  # Refresh token expired or missing
    E401005 = "E401005"  # TOTP required
    E401006 = "E401006"  # Invalid TOTP code

    # --- 403 Forbidden ---
    E403001 = "E403001"  # Insufficient permissions

    # --- 404 Not Found ---
    E404001 = "E404001"  # Resource not found

    # --- 409 Conflict ---
    E409001 = "E409001"  # Generic conflict / duplicate
    E409002 = "E409002"  # Version conflict

    # --- 422 Validation Error ---
    E422001 = "E422001"  # Request validation error

    # --- 429 Rate Limited ---
    E429001 = "E429001"  # Global rate limit exceeded
    E429002 = "E429002"  # Login brute-force limit

    # --- 500 Internal ---
    E500001 = "E500001"  # Internal server error
    E500002 = "E500002"  # Database error


class ErrorResponse(BaseModel):
    """Standard error response body."""
    code: str
    message: str
    details: dict | None = None
```

```python
# app/errors/handlers.py — NEW

from fastapi import Request, HTTPException, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.errors.registry import ErrorCode, ErrorResponse


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """Handle HTTPException with error codes."""
    detail = exc.detail if isinstance(exc.detail, dict) else {"code": f"E{exc.status_code}001", "message": str(exc.detail)}
    return JSONResponse(
        status_code=exc.status_code,
        content=detail,
        headers=getattr(exc, "headers", None),
    )


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Handle Pydantic validation errors with E422001."""
    errors = exc.errors()
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "code": ErrorCode.E422001,
            "message": "Request validation error",
            "details": [
                {"loc": e["loc"], "msg": e["msg"], "type": e["type"]}
                for e in errors
            ],
        },
    )


async def integrity_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Handle SQLAlchemy IntegrityError as 409 Conflict."""
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={
            "code": ErrorCode.E409001,
            "message": "Resource conflict — possible duplicate or FK violation",
        },
    )
```

### 5.4 Wiring in main.py

```python
# app/main.py — MODIFY: add exception handlers

from app.errors.handlers import (
    http_exception_handler,
    validation_exception_handler,
    integrity_error_handler,
)
from sqlalchemy.exc import IntegrityError

def create_application() -> FastAPI:
    app = FastAPI(title="SCAFFOLD API", version="1.0.0", ...)
    
    # Exception handlers
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(IntegrityError, integrity_error_handler)
    
    # ... rest of setup
```

### 5.5 Updated Route Example (catalog.py)

```python
# app/api/catalog.py — MODIFY: add filtering + sorting to list endpoint

from app.schemas.filters import CatalogFilterParams, SortParams

@router.get("", response_model=PaginatedResponse[CatalogEntryRead])
async def list_catalog_entries(
    filters: CatalogFilterParams = Depends(),
    sort: SortParams = Depends(),
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> PaginatedResponse[CatalogEntryRead]:
    repo = BaseRepository(CatalogEntry, db)
    
    # Build filter dict from filter params
    filter_dict = filters.model_dump(exclude_none=True)
    
    items, total = await repo.get_multi_filtered(
        offset=pagination.offset,
        limit=pagination.limit,
        filters=filter_dict,
        sort_by=sort.sort_by,
        order=sort.order,
        allowed_sort_columns=CatalogFilterParams.ALLOWED_SORT_COLUMNS,
    )
    
    return PaginatedResponse(
        items=items, total=total,
        offset=pagination.offset, limit=pagination.limit,
    )
```

---

## 6. File Structure

### 6.1 Files to Create

```
src/backend/app/
├── errors/                              ← NEW: Error handling package
│   ├── __init__.py
│   ├── registry.py                      ← ErrorCode enum, ErrorResponse schema
│   └── handlers.py                      ← exception_handlers for 404/422/500/IntegrityError
│
├── schemas/
│   └── filters.py                       ← NEW: FilterParams + SortParams per entity
│
└── cli/                                 ← NEW: CLI commands
    ├── __init__.py
    └── freeze_openapi.py                ← CLI to export frozen OpenAPI spec

src/docs/openapi/                        ← NEW: Frozen OpenAPI specs
└── scaffold-v1.0.0.json                 ← Frozen spec (generated, not hand-written)
```

### 6.2 Existing Files to Modify

| File | Changes |
|------|---------|
| `app/schemas/common.py` | Change `PaginationParams.limit` `le=1000` → `le=100` |
| `app/repositories/base.py` | Add `_apply_filters()`, `_apply_sorting()`, `get_multi_filtered()` |
| `app/main.py` | Register exception handlers for HTTPException, RequestValidationError, IntegrityError |
| `app/api/catalog.py` | Add `FilterParams` + `SortParams` Depends to list endpoint; use `get_multi_filtered()` |
| `app/api/projects.py` | Same as catalog |
| `app/api/floors.py` | Same as catalog (plus keep project_id scoping) |
| `app/api/rooms.py` | Same as catalog (plus keep project_id scoping) |
| `app/api/elements.py` | Same as catalog (plus keep room_id scoping) |
| `app/api/specs.py` | Same as catalog (plus keep project_id scoping) |
| `app/api/conversations.py` | Same as catalog (plus keep project_id scoping) |
| `tests/api/test_catalog.py` | Add tests for sorting + multi-filter |
| `tests/api/test_projects.py` | Add tests for sorting + status/code filter |
| `tests/api/test_floors.py` | Add tests for sorting + floor_number filter |
| `tests/api/test_rooms.py` | Add tests for sorting + room_type filter |
| `tests/api/test_elements.py` | Add tests for sorting + kind filter |
| `tests/api/test_specs.py` | Add tests for sorting + version filter |
| `tests/api/test_conversations.py` | Add tests for sorting |

### 6.3 Files to Remove / Deprecate

| File | Reason |
|------|--------|
| `app/auth/constants.py` | Move auth error codes to `app/errors/registry.py` (keep alias for backward compat) |
| `app/auth/errors.py` | Deprecate individual `raise_*` helpers in favor of global handlers + registry |

---

## 7. Wave Implementation Order

### Wave 1 — Foundation (Parallel, no code interdependency)

| Task | Files | Est. Effort |
|------|-------|-------------|
| **1a. Pagination limit fix** | `schemas/common.py` — `le=1000` → `le=100` | 0.1 hr |
| **1b. Error code registry** | `errors/__init__.py`, `errors/registry.py` | 0.5 hr |
| **1c. Global exception handlers** | `errors/handlers.py`, `main.py` wiring | 0.5 hr |
| **1d. Filter + Sort schemas** | `schemas/filters.py` — all 7 FilterParams + SortParams | 1 hr |
| **1e. Repository helpers** | `repositories/base.py` — add `_apply_filters`, `_apply_sorting`, `get_multi_filtered` | 1 hr |
| **1f. OpenAPI freeze CLI** | `cli/freeze_openapi.py` | 0.5 hr |
| **1g. Deprecate old auth errors** | `auth/constants.py` keep aliases, `errors.py` mark as deprecated | 0.5 hr |

### Wave 2 — Apply Filtering + Sorting to All 7 Routes (Sequential, each route is independent)

Apply the same pattern to each route file. Can be parallelized, but do one first as reference.

| Task | Files | Depends On |
|------|-------|------------|
| **2a. Catalog list** | `api/catalog.py` — add FilterParams + SortParams | 1d, 1e |
| **2b. Projects list** | `api/projects.py` — add FilterParams + SortParams | 2a (pattern) |
| **2c. Floors list** | `api/floors.py` — add FilterParams + SortParams | 2a (pattern) |
| **2d. Rooms list** | `api/rooms.py` — add FilterParams + SortParams | 2a (pattern) |
| **2e. Elements list** | `api/elements.py` — add FilterParams + SortParams | 2a (pattern) |
| **2f. Specs list** | `api/specs.py` — add FilterParams + SortParams | 2a (pattern) |
| **2g. Conversations list** | `api/conversations.py` — add FilterParams + SortParams | 2a (pattern) |

### Wave 3 — OpenAPI Freezing + Docs

| Task | Files | Depends On |
|------|-------|------------|
| **3a. Generate frozen spec** | Run `python -m app.cli.freeze_openapi` | 2a-2g (routes stable) |
| **3b. Final review** | Review `/openapi.json` endpoint coverage | 3a |

### Wave 4 — Integration Tests (Depends on Wave 2)

| Task | Files | Depends On |
|------|-------|------------|
| **4a. Test: catalog filtering + sorting** | `tests/api/test_catalog.py` add tests | 2a |
| **4b. Test: projects filtering + sorting** | `tests/api/test_projects.py` add tests | 2b |
| **4c. Test: floors filtering + sorting** | `tests/api/test_floors.py` add tests | 2c |
| **4d. Test: rooms filtering + sorting** | `tests/api/test_rooms.py` add tests | 2d |
| **4e. Test: elements filtering + sorting** | `tests/api/test_elements.py` add tests | 2e |
| **4f. Test: specs filtering + sorting** | `tests/api/test_specs.py` add tests | 2f |
| **4g. Test: conversations filtering + sorting** | `tests/api/test_conversations.py` add tests | 2g |
| **4h. Test: error codes (404, 422, 409)** | New `tests/api/test_error_codes.py` | 1b, 1c |
| **4i. Test: pagination max limit** | Add to `tests/api/test_common.py` | 1a |
| **4j. Test: OpenAPI endpoint coverage** | `tests/api/test_openapi.py` — verify 28 endpoints | 3a |

### Wave 5 — Harden

| Task | Files | Depends On |
|------|-------|------------|
| **5a. N+1 audit on list endpoints** | Review all list endpoints for eager loading | 2a-2g |
| **5b. CI check for OpenAPI drift** | GitHub Actions step | 3a |
| **5c. Error code documentation** | Update `src/docs/policies/` | 1b |

### Parallelism Strategy

```
Day 1:  Wave 1 (all parallel except 1e depends on 1d)
Day 2:  Wave 2 (2a first, then 2b-2g in parallel)
Day 3:  Wave 3 + Wave 4 start (4a-4g in parallel with 4h)
Day 4:  Wave 4 finish + Wave 5
```

---

## 8. Test Strategy Verdict

> **Cross-phase analysis of which tests belong where.**

### Tests Already Written (Phase 7 Complete)

| Test File | Coverage | Status |
|-----------|----------|--------|
| `test_auth.py` | Register, login, refresh, reuse detection, logout, sessions list, rate limit, expired/invalid JWT | ✅ Complete |
| `test_totp.py` | TOTP enroll, verify, recovery codes | ✅ Complete |
| `test_catalog.py` | CRUD + basic kind filter | ✅ Complete |
| `test_projects.py` | CRUD + pagination | ✅ Complete |
| `test_floors.py` | CRUD + nested project validation | ✅ Complete |
| `test_rooms.py` | CRUD + nested project + floor validation | ✅ Complete |
| `test_elements.py` | CRUD + nested room validation | ✅ Complete |
| `test_specs.py` | CRUD + version auto-increment | ✅ Complete |
| `test_conversations.py` | CRUD + conversation_no auto-increment + messages | ✅ Complete |

### Test Verdict per Category

#### Category 1: Multi-Session Tests (login 2 devices → revoke one → verify other works)

**Verdict: Phase 7 (DO NOW)**

**Rationale:**
- Phase 7 UAT item 8: "User can list active sessions and revoke one session" 
- Phase 7 UAT item 9: "User can revoke all sessions; all refresh attempts fail afterward"
- These tests directly validate UAT criteria 8-9 for session management
- The test infrastructure (test_auth.py, conftest fixtures) is already built for Phase 7
- Adding to `test_auth.py` `TestSessions` class — or better, a new `test_session_isolation.py`

**What to test:**
1. Login on device A → get refresh cookie
2. Login on device B → get different refresh cookie
3. List sessions → expect `total >= 2`
4. Revoke session for device A (by session_id)
5. Device A tries refresh → 401 (session revoked)
6. Device B tries refresh → 200 (still valid)

#### Category 2: Session+CRUD Cross-Tests (login → create project → add floor → delete → verify cascade)

**Verdict: Phase 8 (DO LATER)**

**Rationale:**
- This is an **integration cross-test** that tests the full stack: auth + CRUD + cascade
- It depends on Phase 8's filtering/sorting/error code improvements to make assertions reliable
- The test belongs in `tests/api/test_cross_cutting.py` (new file)
- Phase 8 UAT includes endpoint coverage verification
- Also covers: does `DELETE /projects` cascade to floors/rooms/elements? (FK behavior, not auth)

**What to test (in Phase 8):**
1. Register → login → get JWT
2. Create project → verify 201
3. Add floor under project → verify FK constraint
4. Add room under floor → verify cascade exists
5. Delete project → verify floor/room cascade-deleted or RESTRICT
6. Verify with expired token mid-flow → 401 (cross-cut with Category 4)

#### Category 3: Null/Error Handling Tests (POST /auth/register without email → 422, missing fields, wrong types)

**Verdict: Phase 7 (DO NOW)**

**Rationale:**
- These are **input validation tests** that should exist alongside the Phase 7 auth endpoints
- Phase 7 UAT already expects error codes: "Expired token → 401 with error code E401001"
- Phase 7 creates the `RegisterRequest`, `LoginRequest` schemas — testing their validation boundaries is part of shipping Phase 7
- Missing: `test_auth.py` currently has no negative validation tests (no-email, short password, wrong types)
- **Add these to `test_auth.py` now** — they're the most basic kind of test and cost almost nothing

**What to test (add to `test_auth.py` `TestRegister` class):**
1. POST /auth/register with missing email → 422
2. POST /auth/register with empty password → 422
3. POST /auth/register with int instead of string for email → 422
4. POST /auth/login with wrong password → 401 (or 403 after rate limit)
5. POST /auth/login with non-existent email → 401
6. POST /api/v1/projects with missing owner_id → 422

**NOTE:** These currently return 422 from Pydantic. After Phase 8 Wave 1b (error code registry), these will carry `E422001`. Both the 422 status check and the future error code check are valid — the 422 assertion won't break when you add error codes.

#### Category 4: Auth Expired Mid-Flow (token expires during CRUD → 401)

**Verdict: Phase 7 (DO NOW — add minimal test)**

**Rationale:**
- Phase 7 already has `test_expired_token_returns_401_E401001` in `test_auth.py`
- This category is the same test applied to CRUD endpoints instead of just `/auth/sessions`
- It uses the same mechanism (create expired JWT, try to access protected endpoint)
- But it's a **pattern test** — once you prove 1 endpoint returns 401 for expired tokens, testing all 7 is diminishing returns

**What to test in Phase 7:**
- Add 1 more test in `TestTokenValidation` in `test_auth.py`:
  - Create expired JWT → try `GET /api/v1/catalog` → expect 401
  - This proves the `require_role` dependency chain works for non-auth routes

**Defer to Phase 8:**
- Full matrix: all 7 resources × expired token → 401
- This is only needed if Phase 8 UAT explicitly requires "Auth guard on every endpoint" verification
- But actually, Phase 8 UAT says this: "Auth guard: no token → 401, wrong role → 403 on every endpoint"

#### Category 5: Role Isolation (different roles can't access each other's data)

**Verdict: Phase 7 (core test) + Phase 8 (extend to all endpoints)**

**Rationale:**
- Phase 7 UAT items 13-14: "RBAC positive" and "RBAC negative" tests
- Phase 7 UAT item 15: "Wrong role → 403 with error code E403001"
- These are **Phase 7 deliverables** that should have tests in Phase 7

**What to test in Phase 7 (add to `test_auth.py` or new `test_rbac.py`):**
1. Create user with role "Project Owner" → access owner-allowed endpoint → 200
2. Create user with role "Contractor" → try POST /api/v1/projects → 403
3. Create user with role "Project Owner" → try admin endpoint → 403 (if admin-only exists)
4. No token → 401 on protected endpoint

**Defer to Phase 8:**
- Extend role isolation to ALL 7 resources (prove every endpoint has auth guard)
- This is listed in Phase 8 UAT: "Auth guard: no token → 401, wrong role → 403 on every endpoint"
- Create a conformance matrix test in Phase 8 Wave 4: `test_auth_guards_conformance.py`

### Summary Table

| Test Category | Phase 7 (NOW) | Phase 8 (LATER) | Deferred |
|---------------|---------------|-----------------|----------|
| **1. Multi-Session** | ✅ `test_session_isolation.py` — 2 devices revoke 1 | — | — |
| **2. Session+CRUD Cross** | — | ✅ `test_cross_cutting.py` | — |
| **3. Null/Error Handling** | ✅ Add to `test_auth.py` `TestRegister` | ✅ Extend with error codes after Phase 8 Wave 1b | — |
| **4. Auth Expired Mid-Flow** | ✅ 1 more test in `TestTokenValidation` | ✅ Conformance matrix: 7 endpoints × expired token | — |
| **5. Role Isolation** | ✅ `test_rbac.py` — positive + negative per role | ✅ Conformance: all 7 endpoints × all roles | — |

### Recommendation: Create These New Test Files NOW (Phase 7)

```
src/backend/tests/api/
├── test_rbac.py                    ← NEW NOW: role isolation (positive + negative)
├── test_session_isolation.py      ← NEW NOW: multi-session revoke tests
├── test_cross_cutting.py          ← NEW LATER (Phase 8)
└── test_auth_guards_conformance.py ← NEW LATER (Phase 8)
```

---

## GSD RESEARCH COMPLETE — Phase 8

### Summary

1. **Standard Stack:** Custom Pydantic `FilterParams` + `SortParams` per entity (not library-based), FastAPI built-in exception handlers for error codes, FastAPI built-in OpenAPI for spec freezing.

2. **File Structure:**
   - **NEW:** `app/errors/registry.py`, `app/errors/handlers.py`, `app/schemas/filters.py`, `app/cli/freeze_openapi.py`, `src/docs/openapi/scaffold-v1.0.0.json`
   - **MODIFY:** `app/schemas/common.py` (limit fix), `app/repositories/base.py` (filter/sort helpers), `app/main.py` (exception handlers), all 7 route files (filter/sort params)

3. **Wave Order:** 
   - Wave 1: Foundation (error codes, filter schemas, repo helpers, pagination fix) — parallel
   - Wave 2: Apply to all 7 routes — sequential pattern from catalog out
   - Wave 3: OpenAPI freeze
   - Wave 4: Integration tests
   - Wave 5: Harden (N+1 audit, CI drift check)

4. **Test Strategy Verdict:**
   - **Phase 7 NOW:** Multi-session tests, null/error handling (basic 422), expired token (1 more test), role isolation (core tests)
   - **Phase 8 LATER:** Session+CRUD cross-tests, full auth guard conformance matrix (7×role×endpoint), extend null handling tests with error codes
   - **Create NOW:** `test_rbac.py`, `test_session_isolation.py`
   - **Create LATER:** `test_cross_cutting.py`, `test_auth_guards_conformance.py`
