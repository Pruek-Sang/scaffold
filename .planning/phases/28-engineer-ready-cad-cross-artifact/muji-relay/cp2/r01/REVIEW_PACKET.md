# CP2/r01 Review Packet — Bounded Auto Room Re-Layout, Sales RBAC & `HouseModelProposal` (#139)

- **Checkpoint:** `CP2/r01`
- **Ticket:** `#139`
- **Status:** **`SUBMITTED · READY FOR REVIEW`** *(Not self-approved; awaits Lead Reviewer sign-off)*
- **Branch / Commits:** `main` — `9506c0f5` (feat) + `bf64fb38` (MyPy fix), verified 6/6 GREEN on HEAD `b664f3b107e28b6b381edd1e037277e90c11e954`
- **CircleCI Workflow (6/6 GREEN, 6m34s):** [db3b5b94-69dd-4669-81d7-36cde8f86dba](https://app.circleci.com/workflow/db3b5b94-69dd-4669-81d7-36cde8f86dba)

---

## 1. CircleCI Verification (`b664f3b1`)

| Job | Status | Duration | Job ID |
|---|---|---|---|
| `verify-source` | `succeeded` | 14s | `e75dd39d-72a1-41d4-a8a5-846892768862` |
| `backend-lint-and-fast-tests` (Ruff + MyPy 389 files + XFail 0/40 + ticket_gate) | `succeeded` | 4m28s | `85c90b96-6560-4a36-80b4-434c25d9a669` |
| `fast-regression` (4 groups, 340/340 incl. 5 unit + 1 Postgres HTTP RBAC integration test) | `succeeded` | 1m41s | `b911a7dd-8de2-4e3c-af74-7bb869488a73` |
| `frontend-verify-and-build` | `succeeded` | 3m8s | `59117129-7dc6-41dc-9a12-c279f6a6974e` |
| `gateway-docker-and-ephemeral-audit` | `succeeded` | 5m59s | `73239e18-6555-4c28-9b25-180803c4727d` |
| `master-red-ledger` | `succeeded` | 12s | `aa8e9b68-4b0f-47f0-ba92-dd2485527f5c` |

---

## 2. Implemented Scope (Architecture Discipline & Access Security)

1. **Bounded Room Re-Layout Engine (`src/backend/app/services/bounded_relayout.py`):**
   - Versioned `LayoutPolicy` (`scaffold.layout_policy/1`), `EditableZone`, `LayoutChangeRequest`, and `default_company_layout_policy` for `SC-1F-MUJI` (`10.50×10.50`) and `SC-2F-HIP` (`10.50×11.00`).
   - Solves placement in left-hand canonical coordinates via existing OR-Tools CP-SAT `place_fixed_rooms` + `ProtectedLayoutConstraints`, reflecting once via `reflect_span` when `mirror_x=True` (mirror-twice roundtrip verified identical!).
   - Enforces Thai Ministerial Regulation No. 55 bedroom minimums on new/modified bedrooms (`>= 2.50 m` clear width, `>= 8.0 m²` net area) and independent corridor access (`>= 0.90 m` clear width).
   - Never reuses old prices: every draft carries `pricing_status = "DRAFT_UNPRICED_REQUIRES_DESIGN_RUN"`, deterministic `draft_id`, and `source_fingerprint`.
2. **Feasible & Honestly Infeasible Test Matrix (Verified on OR-Tools CP-SAT & Visual Cutaway):**
   - `SC-1F-MUJI` **1 BR draft:** `FEASIBLE` (`63.7125 m²` net; `PARK-01`, `BED-01` circular window, `LIV-01` front wall, `HALL-01`, wet core 100% locked).
   - `SC-1F-MUJI` **2 BR baseline:** `FEASIBLE` (`63.21 m²` exact `fixed-frame-1217-v1`, 0 rooms changed).
   - `SC-1F-MUJI` **3 BR inside locked `10.50×10.50`:** `FEASIBLE` (`62.7075 m²` net; adds `BED-03 = 2.65×3.50` axis → `2.50×3.35 = 8.375 m²` net & `LINK-01 = 1.10×3.50` axis → `0.95 m` clear corridor; column axis `X=7.05`, `BED-01`, `BED-02`, `PARK-01`, front recessed wall & wet core 100% unchanged!).
   - `SC-1F-MUJI` **4 BR:** `INFEASIBLE` (preserves 2 BR baseline, proposes `rear_bay_extension` / `side_wing_extension` requiring designer approval).
   - `SC-2F-HIP` **4 BR baseline:** `FEASIBLE` with honest warning flagging pre-existing tight `BED-02` (`2.45 m` clear, `6.98 m²`).
   - `SC-2F-HIP` **5 BR inside locked `10.50×11.00`:** **`INFEASIBLE`** formally proven by CP-SAT (`TERR-02` & wet core locked), preserves 4 BR baseline, proposes `hip_enclose_terrace_partial` / `rear_bay_extension` / `side_wing_extension`.
3. **Server-Side Sales RBAC (`src/backend/app/security/project_access.py`, `src/backend/app/services/spec_service.py`):**
   - Added `SALES_PROPOSAL_ONLY_ROLES = {"sales", "sales_advisor"}` and `is_sales_member`.
   - `_check_project_access` grants `sales` members `AccessPolicy.READ` (including read-only `layout-preview`) while denying `AccessPolicy.WRITE` with **403**; preserves 100% backward compatibility for owners and all existing non-sales member roles (`viewer`/`editor`), and preserves **404** for non-members (no existence leak).
   - Defense-in-depth `_check_not_sales_member` enforced in `SpecService` (`update_spec`, `revise_spec`, `finalize_spec`).
4. **Read-Only Preview API (`POST /api/v1/projects/{project_id}/specs/{spec_id}/layout-preview` in `specs.py`):**
   - Derives `LayoutPolicy` strictly from persisted spec on server (never trusts client roles or policy mutations), zero DB writes, zero `DesignRun` creation, `Cache-Control: private, no-store`.
   - Verified in real Postgres HTTP test (`test_rbac.py`): `sales` → **200** preview / **403** revise / **403** patch; outsider → **404**; owner on stale `spec v1` → **409** (`E409002`).
5. **External AI Intake Contract (`HouseModelProposal` / `validate_house_model_proposal`):**
   - Provider-agnostic schema (`scaffold.house_model_proposal/1`, units=`"m"`, `WCS_Z_UP`, zero external AI calls), tested for valid draft, incomplete draft, wrong unit (`"mm"` rejected), and conflicting envelope/orphan opening (`CONFLICT_RETAIN_CONFIRMED`, `overwrites_confirmed=False`, `engineering_approved=False`).

---

## 3. Visual Before/After Evidence (Same Camera Cutaway)

Inspected via `read_file` from identical camera (`az=-90°, el=76°, cut_z=1.8m`, `fit_bounds_m=((-0.5,-0.5,0),(11,11,2))`):
- `muji_1br_cutaway.png` — expanded rear lounge, locked front `LIV-01`/`BED-01`/carport/wet core.
- `muji_2br_cutaway.png` — exact baseline `fixed-frame-1217-v1`.
- `muji_3br_cutaway.png` — `BED-03` (double bed + nightstands) + independent corridor `LINK-01` cleanly fitted inside locked `10.50×10.50` frame with zero movement of exterior walls, carport, circular window, entry alcove, or wet core.

## 4. Files Changed

- `src/backend/app/services/bounded_relayout.py` (new)
- `src/backend/app/security/project_access.py`
- `src/backend/app/services/spec_service.py`
- `src/backend/app/schemas/spec.py`
- `src/backend/app/api/specs.py`
- `src/backend/tests/unit/test_bounded_relayout.py` (new, registered in `regression_suites.json` & `regression_timings.json`)
- `src/backend/tests/api/test_rbac.py` (+1 Postgres HTTP RBAC + preview + 403/404/409 test)
