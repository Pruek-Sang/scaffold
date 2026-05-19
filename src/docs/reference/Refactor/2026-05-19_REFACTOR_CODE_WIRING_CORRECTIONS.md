# Refactor Code Wiring Corrections

**Document:** `2026-05-19_REFACTOR_CODE_WIRING_CORRECTIONS.md`
**Created:** 2026-05-19
**Purpose:** Current-code correction overlay for the Phase 11B Refactor docs.
**Status:** Mandatory read before implementing any Refactor wave.

This file exists because several snippets in the Refactor wave docs were written
as implementation sketches. They describe the correct architecture, but some
snippets do not match the current repo wiring exactly.

Use this document as the canonical correction layer. If a wave doc snippet
conflicts with this file, this file wins until the wave doc is updated inline.

---

## 1. Current Repo Wiring Summary

Verified against the current local repo on `main` at the time this document was
created.

### Backend model locations

Use these imports. Do not invent split model files such as
`app.models.project`, `app.models.project_spec`, or `app.models.room`.

```python
from app.models.bim_core import (
    BriefMappingRun,
    Conversation,
    DefaultValue,
    Floor,
    Message,
    Project,
    ProjectMember,
    ProjectSpec,
    Room,
)
from app.models.drawing_export import Export
from app.models.run_results import (
    BOQItem,
    CalcResult,
    DesignRun,
    QuantityTrace,
    ValidationResult,
)
```

### Backend DB/session style

Current backend route/service code uses `AsyncSession` and SQLAlchemy 2 style
queries. New refactor code must use the same style.

```python
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


async def load_project(db: AsyncSession, project_id: uuid.UUID) -> Project | None:
    result = await db.execute(select(Project).where(Project.id == project_id))
    return result.scalars().first()
```

Do not use this older sync style in new code:

```python
# WRONG for this repo's current FastAPI backend
project = db.query(Project).filter(Project.id == project_id).first()
```

### Frontend API client prefix

`src/frontend/src/services/scaffoldApi.ts` appends `/api/v1` internally.
Frontend callers must pass paths without `/api/v1`.

```ts
return apiRequest<CanvasDataDTO>(
  `/projects/${projectId}/canvas-data${query}`,
  { signal },
);
```

Do not do this:

```ts
// WRONG: creates /api/v1/api/v1/...
return apiRequest<CanvasDataDTO>(`/api/v1/projects/${projectId}/canvas-data`);
```

---

## 2. Wave 1 Auth Guard Corrections

Wave 1 is partially implemented. Do not recreate it from scratch.

Current shared dependency:

```python
from app.security.project_access import AccessPolicy, require_project_access
```

Current route pattern:

```python
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Project
from app.security.project_access import AccessPolicy, require_project_access


async def route_handler(
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project_id = project.id
```

If the route is project-scoped, prefer the dependency returning `Project`.
Do not separately accept `project_id` and then call a local `_verify_project`
unless there is a strong reason.

### Known remaining Wave 1 gap

Routes with `design_run_id`, `export_id`, `spec_id`, or other child IDs must not
only authenticate the user. They must prove the child resource belongs to a
project the current user can access.

Pattern for child resource checks:

```python
async def load_design_run_for_current_user(
    db: AsyncSession,
    design_run_id: uuid.UUID,
    current_user: User,
) -> DesignRun:
    stmt = (
        select(DesignRun)
        .join(Project, Project.id == DesignRun.project_id)
        .where(DesignRun.id == design_run_id)
        .where(
            (Project.owner_id == current_user.id)
            | Project.id.in_(
                select(ProjectMember.project_id).where(
                    ProjectMember.user_id == current_user.id
                )
            )
        )
    )
    result = await db.execute(stmt)
    run = result.scalars().first()
    if run is None:
        raise HTTPException(status_code=404, detail="DesignRun not found")
    return run
```

Implement this as a reusable dependency/helper before using it in many routes.

---

## 3. Wave 2 Data Contract Corrections

Wave 2 is not only a refactor. It is the data correctness layer:

```text
BriefTurnResponse.mapping
  -> ProjectSpec.spec_json
  -> Floor/Room materialization
  -> DesignRun.input_snapshot
  -> CalcResult/Export content
  -> Canvas/Documents frontend
```

### Current field names

Use current ORM field names. Do not use sketch-only names.

| Concept | Current field |
|---|---|
| floor level | `Floor.floor_number` |
| floor display name | `Floor.name` |
| room code | `Room.room_code` |
| room type | `Room.room_type` |
| room area | `Room.area_sqm` |
| room width | `Room.width_m` |
| room length | `Room.length_m` |
| spec body | `ProjectSpec.spec_json` |
| latest spec flag | `ProjectSpec.is_latest` |
| brief mapping body | `BriefMappingRun.mapping_json` |

### Required provenance columns

