# Wave 1 — Auth Guard (Project Access Control)

**Document:** `01_WAVE1_AUTH_GUARD.md`
**Status:** READY FOR IMPLEMENTATION
**Priority:** P0 (Security)
**Estimated Effort:** 2-3 days
**Owner:** TBD (single agent)
**Blocks:** Waves 2, 3, 4

**MANDATORY CURRENT-CODE OVERLAY:** Read
`2026-05-19_REFACTOR_CODE_WIRING_CORRECTIONS.md` before implementing. Wave 1
is partially implemented in `src/backend/app/security/project_access.py`; do
not recreate it from scratch. Complete child-resource access checks using the
current AsyncSession/model wiring from the overlay.

---

## Table of Contents

```
0. Pre-Flight (read first)
1. Problem Statement
2. Solution Architecture
3. The Shared Dependency
4. Per-Route Changes (with before/after)
5. Schema Changes
6. Response Policy (403 vs 404)
7. Tests
8. Acceptance Criteria
9. Rollback Plan
10. Common Pitfalls
```

---

## 0. Pre-Flight

Before starting Wave 1:

```
1. Read 00_REFACTOR_MASTER_PLAN.md sections 1, 5.1, 6, 7, 11
2. Pull latest main; Phase 11B must be merged
3. Run baseline tests: backend pytest passes, frontend npm test passes
4. Resolve pending decisions:
   - §7-A: 403 vs 404 policy (recommend 404 for read, 403 for write — see §6 below)
   - §7-B: Does ProjectMember table exist?
        Run: grep -r "ProjectMember" src/backend/app/models/
        If exists → use it
        If not → use simpler Project.owner_id check for v1; add ProjectMember in Wave 1.1
```

---

## 1. Problem Statement

### 1.1 Current State (Vulnerable)

Multiple backend routes authenticate the user via JWT but DO NOT verify that the authenticated user owns or belongs to the project/design_run/export they are accessing.

**Evidence from Phase 11B audit:**

```python
# src/backend/app/api/brief.py (line ~337)
# WRONG — only checks Project EXISTS, not who owns it
project = db.query(Project).filter(Project.id == project_id).first()
if not project:
    raise HTTPException(404, "Project not found")
# ⚠ Any authenticated user can submit brief for ANY project
```

```python
# src/backend/app/api/exports.py (line ~233)
# WRONG — fetches export by ID with no project/user check
export = db.query(Export).filter(Export.id == export_id).first()
if not export:
    raise HTTPException(404, "Export not found")
return FileResponse(export.path)
# ⚠ Knowing an export UUID lets any authenticated user download it
```

```python
# src/backend/app/api/canvas.py
# WRONG — checks project but not whether design_run belongs to it
project = db.query(Project).filter(Project.id == project_id).first()
if run_id:
    run = db.query(DesignRun).filter(DesignRun.id == run_id).first()
    # ⚠ run could be from a DIFFERENT project
```

### 1.2 Impact

```
Severity:  CRITICAL
Class:     IDOR (Insecure Direct Object Reference) — OWASP Top 10 #1
Exposure:  Read + Write + Generate work on cross-tenant resources
Legal:     Potential PDPA breach (Thailand Personal Data Protection Act)
           Penalty up to ฿5,000,000 + criminal liability for officers
```

### 1.3 Scope of Vulnerable Routes

| Module | Route Pattern | Method | Vulnerability |
|---|---|---|---|
| projects.py | `/projects` | GET | Lists all projects, not just user's |
| projects.py | `/projects` | POST | Accepts owner_id from request body |
| projects.py | `/projects/{id}` | GET/PATCH/DELETE | No owner check |
| brief.py | `/projects/{id}/brief` | POST | No owner check |
| canvas.py | `/projects/{id}/canvas` | GET | Loose project check |
| canvas.py | `/projects/{id}/canvas?run_id=X` | GET | run_id not joined to project |
| design_runs.py | `/projects/{id}/design-runs` | GET/POST | No owner check |
| design_runs.py | `/design-runs/{run_id}` | GET | No project join |
| exports.py | `/design-runs/{run_id}/exports` | GET/POST | No project join |
| exports.py | `/exports/{export_id}/download` | GET | No project join |
| package_bundles.py | `/projects/{id}/packages` | GET/POST | Loose project check |
| schedule.py | `/projects/{id}/schedule` | GET | (Verify path) |

**Total:** ~12 endpoint patterns need guard.

---

## 2. Solution Architecture

### 2.1 Pattern: Shared FastAPI Dependency

FastAPI dependencies are reusable injections that run before the endpoint handler. We use one dependency per resource type:

```python
require_project_access      # for routes with {project_id}
require_design_run_access   # for routes with {run_id}
require_export_access       # for routes with {export_id}
```

Each dependency:
1. Loads the resource from DB
2. Joins back to Project
3. Verifies current user has required role on the Project
4. Returns the validated resource (or raises HTTPException)

