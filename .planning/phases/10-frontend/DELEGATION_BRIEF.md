# BRIEF A: Phase 10 — Frontend Foundation (Real API Integration)

> **Target:** AI implementer (deepseek-coder or equivalent)
> **Goal:** Turn static mock frontend into real app connected to backend API
> **Stop condition:** All Phase 10 UAT criteria pass, CI green, NO CD deploy

---

## What Exists Today

### Backend API (ALREADY LIVE, do NOT modify)
- **Base URL:** `https://scaffold-gateway-203658178245.asia-southeast1.run.app`
- **Auth:** JWT (RS256), access token 15min, refresh token 7d
- **Endpoints available:**

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/auth/register` | POST | Register new user |
| `/api/v1/auth/login` | POST | Login → access + refresh tokens |
| `/api/v1/auth/refresh` | POST | Refresh access token |
| `/api/v1/auth/logout` | POST | Revoke session |
| `/api/v1/auth/me` | GET | Current user profile |
| `/api/v1/projects` | GET/POST | List/create projects |
| `/api/v1/projects/{id}` | GET/PATCH/DELETE | Project CRUD |
| `/api/v1/projects/{id}/floors` | GET/POST | Floor list/create |
| `/api/v1/projects/{id}/floors/{fid}/rooms` | GET/POST | Room list/create |
| `/api/v1/catalog` | GET | 4,460 catalog entries (supports `?search=`, `?kind=`, `?sort_by=`, `?offset=&limit=`) |
| `/api/v1/projects/{id}/specs` | GET/POST | Spec versions |
| `/api/v1/projects/{id}/specs/{sid}/assumptions` | GET/POST | Assumptions |
| `/api/v1/projects/{id}/validation` | GET | Validation results |

### Frontend (static mock, needs upgrade)
- **Location:** `src/frontend/`
- **Stack:** React 19 + TypeScript + Vite 6 + Vitest 3 + ESLint 9
- **Current state:** Beautiful static mock with 7 pages (Command, Brief, Canvas, Handoff, Validation, Documents, Audit) but **no backend connection**
- **Key files:**
  - `src/frontend/src/App.tsx` (1550 lines, main shell + all page components)
  - `src/frontend/src/services/scaffoldApi.ts` (API client skeleton, already has `fetchCommandSurfaceSnapshot`)
  - `src/frontend/src/components/PropertyField.tsx` (reusable property editor component)
  - `src/frontend/src/pages/BriefModePage.tsx` (Brief Mode static mock)
  - `src/frontend/vite.config.ts` (Vite + Vitest config)
  - `src/frontend/eslint.config.js` (ESLint v9 flat config)
  - `src/frontend/package.json` (dependencies)

### Auth Flow (already implemented in backend)
1. POST `/api/v1/auth/register` → `{email, password, display_name}` → 201 + user
2. POST `/api/v1/auth/login` → `{email, password}` → 200 + `{access_token, refresh_token}`
3. Store access token in memory (NOT localStorage), refresh token in HttpOnly cookie (backend handles this)
4. Attach `Authorization: Bearer {access_token}` to all API calls
5. On 401 → try refresh → if refresh fails → redirect to login

---

## What You Must Build

### 1. Auth Module (`src/frontend/src/auth/`)
- `authStore.ts` — Zustand store for auth state (user, tokens, login/logout actions)
- `LoginForm.tsx` — Email + password form, Thai labels ("อีเมล", "รหัสผ่าน", "เข้าสู่ระบบ")
- `RegisterForm.tsx` — Register form with display_name
- `ProtectedRoute.tsx` — Redirect to login if not authenticated
- `useAuth.ts` — Hook wrapping authStore

### 2. API Client (`src/frontend/src/services/`)
- Extend `scaffoldApi.ts` to support ALL endpoints listed above
- Add React Query hooks:
  - `useProjects()` → GET /projects
  - `useProject(id)` → GET /projects/{id}
  - `useCatalog(search, kind, page)` → GET /catalog with params
  - `useFloors(projectId)` → GET /projects/{id}/floors
  - `useRooms(projectId, floorId)` → GET /projects/{id}/floors/{fid}/rooms
  - `useSpecs(projectId)` → GET /projects/{id}/specs
- Error handling: intercept 401 → refresh token → retry

### 3. Login Page (replace current mock)
- Route: `/login`
- Thai labels: "เข้าสู่ระบบ", "ลงทะเบียน", "อีเมล", "รหัสผ่าน"
- Error messages in Thai: "อีเมลหรือรหัสผ่านไม่ถูกต้อง"
- Redirect to `/` (dashboard) on success

### 4. Dashboard Page (replace Command Center mock)
- Route: `/`
- Fetch real projects from API
- Show project cards with: name, status badge, created date (DD/MM/YYYY)
- "สร้างโครงการใหม่" button → POST /projects
- Click project → navigate to `/projects/{id}`

### 5. Catalog Browser Page
- Route: `/catalog`
- Search input with Thai placeholder: "ค้นหาวัสุดิ... เช่น ปูน"
- Filter by kind (material, electrical, sanitary, etc.)
- Paginated results (20 per page)
- Each entry shows: code, name_th, unit, discipline badge
- Target: search "ปูน" → filtered results in < 500ms

### 6. Project Detail Page
- Route: `/projects/{id}`
- Show: project name, status, floors list, rooms per floor
- Floors expandable/collapsible
- Each room shows: room_type, area, height
- Spec versions list (link to spec detail)

### 7. Routing Setup
- Install `react-router-dom` (already in package.json as v7)
- Routes:
  - `/login` — Login/Register
  - `/register` — Register form
  - `/` — Dashboard (protected)
  - `/catalog` — Catalog browser (protected)
  - `/projects/:id` — Project detail (protected)
  - `/brief` — Brief Mode (keep existing static mock for now)
  - `/canvas` — Canvas (keep existing static mock)
  - `/handoff` — Handoff (keep existing static mock)
  - `/validation` — Validation (keep existing static mock)
  - `/documents` — Documents (keep existing static mock)
  - `/audit` — Audit (keep existing static mock)

---

## UAT Criteria (ALL must pass)

- [ ] Login → redirect to dashboard → shows username (Thai display_name)
- [ ] Catalog search "ปูน" → filtered results in < 500ms
- [ ] Project list: shows all user's projects with status badges
- [ ] Responsive: 1024px no horizontal scroll
- [ ] Thai: all buttons/labels in Thai, dates in DD/MM/YYYY
- [ ] Logout → redirect to login → session revoked

## CI Requirements

After all changes, these MUST pass:
```bash
cd src/frontend && npm run lint    # ESLint
cd src/frontend && npm run test    # Vitest
cd src/frontend && npm run build   # TypeScript + Vite
```

## Dependencies to Install

```bash
cd src/frontend
npm install @tanstack/react-query zustand
```

## IMPORTANT RULES

1. **DO NOT modify backend** — all endpoints already exist and work
2. **DO NOT delete existing static mocks** — keep BriefModePage, Canvas, etc. as-is, just add routing around them
3. **All UI text in Thai** — buttons, labels, error messages, dates
4. **Date format:** DD/MM/YYYY (Thai standard)
5. **NO localStorage for tokens** — access token in Zustand store (memory), refresh handled by backend HttpOnly cookie
6. **Follow existing code style** — look at how `scaffoldApi.ts` and `PropertyField.tsx` are written
7. **No placeholders, no TODOs, no stubs** — complete implementation
8. **Do NOT deploy** — stop at CI green

## Reference Files to Read First

1. `src/frontend/src/services/scaffoldApi.ts` — existing API client pattern
2. `src/frontend/src/App.tsx` — current mock shell (understand the structure)
3. `src/frontend/src/components/PropertyField.tsx` — component style reference
4. `src/frontend/package.json` — existing dependencies
5. `src/backend/app/api/` — all backend routes (read to understand API contract)
6. `src/backend/app/schemas/` — Pydantic schemas (shows exact response shapes)