The current `Floor` and `Room` models do not yet have the provenance fields
assumed by the Wave 2 document. Migration 018 or the next correct migration must
add them before code relies on them.

Recommended ORM additions:

```python
# in app.models.bim_core.Floor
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
    index=True,
)
```

Use the same field names on `Room`.

### Brief endpoint insertion point

The current brief endpoint is:

```python
@router.post("/projects/{project_id}/turns", response_model=BriefTurnResponse, status_code=201)
async def create_brief_turn(
    request: Request,
    payload: BriefTurnRequest,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> BriefTurnResponse:
```

The correct materialization insertion point is immediately after the new
`ProjectSpec` has been flushed and `mapping_run.resulting_project_spec_id` has
been set.

Current context to wire against:

```python
spec = ProjectSpec(
    project_id=project_id,
    version=await _get_next_spec_version(project_id, db),
    status="draft",
    lod_level=100,
    spec_json=spec_json,
    source_type="brief_mode",
    source_message_id=user_message.id,
    created_by=current_user.id,
    is_latest=True,
)
db.add(spec)
await db.flush()
spec_id = spec.id
spec_generated = True
mapping_run.resulting_project_spec_id = spec_id
```

After adding `materialize_brief_to_rooms`, wire it like this:

```python
from app.services.brief_materialization import materialize_brief_to_rooms

# after spec_id and mapping_run.resulting_project_spec_id are assigned
materialization = await materialize_brief_to_rooms(
    db=db,
    project=project,
    project_spec=spec,
    source_mapping_run_id=mapping_run.id,
)
```

Do not commit before deciding whether `BriefTurnResponse` needs a new
`materialization` field. If the response schema is changed, update both:

```text
src/backend/app/schemas/brief.py
src/frontend/src/services/scaffoldApi.ts
```

### Materialization service signature

Use an async service and current model field names.

```python
from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.bim_core import Floor, Project, ProjectSpec, Room


async def materialize_brief_to_rooms(
    *,
    db: AsyncSession,
    project: Project,
    project_spec: ProjectSpec,
    source_mapping_run_id: uuid.UUID | None = None,
) -> MaterializationSummary:
    """Create/update preliminary Floor and Room rows from ProjectSpec.spec_json.

    Must be idempotent. Must not overwrite rows where status == "confirmed".
    """
```

Important: existing `Floor` uniqueness is `(project_id, floor_number)`. Use
that for idempotent lookup, not a non-existent `level` field.

```python
floor_result = await db.execute(
    select(Floor).where(
        Floor.project_id == project.id,
        Floor.floor_number == floor_number,
    )
)
floor = floor_result.scalars().first()
```

### Design run runtime adapter

Current `execute_design_run` builds a dict inline:

```python
house_spec = _build_house_spec(spec.spec_json, list(rooms))
run.input_snapshot = house_spec
calc_result: HouseCalculationResult = await calculate_house(house_spec)
```

The refactor must replace this with a single adapter, but `calculate_house`
currently expects a dict-like payload. Therefore the adapter must either return
that payload or expose a conversion method.

Correct current-compatible shape:

```python
from app.services.runtime_spec import compile_runtime_house_spec

runtime_spec = compile_runtime_house_spec(spec, list(rooms))
house_spec = runtime_spec.to_calculator_payload()

run.input_snapshot = runtime_spec.model_dump(mode="json")
await db.commit()

calc_result: HouseCalculationResult = await calculate_house(house_spec)
```

If `RuntimeHouseSpec` is not ready to expose `to_calculator_payload()`, do not
wire it into `execute_design_run` yet. Add the adapter tests first.

### Canvas DTO correction

Current canvas DTO does not include status/provenance yet:

```python
class RoomLayoutDTO(BaseModel):
    room_id: uuid.UUID
    name: str
    x: float
    y: float
    width: float
    length: float
    area_m2: float
    room_type: str
```

If Wave 2 adds provenance, update the schema and frontend type together:

```python
class RoomLayoutDTO(BaseModel):
    room_id: uuid.UUID
    name: str
    x: float
    y: float
    width: float
    length: float
    area_m2: float
    room_type: str
    status: str = "preliminary"
    geometry_source: str = "room_db"
    source_spec_id: uuid.UUID | None = None
```

And update:

```text
src/frontend/src/services/scaffoldApi.ts -> CanvasDataDTO
src/frontend/src/components/Canvas2D/CanvasPage.tsx
src/frontend/src/components/Canvas2D/CanvasPage.test.tsx
```

---

## 4. Wave 3 Frontend Refactor Corrections

### Route and import reality

Current lazy imports:

```ts
const LazyBriefChat = lazy(() => import("./components/BriefMode/BriefChat"));
const LazyDocumentsPage = lazy(() => import("./components/DocumentsPage"));
```

If `DocumentsPage.tsx` is converted into a folder, preserve this import path by
renaming to:

```text
src/frontend/src/components/DocumentsPage/index.tsx
```

The module must export both named and default exports:

```ts
export const DocumentsPage: FC<DocumentsPageProps> = ({ projectId }) => {
  // orchestration shell
};

export default DocumentsPage;
```

Current tests import:

```ts
import { DocumentsPage } from "./DocumentsPage";
```

That import must keep working after the split.

### Flat route fallback must not silently choose first project

Current files still contain first-project fallback logic:

```ts
const activeProjectId = projectId ?? projectsQuery.data?.items?.[0]?.id ?? null;
```

Refactor target:

```text
/projects/:projectId/brief      canonical
/projects/:projectId/canvas     canonical
/projects/:projectId/documents  canonical
/brief, /canvas, /documents      compatibility entry with explicit project picker
```

Do not silently use `items[0]` for a user-visible workspace page. If a flat
route is used, render a project picker and navigate to the scoped route.

### API calls must stay centralized

Current frontend API functions are already centralized in:

```text
src/frontend/src/services/scaffoldApi.ts
```

Do not inline `fetch` in `BriefChat`, `CanvasPage`, or `DocumentsPage`.

Correct calls:

```ts
submitBriefTurn(projectId, payload);
fetchCanvasData(projectId, runId, signal);
fetchProjectSchedule(projectId, signal);
fetchDesignRunExports(designRunId, signal);
downloadExportFile(exportId);
downloadProjectPackage(projectId, audience);
```

### BriefChat split target

Keep `BriefChat.tsx` as the public orchestration shell. Add sibling modules:

```text
src/frontend/src/components/BriefMode/
  BriefChat.tsx
  useBriefConversation.ts
  briefMappingAdapter.ts
  BriefComposer.tsx
  BriefPreviewPanel.tsx
  MiniFloorPlan.tsx
  LiveStatsPanel.tsx
```

`briefMappingAdapter.ts` must be pure TypeScript: no React import, no state, no
network calls.

---

## 5. Wave 4 Semantic Test Corrections

The Wave 4 document currently includes some `pytest.skip(...)` examples for
DXF optionality. That is not acceptable for artifacts marked as required by the
acceptance contract.

Rule:

```text
If an artifact is required by the current package/document contract, a missing
artifact is a test failure, not a skip.
```

Correct pattern:

```python
def _download_required_export(client, token_headers, run_id: str, code: str) -> bytes:
    response = client.get(
        f"/api/v1/design-runs/{run_id}/exports",
        headers=token_headers,
    )
    assert response.status_code == 200
    export = next((row for row in response.json() if row["document_code"] == code), None)
    assert export is not None, f"Required export {code} is missing"

    download = client.get(
        f"/api/v1/exports/{export['id']}/download",
        headers=token_headers,
    )
    assert download.status_code == 200
    assert download.content, f"Required export {code} has empty content"
    return download.content
```

If an artifact is intentionally optional, define that in
`canonical_brief.json` as optional and test it in a separate optional test. Do
not silently skip a required acceptance path.

### Semantic tests must prove content, not only format

Required checks:

```text
PDF  -> valid magic bytes + extractable text + expected brief values
XLSX -> openpyxl can open workbook + rows/columns + expected brief values
DXF  -> ezdxf can parse + required layers/entities/text + expected metadata
ZIP  -> zipfile can open + manifest/entries match package audience
```

`200 OK` and magic bytes are not enough.

---

## 6. Common Mismatch Table

| Old/ref sketch | Current-code-correct replacement |
|---|---|
| `db.query(Model)` | `await db.execute(select(Model)...)` |
| `Session` | `AsyncSession` |
| `app.models.project.Project` | `app.models.bim_core.Project` |
| `app.models.project_spec.ProjectSpec` | `app.models.bim_core.ProjectSpec` |
| `app.models.room.Room` | `app.models.bim_core.Room` |
| `Floor.level` | `Floor.floor_number` |
| `Room.code` | `Room.room_code` |
| `spec.spec` | `ProjectSpec.spec_json` |
| frontend path starts `/api/v1/...` | frontend path starts `/...` because client adds `/api/v1` |
| flat route auto-uses `projects.items[0]` | flat route shows explicit project picker |
| missing required export -> `pytest.skip` | missing required export -> `assert` failure |

---

## 7. Review Gate Instruction

Any reviewer checking Refactor work must verify:

1. New backend code uses `AsyncSession` and SQLAlchemy 2 style.
2. Model imports point to actual current files.
3. Floor/Room fields use current names.
4. Migration adds fields before services rely on them.
5. Frontend API calls never include `/api/v1` in `apiRequest` paths.
6. Flat routes do not silently select the first project.
7. Required artifact tests fail when files are missing or semantically wrong.
8. Existing Phase 11B tests are not weakened to make the refactor pass.