### 2.2 Why a Dependency (not middleware, not decorator)

```
Middleware:  runs on every request; can't access route params cleanly
Decorator:   doesn't integrate with FastAPI Depends() chain
Dependency:  composable, testable, type-hinted, can be overridden in tests ✓
```

### 2.3 Why One Dependency Per Resource Type

```
Single generic dependency: complex polymorphism, hard to test
Per-resource dependency:   clear contract, type-safe return, easy override ✓
```

### 2.4 Role Policy

```python
class AccessPolicy(Enum):
    READ = "read"        # any project member
    WRITE = "write"      # owner or assigned engineer
    OWNER_ONLY = "owner" # only the project owner
    ENGINEER = "engineer" # only the assigned engineer
    ADMIN = "admin"      # admin role
```

The dependency takes a `policy` parameter to scale across read/write distinction.

---

## 3. The Shared Dependency

### 3.1 New File: `src/backend/app/security/project_access.py`

Full reference implementation:

```python
"""Project access control dependencies.

These FastAPI dependencies enforce that the authenticated user has the
required role on a Project before allowing access to project-scoped resources.

Usage:
    @router.get("/projects/{project_id}")
    async def read_project(
        project: Project = Depends(require_project_access(AccessPolicy.READ)),
    ):
        return project

    @router.delete("/projects/{project_id}")
    async def delete_project(
        project: Project = Depends(require_project_access(AccessPolicy.OWNER_ONLY)),
    ):
        ...

The dependency loads the Project, verifies access, and returns the loaded
Project — so the endpoint doesn't need to re-query.
"""

from enum import Enum
from typing import Callable
from uuid import UUID

from fastapi import Depends, HTTPException, Path, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.auth import get_current_user
from app.models.project import Project
from app.models.user import User
from app.models.design_run import DesignRun
from app.models.export import Export


class AccessPolicy(str, Enum):
    READ = "read"
    WRITE = "write"
    OWNER_ONLY = "owner"
    ENGINEER = "engineer"
    ADMIN = "admin"


class ProjectAccessError(HTTPException):
    """Raised when user has no access. Returns 404 to avoid leaking existence."""

    def __init__(self, detail: str = "Project not found"):
        super().__init__(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


class ProjectForbiddenError(HTTPException):
    """Raised when user has access but not the required role."""

    def __init__(self, detail: str = "Insufficient permissions"):
        super().__init__(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def _check_project_role(project: Project, user: User, policy: AccessPolicy) -> bool:
    """Return True if user satisfies policy for project."""
    if user.role == "admin":
        return True

    if policy == AccessPolicy.READ:
        # Owner OR any member with role
        return project.owner_id == user.id or _is_project_member(project, user)

    if policy == AccessPolicy.WRITE:
        # Owner OR engineer assigned to project
        return project.owner_id == user.id or _is_assigned_engineer(project, user)

    if policy == AccessPolicy.OWNER_ONLY:
        return project.owner_id == user.id

    if policy == AccessPolicy.ENGINEER:
        return _is_assigned_engineer(project, user)

    if policy == AccessPolicy.ADMIN:
        return False  # only admin role bypasses; checked at top

    return False


def _is_project_member(project: Project, user: User) -> bool:
    """Check ProjectMember table. Fallback to owner_id only if table absent."""
    # If ProjectMember model exists:
    # return any(m.user_id == user.id for m in project.members)
    # If not (Wave 1 v1):
    return project.owner_id == user.id


def _is_assigned_engineer(project: Project, user: User) -> bool:
    """Check whether user is the assigned engineer for project."""
    if user.role != "engineer":
        return False
    # If project has engineer_id field:
    # return project.engineer_id == user.id
    # Fallback for Wave 1 v1:
    return project.owner_id == user.id  # treat owner as engineer if no separate role


def require_project_access(
    policy: AccessPolicy = AccessPolicy.READ,
) -> Callable[..., Project]:
    """Factory returning a FastAPI dependency that enforces project access.

    Args:
        policy: required access level

    Returns:
        Dependency function that returns the validated Project
    """

    def _dep(
        project_id: UUID = Path(..., description="Project UUID"),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
    ) -> Project:
        project = db.query(Project).filter(Project.id == project_id).first()
        if project is None:
            # 404 — do not reveal whether project exists
            raise ProjectAccessError()

        if not _check_project_role(project, current_user, policy):
            # 404 for read (no existence leak), 403 for write
            if policy == AccessPolicy.READ:
                raise ProjectAccessError()
            raise ProjectForbiddenError()

        return project

    return _dep


def require_design_run_access(
    policy: AccessPolicy = AccessPolicy.READ,
) -> Callable[..., DesignRun]:
    """Like require_project_access but takes run_id, joins to project."""

    def _dep(
        run_id: UUID = Path(..., description="Design run UUID"),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
    ) -> DesignRun:
        run = (
            db.query(DesignRun)
            .join(Project, DesignRun.project_id == Project.id)
            .filter(DesignRun.id == run_id)
            .first()
        )
        if run is None:
            raise ProjectAccessError(detail="Design run not found")

        if not _check_project_role(run.project, current_user, policy):
            if policy == AccessPolicy.READ:
                raise ProjectAccessError(detail="Design run not found")
            raise ProjectForbiddenError()

        return run

    return _dep


def require_export_access(
    policy: AccessPolicy = AccessPolicy.READ,
) -> Callable[..., Export]:
    """Like require_design_run_access but takes export_id, joins via run to project."""

    def _dep(
        export_id: UUID = Path(..., description="Export UUID"),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
    ) -> Export:
        export = (
            db.query(Export)
            .join(DesignRun, Export.design_run_id == DesignRun.id)
            .join(Project, DesignRun.project_id == Project.id)
            .filter(Export.id == export_id)
            .first()
        )
        if export is None:
            raise ProjectAccessError(detail="Export not found")

        if not _check_project_role(export.design_run.project, current_user, policy):
            if policy == AccessPolicy.READ:
                raise ProjectAccessError(detail="Export not found")
            raise ProjectForbiddenError()

        return export

    return _dep
```

### 3.2 New File: `src/backend/app/security/__init__.py`

```python
"""Security utilities — auth guards, permission policies."""

from app.security.project_access import (
    AccessPolicy,
    ProjectAccessError,
    ProjectForbiddenError,
    require_project_access,
    require_design_run_access,
    require_export_access,
)

__all__ = [
    "AccessPolicy",
    "ProjectAccessError",
    "ProjectForbiddenError",
    "require_project_access",
    "require_design_run_access",
    "require_export_access",
]
```

---

## 4. Per-Route Changes

### 4.1 `src/backend/app/api/projects.py`

#### Pattern: Project listing must scope to current user

**BEFORE** (vulnerable — lists ALL projects):

```python
@router.get("/", response_model=list[ProjectRead])
def list_projects(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # ⚠ Returns every project; current_user only used for auth
    return db.query(Project).all()
```

**AFTER** (scoped):

```python
@router.get("/", response_model=list[ProjectRead])
def list_projects(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List projects accessible to current user."""
    if current_user.role == "admin":
        return db.query(Project).all()

    # Owner OR member
    return (
        db.query(Project)
        .filter(
            (Project.owner_id == current_user.id)
            # | Project.members.any(user_id=current_user.id)  # if ProjectMember exists
        )
        .all()
    )
```

#### Pattern: Project creation must NOT accept owner_id from request

**BEFORE** (vulnerable — caller can set owner_id to anyone):

```python
@router.post("/", response_model=ProjectRead)
def create_project(
    payload: ProjectCreate,  # ⚠ has owner_id field
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = Project(**payload.model_dump())  # uses caller's owner_id
    db.add(project)
    db.commit()
    return project
```

**AFTER** (owner from session, not request):

```python
@router.post("/", response_model=ProjectRead)
def create_project(
    payload: ProjectCreate,  # owner_id REMOVED from schema (see §5.1)
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a project owned by current user."""
    project = Project(
        **payload.model_dump(),
        owner_id=current_user.id,  # server-assigned
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project
```

#### Pattern: Project read/update/delete must use guard

**BEFORE** (vulnerable):

```python
@router.get("/{project_id}", response_model=ProjectRead)
def read_project(
    project_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise HTTPException(404)
    # ⚠ No owner check
    return project


@router.patch("/{project_id}", response_model=ProjectRead)
def update_project(
    project_id: UUID,
    payload: ProjectUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise HTTPException(404)
    # ⚠ Any user can update any project
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(project, key, value)
    db.commit()
    return project


@router.delete("/{project_id}", status_code=204)
def delete_project(
    project_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise HTTPException(404)
    # ⚠ Any user can delete any project
    db.delete(project)
    db.commit()
```

**AFTER** (guarded with appropriate policy):

```python
from app.security import require_project_access, AccessPolicy


@router.get("/{project_id}", response_model=ProjectRead)
def read_project(
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
):
    """Read project. Returns 404 if user lacks access."""
    return project


@router.patch("/{project_id}", response_model=ProjectRead)
def update_project(
    payload: ProjectUpdate,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: Session = Depends(get_db),
):
    """Update project. Returns 403 if user lacks write access."""
    for key, value in payload.model_dump(exclude_unset=True).items():
        if key == "owner_id":
            continue  # never allow client to change owner via PATCH
        setattr(project, key, value)
    db.commit()
    db.refresh(project)
    return project


@router.delete("/{project_id}", status_code=204)
def delete_project(
    project: Project = Depends(require_project_access(AccessPolicy.OWNER_ONLY)),
    db: Session = Depends(get_db),
):
    """Delete project. Only project owner (or admin) can delete."""
    db.delete(project)
    db.commit()
```

### 4.2 `src/backend/app/api/brief.py`

**BEFORE** (line ~337):

```python
@router.post("/{project_id}/brief", response_model=BriefResponse)
async def submit_brief(
    project_id: UUID,
    payload: BriefSubmit,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise HTTPException(404, "Project not found")
    # ⚠ No owner check — User A can submit brief into User B's project

    mapping_run = brief_service.process_message(...)
    return mapping_run
```

**AFTER**:

```python
from app.security import require_project_access, AccessPolicy


@router.post("/{project_id}/brief", response_model=BriefResponse)
async def submit_brief(
    payload: BriefSubmit,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Submit a brief turn. Requires WRITE access to project."""
    mapping_run = brief_service.process_message(
        db=db,
        project=project,
        user=current_user,
        message=payload.message,
        # ...
    )
    return mapping_run
```

### 4.3 `src/backend/app/api/canvas.py`

**BEFORE** (loose project check, no run_id join):

```python
@router.get("/projects/{project_id}/canvas", response_model=CanvasDTO)
def get_canvas_data(
    project_id: UUID,
    run_id: UUID | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise HTTPException(404)
    # ⚠ No owner check

    if run_id:
        run = db.query(DesignRun).filter(DesignRun.id == run_id).first()
        # ⚠ run may belong to a DIFFERENT project
        if run is None:
            raise HTTPException(404)

    floors = db.query(Floor).filter(Floor.project_id == project_id).all()
    if not floors:
        raise HTTPException(404, "No floor data")  # ⚠ Wave 2 will change this
    return build_canvas_dto(floors, run)
```

**AFTER**:

```python
from app.security import require_project_access, AccessPolicy


@router.get("/projects/{project_id}/canvas", response_model=CanvasDTO)
def get_canvas_data(
    run_id: UUID | None = None,
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    db: Session = Depends(get_db),
):
    """Get Canvas data for a project, optionally scoped to a specific run."""
    run = None
    if run_id is not None:
        # Verify run belongs to THIS project
        run = (
            db.query(DesignRun)
            .filter(
                DesignRun.id == run_id,
                DesignRun.project_id == project.id,  # ← critical join
            )
            .first()
        )
        if run is None:
            # 404 — do not reveal whether run exists in another project
            raise HTTPException(404, "Design run not found")

    floors = db.query(Floor).filter(Floor.project_id == project.id).all()
    # NOTE: Wave 2 will change "no floors" behavior to return guided state
    if not floors:
        raise HTTPException(404, "No floor data")
    return build_canvas_dto(floors, run)
```

### 4.4 `src/backend/app/api/design_runs.py`

**BEFORE**:

```python
@router.get("/projects/{project_id}/design-runs", response_model=list[DesignRunRead])
def list_runs(project_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return db.query(DesignRun).filter(DesignRun.project_id == project_id).all()
    # ⚠ No project owner check

@router.post("/projects/{project_id}/design-runs", response_model=DesignRunRead)
def create_run(project_id: UUID, payload: DesignRunCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise HTTPException(404)
    # ⚠ No owner check
    run = DesignRun(project_id=project_id, **payload.model_dump())
    db.add(run)
    db.commit()
    return run

@router.get("/design-runs/{run_id}", response_model=DesignRunRead)
def read_run(run_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    run = db.query(DesignRun).filter(DesignRun.id == run_id).first()
    if run is None:
        raise HTTPException(404)
    # ⚠ No project join — User A can read User B's run by guessing run_id
    return run
```

**AFTER**:

```python
from app.security import require_project_access, require_design_run_access, AccessPolicy


@router.get("/projects/{project_id}/design-runs", response_model=list[DesignRunRead])
def list_runs(
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    db: Session = Depends(get_db),
):
    return db.query(DesignRun).filter(DesignRun.project_id == project.id).all()


@router.post("/projects/{project_id}/design-runs", response_model=DesignRunRead)
def create_run(
    payload: DesignRunCreate,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: Session = Depends(get_db),
):
    run = DesignRun(project_id=project.id, **payload.model_dump())
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


@router.get("/design-runs/{run_id}", response_model=DesignRunRead)
def read_run(
    run: DesignRun = Depends(require_design_run_access(AccessPolicy.READ)),
):
    """Read design run by id. Verifies user has access to parent project."""
    return run
```

### 4.5 `src/backend/app/api/exports.py`

**BEFORE** (line ~233):

```python
@router.get("/design-runs/{run_id}/exports", response_model=list[ExportRead])
def list_exports(run_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return db.query(Export).filter(Export.design_run_id == run_id).all()
    # ⚠ No project join

@router.post("/design-runs/{run_id}/exports", response_model=ExportRead)
def generate_export(run_id: UUID, payload: ExportGenerate, ...):
    run = db.query(DesignRun).filter(DesignRun.id == run_id).first()
    if run is None:
        raise HTTPException(404)
    # ⚠ No owner check
    # ⚠ Generates work that costs compute, for another user's data
    ...

@router.get("/exports/{export_id}/download")
def download_export(export_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    export = db.query(Export).filter(Export.id == export_id).first()
    if export is None:
        raise HTTPException(404)
    # ⚠ No project join — anyone who knows the UUID downloads
    return FileResponse(export.path, filename=export.filename)
```

**AFTER**:

```python
from app.security import require_design_run_access, require_export_access, AccessPolicy


@router.get("/design-runs/{run_id}/exports", response_model=list[ExportRead])
def list_exports(
    run: DesignRun = Depends(require_design_run_access(AccessPolicy.READ)),
    db: Session = Depends(get_db),
):
    return db.query(Export).filter(Export.design_run_id == run.id).all()


@router.post("/design-runs/{run_id}/exports", response_model=ExportRead)
def generate_export(
    payload: ExportGenerate,
    run: DesignRun = Depends(require_design_run_access(AccessPolicy.WRITE)),
    db: Session = Depends(get_db),
):
    """Generate an export. Requires WRITE access to the run's project."""
    # generation logic here
    ...


@router.get("/exports/{export_id}/download")
def download_export(
    export: Export = Depends(require_export_access(AccessPolicy.READ)),
):
    """Download an export. Verifies user has access via run → project."""
    return FileResponse(export.path, filename=export.filename)
```

### 4.6 `src/backend/app/services/package_bundles.py`

**BEFORE** (`_get_project_or_error` only checks existence):

```python
def _get_project_or_error(db: Session, project_id: UUID) -> Project:
    """Load project or raise 404."""
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise HTTPException(404, "Project not found")
    return project
    # ⚠ No ownership check
```

**AFTER** (caller must pass authenticated user; service verifies):

```python
def _get_project_or_error(
    db: Session,
    project_id: UUID,
    current_user: User,
    policy: AccessPolicy = AccessPolicy.READ,
) -> Project:
    """Load project and verify access. Raises 404 if not found or not accessible."""
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise HTTPException(404, "Project not found")

    if not _check_project_role(project, current_user, policy):
        if policy == AccessPolicy.READ:
            raise HTTPException(404, "Project not found")
        raise HTTPException(403, "Insufficient permissions")
    return project
```

And the routes that call `_get_project_or_error`:

**BEFORE**:
```python
@router.get("/projects/{project_id}/packages/{audience}")
def get_package(
    project_id: UUID,
    audience: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = _get_project_or_error(db, project_id)  # ⚠ no user check
    ...
```

**AFTER**:
```python
@router.get("/projects/{project_id}/packages/{audience}")
def get_package(
    audience: str,
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    # project is already validated; no need for _get_project_or_error
    db: Session = Depends(get_db),
):
    # Audience-specific check (engineer-only docs, etc.) happens here separately
    ...
```

### 4.7 `src/backend/app/api/schedule.py`

(Verify exact path with `find src/backend -name schedule.py`.)

Same pattern:

**BEFORE**:
```python
@router.get("/projects/{project_id}/schedule")
def get_schedule(project_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    schedule = build_schedule(db, project_id)
    return schedule
    # ⚠ No owner check
```

**AFTER**:
```python
@router.get("/projects/{project_id}/schedule")
def get_schedule(
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    db: Session = Depends(get_db),
):
    return build_schedule(db, project.id)
```

---

## 5. Schema Changes

### 5.1 `src/backend/app/schemas/project.py`

Remove `owner_id` from request schema. Server assigns it.

**BEFORE**:

```python
class ProjectCreate(BaseModel):
    name: str
    description: str | None = None
    owner_id: UUID  # ⚠ accepted from client — they can set anyone
    lot_size_wa: float | None = None
    # ...


class ProjectUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    owner_id: UUID | None = None  # ⚠ client can change owner
    # ...


class ProjectRead(BaseModel):
    id: UUID
    name: str
    description: str | None
    owner_id: UUID  # OK in read response
    created_at: datetime
    # ...
```

**AFTER**:

```python
class ProjectCreate(BaseModel):
    """Project creation payload. Owner is taken from session, NOT from body."""
    name: str
    description: str | None = None
    # owner_id REMOVED — server assigns from current_user
    lot_size_wa: float | None = None
    # ...


class ProjectUpdate(BaseModel):
    """Project update payload. Owner cannot be changed via this endpoint."""
    name: str | None = None
    description: str | None = None
    # owner_id REMOVED — transfer-of-ownership goes through separate endpoint
    # ...


class ProjectRead(BaseModel):
    """Project response. Includes owner_id for client display."""
    id: UUID
    name: str
    description: str | None
    owner_id: UUID  # OK in response
    created_at: datetime
    # ...
```

If "transfer ownership" is a real feature, expose it as:

```python
@router.post("/{project_id}/transfer-ownership")
def transfer_ownership(
    payload: TransferOwnership,  # contains new_owner_id
    project: Project = Depends(require_project_access(AccessPolicy.OWNER_ONLY)),
    db: Session = Depends(get_db),
):
    # Verify new owner exists, send notification, etc.
    project.owner_id = payload.new_owner_id
    db.commit()
    return project
```

---

## 6. Response Policy (403 vs 404)

### 6.1 The Trade-Off

```
Always 403 (Forbidden):
  Pro: tells caller exactly what's wrong
  Con: leaks resource existence (caller learns "this UUID is real")

Always 404 (Not Found):
  Pro: hides existence (caller can't enumerate UUIDs)
  Con: confuses legitimate users who can't tell auth from real 404

Hybrid (recommended):
  Read: 404 always (don't leak existence to readers)
  Write/Delete: 403 if exists but no permission, 404 if doesn't exist
  Rationale: write paths are higher trust; user already knows it exists
```

### 6.2 Policy in the Dependency

Implemented in `_dep` of each `require_*_access` factory:

```python
if not _check_project_role(project, current_user, policy):
    if policy == AccessPolicy.READ:
        raise ProjectAccessError()       # 404
    raise ProjectForbiddenError()        # 403
```

### 6.3 Frontend Implication

Update `scaffoldApi.ts` to handle both:

```typescript
async function fetchWithAuth<T>(url: string): Promise<T> {
  const res = await fetch(url, { headers: authHeaders() });
  if (res.status === 404) {
    // Could be: doesn't exist, OR user has no access — treat the same
    throw new NotFoundError(`Resource not found: ${url}`);
  }
  if (res.status === 403) {
    // User has access to the project but not this specific action
    throw new ForbiddenError(`You don't have permission for this action`);
  }
  return res.json();
}
```

---

## 7. Tests

### 7.1 New File: `src/backend/tests/security/test_project_access.py`

Test matrix — every route × (own / other-user / admin / anonymous):

```python
"""Integration tests for project access dependency."""

import pytest
from uuid import uuid4

from fastapi.testclient import TestClient
from app.main import app
from app.models.project import Project
from app.models.user import User


# Fixtures
@pytest.fixture
def user_a(db_session):
    u = User(email="a@test", role="owner")
    db_session.add(u)
    db_session.commit()
    return u


@pytest.fixture
def user_b(db_session):
    u = User(email="b@test", role="owner")
    db_session.add(u)
    db_session.commit()
    return u


@pytest.fixture
def admin_user(db_session):
    u = User(email="admin@test", role="admin")
    db_session.add(u)
    db_session.commit()
    return u


@pytest.fixture
def project_of_a(db_session, user_a):
    p = Project(name="A's project", owner_id=user_a.id)
    db_session.add(p)
    db_session.commit()
    return p


def auth_header(user):
    """Generate JWT for user (use your real auth pattern)."""
    token = create_test_token(user.id)
    return {"Authorization": f"Bearer {token}"}


# ---------- Project routes ----------


class TestProjectAccess:
    def test_user_b_cannot_read_user_a_project(self, client, user_b, project_of_a):
        res = client.get(f"/api/v1/projects/{project_of_a.id}", headers=auth_header(user_b))
        assert res.status_code == 404, "Should hide existence with 404"

    def test_user_a_can_read_own_project(self, client, user_a, project_of_a):
        res = client.get(f"/api/v1/projects/{project_of_a.id}", headers=auth_header(user_a))
        assert res.status_code == 200

    def test_admin_can_read_any_project(self, client, admin_user, project_of_a):
        res = client.get(f"/api/v1/projects/{project_of_a.id}", headers=auth_header(admin_user))
        assert res.status_code == 200

    def test_anonymous_cannot_read(self, client, project_of_a):
        res = client.get(f"/api/v1/projects/{project_of_a.id}")
        assert res.status_code == 401

    def test_user_b_cannot_update_user_a_project(self, client, user_b, project_of_a):
        res = client.patch(
            f"/api/v1/projects/{project_of_a.id}",
            json={"name": "hijacked"},
            headers=auth_header(user_b),
        )
        # 404 OR 403 per policy — for PATCH (WRITE policy), 403 acceptable
        assert res.status_code in (403, 404)

    def test_user_b_cannot_delete_user_a_project(self, client, user_b, project_of_a):
        res = client.delete(f"/api/v1/projects/{project_of_a.id}", headers=auth_header(user_b))
        assert res.status_code in (403, 404)

    def test_list_projects_scopes_to_owner(self, client, user_a, user_b, project_of_a):
        # User B should NOT see user A's project in their list
        res = client.get("/api/v1/projects", headers=auth_header(user_b))
        assert res.status_code == 200
        project_ids = [p["id"] for p in res.json()]
        assert str(project_of_a.id) not in project_ids

    def test_create_ignores_client_owner_id(self, client, user_a, user_b):
        # User B creates a project but tries to set owner_id = user_a
        res = client.post(
            "/api/v1/projects",
            json={"name": "test", "owner_id": str(user_a.id)},
            headers=auth_header(user_b),
        )
        # Either schema rejects (422) or server overrides (200 with B as owner)
        if res.status_code == 200:
            assert res.json()["owner_id"] == str(user_b.id), "owner_id from client must be ignored"
        else:
            assert res.status_code == 422


# ---------- Brief route ----------


class TestBriefAccess:
    def test_user_b_cannot_submit_brief_to_user_a_project(self, client, user_b, project_of_a):
        res = client.post(
            f"/api/v1/projects/{project_of_a.id}/brief",
            json={"message": "hello"},
            headers=auth_header(user_b),
        )
        assert res.status_code in (403, 404)


# ---------- Canvas route ----------


class TestCanvasAccess:
    def test_user_b_cannot_read_user_a_canvas(self, client, user_b, project_of_a):
        res = client.get(
            f"/api/v1/projects/{project_of_a.id}/canvas",
            headers=auth_header(user_b),
        )
        assert res.status_code == 404

    def test_run_id_from_different_project_returns_404(
        self, client, user_a, project_of_a, db_session,
    ):
        # Create a run that belongs to a DIFFERENT project
        other_project = Project(name="other", owner_id=user_a.id)
        db_session.add(other_project)
        db_session.commit()
        from app.models.design_run import DesignRun
        run = DesignRun(project_id=other_project.id)
        db_session.add(run)
        db_session.commit()

        # Try to access via project_of_a + run_id of other project
        res = client.get(
            f"/api/v1/projects/{project_of_a.id}/canvas?run_id={run.id}",
            headers=auth_header(user_a),
        )
        assert res.status_code == 404, "Run must belong to the project in the URL"


# ---------- Design run routes ----------


class TestDesignRunAccess:
    def test_user_b_cannot_list_user_a_runs(self, client, user_b, project_of_a):
        res = client.get(
            f"/api/v1/projects/{project_of_a.id}/design-runs",
            headers=auth_header(user_b),
        )
        assert res.status_code == 404

    def test_user_b_cannot_read_user_a_run_by_id(
        self, client, user_a, user_b, project_of_a, db_session,
    ):
        from app.models.design_run import DesignRun
        run = DesignRun(project_id=project_of_a.id)
        db_session.add(run)
        db_session.commit()

        res = client.get(f"/api/v1/design-runs/{run.id}", headers=auth_header(user_b))
        assert res.status_code == 404


# ---------- Export routes ----------


class TestExportAccess:
    def test_user_b_cannot_download_user_a_export(
        self, client, user_a, user_b, project_of_a, db_session,
    ):
        from app.models.design_run import DesignRun
        from app.models.export import Export
        run = DesignRun(project_id=project_of_a.id)
        db_session.add(run)
        db_session.commit()
        export = Export(design_run_id=run.id, path="/tmp/test.pdf")
        db_session.add(export)
        db_session.commit()

        res = client.get(
            f"/api/v1/exports/{export.id}/download",
            headers=auth_header(user_b),
        )
        assert res.status_code == 404

    def test_user_b_cannot_list_user_a_exports(
        self, client, user_a, user_b, project_of_a, db_session,
    ):
        from app.models.design_run import DesignRun
        run = DesignRun(project_id=project_of_a.id)
        db_session.add(run)
        db_session.commit()

        res = client.get(
            f"/api/v1/design-runs/{run.id}/exports",
            headers=auth_header(user_b),
        )
        assert res.status_code == 404


# ---------- Package routes ----------


class TestPackageAccess:
    @pytest.mark.parametrize("audience", ["owner", "engineer", "contractor"])
    def test_user_b_cannot_download_user_a_package(
        self, client, user_b, project_of_a, audience,
    ):
        res = client.get(
            f"/api/v1/projects/{project_of_a.id}/packages/{audience}",
            headers=auth_header(user_b),
        )
        assert res.status_code == 404


# ---------- Existence non-leak ----------


class TestExistenceNonLeak:
    def test_nonexistent_and_unauthorized_return_same(self, client, user_b, project_of_a):
        """Both must return 404 with same body so caller can't distinguish."""
        random_uuid = uuid4()
        res_nonexistent = client.get(f"/api/v1/projects/{random_uuid}", headers=auth_header(user_b))
        res_unauthorized = client.get(f"/api/v1/projects/{project_of_a.id}", headers=auth_header(user_b))
        assert res_nonexistent.status_code == res_unauthorized.status_code == 404
```

### 7.2 Test Infrastructure Notes

```
1. Use a real DB connection (test transaction, rollback after)
2. Use real JWT tokens via test helper (not mocks)
3. Run via: pytest src/backend/tests/security/ -v
4. CI must include this test path in default run
```

---

## 8. Acceptance Criteria

When ALL of these are true, Wave 1 is complete:

### 8.1 Security Tests Green

- [ ] `pytest src/backend/tests/security/` — all tests pass
- [ ] User A cannot read User B's project (404)
- [ ] User A cannot update User B's project (403 or 404)
- [ ] User A cannot delete User B's project (403 or 404)
- [ ] User A cannot submit brief to User B's project (403 or 404)
- [ ] User A cannot fetch canvas for User B's project (404)
- [ ] User A cannot use User B's run_id even from a User A project URL (404)
- [ ] User A cannot list User B's design runs (404)
- [ ] User A cannot read User B's design run by run_id (404)
- [ ] User A cannot list User B's exports (404)
- [ ] User A cannot generate exports for User B's run (403 or 404)
- [ ] User A cannot download User B's exports by export_id (404)
- [ ] User A cannot download User B's packages (404)
- [ ] User A cannot fetch User B's schedule (404)
- [ ] User A cannot create a project with owner_id = User B (rejected or overridden)
- [ ] Project list returns only projects current_user can access
- [ ] Admin can access any project

### 8.2 Existing Tests Still Pass

- [ ] All Phase 11B tests pass without modification
- [ ] `pytest src/backend/` — full suite green
- [ ] `npm test` in frontend — full suite green

### 8.3 Code Quality

- [ ] `require_project_access` in `src/backend/app/security/project_access.py`
- [ ] `require_design_run_access` in same module
- [ ] `require_export_access` in same module
- [ ] All routes from §4 use the appropriate dependency
- [ ] No route uses raw `db.query(Project).filter(...)` for authorization — all use dependency
- [ ] `ProjectCreate` schema does NOT have `owner_id`
- [ ] `ProjectUpdate` schema does NOT have `owner_id`

### 8.4 Documentation

- [ ] `src/backend/app/security/project_access.py` has module docstring
- [ ] Every public function has type hints + docstring
- [ ] PR description links to this wave doc
- [ ] PR description has security review checklist

---

## 9. Rollback Plan

If Wave 1 is merged and a critical issue surfaces:

```
1. Revert PR (single revert commit)
2. The dependency module is additive; reverting removes all guards
3. No DB migration in Wave 1 — clean revert
4. Re-deploy
5. Triage the issue, fix in a follow-up PR
6. Re-merge with fix

Recovery time objective: < 30 minutes from incident to revert.
```

---

## 10. Common Pitfalls

### 10.1 Forgetting to Use Path() in the Dependency

```python
# WRONG — project_id won't be parsed from URL
def _dep(
    project_id: UUID,  # ⚠ FastAPI doesn't know to take this from path
    ...
):

# RIGHT
def _dep(
    project_id: UUID = Path(..., description="..."),
    ...
):
```

### 10.2 Forgetting to Order Parameters Correctly

FastAPI requires parameters without defaults to come before parameters with defaults:

```python
# WRONG — payload (no default) AFTER project (has default via Depends)
def update_project(
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    payload: ProjectUpdate,  # ⚠ SyntaxError
    db: Session = Depends(get_db),
):

# RIGHT
def update_project(
    payload: ProjectUpdate,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: Session = Depends(get_db),
):
```

### 10.3 Forgetting Backend Returns Loaded Project

The dependency returns the loaded Project. Don't re-query inside the endpoint:

```python
# WRONG — re-querying defeats the optimization
def read_project(
    project_id: UUID,
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    db: Session = Depends(get_db),
):
    # This re-query is wasteful AND inconsistent if project was modified
    p = db.query(Project).filter(Project.id == project_id).first()
    return p

# RIGHT
def read_project(
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
):
    return project
```

### 10.4 Allowing owner_id in Update Payload

Even if your schema has `owner_id` for response, the update endpoint must not assign it from request:

```python
# WRONG
def update_project(payload, project, db):
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(project, key, value)  # ⚠ may overwrite owner_id

# RIGHT (defense in depth)
def update_project(payload, project, db):
    for key, value in payload.model_dump(exclude_unset=True).items():
        if key in ("owner_id", "id"):
            continue  # never accept from client
        setattr(project, key, value)
```

### 10.5 Tests That Mock the Dependency

```python
# WRONG — bypasses the very thing under test
def test_endpoint():
    app.dependency_overrides[require_project_access] = lambda: fake_project
    # ⚠ now no isolation test runs

# RIGHT — use real DB + real users
def test_endpoint(client, user_b, project_of_a):
    res = client.get(..., headers=auth_header(user_b))
    assert res.status_code == 404
```

It's OK to override `get_current_user` (to inject a test user) but NEVER override the project access dependencies.

### 10.6 Caching at Wrong Layer

Don't add caching to `require_project_access`. The check is per-request and cheap:

```python
# WRONG
@lru_cache  # ⚠ caches across users; auth leak
def _dep(...):
    ...
```

If the DB query becomes a perf issue, optimize the DB query (index on `Project.owner_id`), not the dependency.

---

## End of Wave 1

When Wave 1 PR merges:

```
1. Update Master Plan §9 — check off all Wave 1 items
2. Update this doc header: "Status: COMPLETE"
3. Notify นายท่าน
4. Hand off to next agent for Wave 2 OR Wave 3 (they can run in parallel)
5. Next agent reads: 00_REFACTOR_MASTER_PLAN.md + their wave doc
```

Good luck. Security work is unglamorous but essential.
