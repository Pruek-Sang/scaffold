# SCAFFOLD Frontend Handoff

> **Purpose:** Complete frontend architecture spec for SCAFFOLD — Thai Residential BIM Platform.
> **Companion to:** `SCAFFOLD_DESIGN.md` (visual tokens) + `SCAFFOLD_COMPONENT_LIBRARY.md` (components)
> **Audience:** AI agents and human developers building the frontend
> **Backend reference:** `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` + `APPENDIX_v2_1.md`
> **Version:** 1.0 (2026-05)

---

## Table of Contents

```
0. How to Use This Document
1. Project Identity & Vision
2. BIM Mental Models (5 core concepts)
3. User Roles & Permissions Matrix
4. Tech Stack Decision Record
5. Application Architecture
6. Page Specifications (9 pages)
7. State Management Strategy
8. API Contract (Typed)
9. WebSocket Protocol
10. Authentication & Authorization
11. Routing & Navigation
12. Error Handling Patterns
13. Performance Strategy
14. Testing Strategy
15. Deployment & Build
16. AI Agent Operating Manual
```

---

## 0. How to Use This Document

This document is one of three SCAFFOLD frontend artifacts:

```
SCAFFOLD_FRONTEND_HANDOFF.md   ← THIS FILE — what to build, why, and how it fits together
SCAFFOLD_DESIGN.md             ← How it should look (Stitch DESIGN.md format)
SCAFFOLD_COMPONENT_LIBRARY.md  ← Production component implementations
```

**For AI agents:** Read in this order:
1. **HANDOFF** (this file) sections 1-5 to understand what SCAFFOLD is
2. **DESIGN** to understand the visual language
3. **COMPONENT_LIBRARY** for the building blocks
4. Return to **HANDOFF** sections 6-16 for implementation specifics

**For human developers:** Use HANDOFF as the spec, COMPONENT_LIBRARY as your component pantry, DESIGN as the styleguide. The HANDOFF is the single source of truth when the three files conflict (it shouldn't, but if it does, HANDOFF wins on architecture, DESIGN wins on visuals, COMPONENT_LIBRARY wins on implementation patterns).

**Critical assumptions disclosure:** This handoff was written before the AI service spec and Auth/license service spec were finalized. API contracts in Section 8 represent the *expected* shape; verify against backend before implementation. All AI service endpoints (Section 8.5) are marked `[DRAFT]`.

---

## 1. Project Identity & Vision

### 1.1 What SCAFFOLD Is

**SCAFFOLD** is a BIM-native residential design platform for Thai engineers and homeowners. It produces **a single coordinated building model** that drives every downstream artifact — floor plans, electrical schedules, sanitary diagrams, BOQ spreadsheets, structural calculations, AutoCAD drawings, and engineer-stamped PDFs.

### 1.2 What SCAFFOLD Is Not

- **Not a CAD drawing tool** — drawings are *outputs* of the model, not the source of truth
- **Not a chat AI wrapper** — Brief Mode uses chat as input, but the database is BIM-native
- **Not a generic SaaS template** — the entire UI is engineered around the Property\<T\> system and discipline workflows
- **Not Revit/AutoCAD** — those tools take years to learn; SCAFFOLD is built for a homeowner to start a project in 5 minutes and an engineer to sign off in 30 minutes

### 1.3 Three Audiences, One Model

```
Owner          (homeowner)     →  Brief mode + Document Center (read-mostly)
Engineer       (licensed)      →  Canvas + Engineer Review + Validation (write-permission)
Contractor     (constructor)   →  BOQ + Schedule + Drawings (read-only)
```

All three see the *same model*. Permissions are role-driven, not data-fork-driven.

### 1.4 Vision Statement

> Anyone in Thailand should be able to design a 2-floor residential house in **30 minutes** with AI assistance, get every standard document an engineer needs, and sign off the result with regulatory confidence — all from one BIM-native source of truth.

### 1.5 Core Promise to the User

| Audience | What we promise |
|---|---|
| Owner | "Tell me your house in plain Thai. I'll generate a buildable model and quote in 5 minutes." |
| Engineer | "I'll do 80% of the routine. You only sign off the 20% that requires your judgment and license." |
| Contractor | "Every BOQ line ties back to a model object. No more 'where did that quantity come from?'" |

---

## 2. BIM Mental Models

Frontend developers and AI agents **must internalize these 5 concepts** before writing any code. Misunderstanding any one of them leads to architectural mistakes.

### 2.1 Mental Model 1: BIM ≠ Drawing

```
WRONG  (CAD mental model):  
  User draws lines on canvas → app saves SVG/DXF → app generates PDF from SVG

RIGHT  (BIM mental model):
  User edits MODEL (walls, doors, electrical fixtures, properties)
  → MODEL saved to DB (typed objects, not geometry)
  → Documents are *VIEWS* generated from the model
  → Floor plan PDF, BOQ XLSX, SLD diagram are different *renderings* of the same data
```

**Implication for frontend:**
- The Canvas is a *view onto the model*, not the model itself
- Editing a wall on Canvas mutates the wall *object*, not pixels
- Re-rendering the Canvas after a property change is automatic
- Generating a PDF doesn't "create" anything new — it formats existing data

### 2.2 Mental Model 2: Type Catalog = Gold

Every object instance points to a **type** in the catalog:

```
WRONG: A wall has its own thickness=100mm property  
RIGHT: A wall references type W1 (in TypeCatalog), W1.thickness=100mm
```

When the engineer changes W1's thickness from 100 to 120, **every W1 wall in the project updates**. The catalog is the *single source of truth* for type-level properties; instances inherit and may override.

**Catalog covers:** wall types (W1, W2, W3...), door types (D1, D2...), window types (WD1...), lighting fixtures (L1, L2...), outlets (O1, O2...), pipe sizes, switch types.

**Implication for frontend:**
- `<TypeCatalogPanel>` is a foundational component
- Property editors must distinguish "instance override" from "type default"
- Engineer review involves catalog editing as much as instance editing
- BOQ rolls up by type, not by instance

### 2.3 Mental Model 3: Document = View

```
Project Model (single source of truth)
       ↓ (rendered as)
       ├─ Floor plan PDF       (architecture view)
       ├─ Lighting RCP PDF     (electrical lighting view)
       ├─ Receptacle plan PDF  (electrical outlets view)
       ├─ Single-line diagram  (electrical SLD view)
       ├─ Pipe layout PDF      (sanitary view)
       ├─ BOQ XLSX             (quantity rollup view)
       ├─ Schedules XLSX       (door/window/fixture view)
       └─ AutoCAD DXF + LSP    (CAD-native view)
```

Each view has a `last_synced_at` timestamp. If the model changed after that timestamp, the view is **stale** and must be regenerated.

**Frontend implication:**
- Document Center shows status: `live` (fresh) | `stale` (model newer) | `preliminary` (LOD < 200) | `generating` (in progress)
- "Regenerate" buttons must be visible whenever stale
- Documents are never the source — clicking edit on a PDF is meaningless

### 2.4 Mental Model 4: Audience-Driven Permission

Every action checks: **who is this user, and what audience does this object serve?**

```
Action: Edit "Load bearing" property of wall W1
Owner attempt:    🚫 Locked icon, tooltip "Engineer review required"
Engineer attempt: ✅ Editable
Contractor attempt: 🚫 Read-only entire panel
```

Permissions live in 3 places:
1. **Object property level** — `engineer_only: true` on Property\<T\>
2. **View level** — Owner sees Brief & Documents but not Engineer Review
3. **Action level** — Only engineers can sign off a discipline

**Frontend implication:**
- Every editable component receives `editable: boolean` from upstream
- Disabled state is informative, not punitive (tooltip explains *why*)
- Hide vs. disable is intentional: hide if user *shouldn't see it exists*, disable if user *should know it exists but can't change it*

### 2.5 Mental Model 5: Property\<T\>

The most important type in the entire system:

```typescript
interface Property<T> {
  value: T
  status: 'confirmed' | 'default' | 'unknown' | 'engineer_only' | 'calculated'
  source: 'user' | 'system_default' | 'type_catalog' | 'calculation' | 'engineer'
  confidence: number  // 0..1
  last_modified: string  // ISO timestamp
  modified_by: string    // user id
}
```

Every BIM object property uses this wrapper. **Never display a raw value without its status.** The status is the difference between:

- "100 mm" (the wall is exactly 100 mm — confirmed)
- "100 mm" (system guess; engineer hasn't reviewed — default)
- "— missing" (required by code, no value — unknown)
- "100 mm 🔒" (engineer-set; can't be changed by owner — engineer_only)
- "100 mm fx" (auto-calculated from other inputs — calculated)

**Frontend implication:**
- The signature `<PropertyField>` component is the most-used component
- Lists/tables that show properties must convey status visually (column or icon)
- Schedules export must include status as a column ("AUTO" / "USR" / "ENG" / "CALC")

---

## 3. User Roles & Permissions Matrix

### 3.1 Roles

| Role | Persona | Auth method |
|---|---|---|
| `owner` | Homeowner, builder, real estate owner | Email + password / Google OAuth |
| `engineer` | Licensed Thai engineer (PE) | Email + password + license verification |
| `contractor` | Construction contractor | Email + invitation token |
| `admin` | Anthropic-internal | SSO |

### 3.2 Permission Matrix (Page-Level)

| Page | Owner | Engineer | Contractor | Admin |
|---|---|---|---|---|
| Project List | ✅ own | ✅ assigned | ✅ assigned | ✅ all |
| Brief Mode | ✅ R/W | ✅ R/W | ❌ | ✅ |
| Canvas 2D | ✅ R | ✅ R/W | ✅ R | ✅ |
| Canvas 3D | ✅ R | ✅ R/W | ✅ R | ✅ |
| Schedule | ✅ R | ✅ R/W | ✅ R | ✅ |
| Engineer Review | ❌ | ✅ R/W | ❌ | ✅ |
| Validation Report | ✅ R | ✅ R/W | ✅ R | ✅ |
| Document Center | ✅ R + DL | ✅ R/W + DL | ✅ DL only | ✅ |
| Audit Log | ✅ R own | ✅ R | ✅ R own | ✅ |
| Settings | ✅ own | ✅ own | ✅ own | ✅ all |

### 3.3 Permission Matrix (Action-Level)

| Action | Owner | Engineer | Contractor | Notes |
|---|---|---|---|---|
| Create project | ✅ | ✅ | ❌ | |
| Delete project | ✅ if owner of | ✅ if assigned | ❌ | |
| Edit non-engineer property | ✅ | ✅ | ❌ | |
| Edit engineer-only property | ❌ | ✅ | ❌ | `engineer_only: true` props |
| Sign off discipline | ❌ | ✅ | ❌ | Architecture / Electrical / Sanitary / Civil |
| Trigger validation | ✅ | ✅ | ❌ | |
| Generate documents | ✅ | ✅ | ❌ | |
| Download documents | ✅ | ✅ | ✅ | Contractor only after engineer signoff |
| Add comment | ✅ | ✅ | ✅ | |
| Resolve comment | ✅ if author | ✅ | ✅ if author | |
| Invite collaborator | ✅ if project owner | ✅ if assigned | ❌ | |
| Modify Type Catalog | ❌ | ✅ | ❌ | Catalog edits affect all instances |
| View audit log | ✅ R own actions | ✅ R all | ✅ R own | |

### 3.4 Frontend Implementation

```typescript
// hooks/usePermissions.ts
import { useCurrentUser } from './useCurrentUser'
import { useCurrentProject } from './useCurrentProject'

export function usePermissions() {
  const user = useCurrentUser()
  const project = useCurrentProject()

  return {
    canEditEngineerProps: user?.role === 'engineer' || user?.role === 'admin',
    canSignOff: user?.role === 'engineer',
    canModifyCatalog: user?.role === 'engineer' || user?.role === 'admin',
    canDeleteProject: user?.id === project?.owner_id || user?.role === 'admin',
    canDownloadDocs: ['owner', 'engineer', 'admin'].includes(user?.role ?? '') ||
      (user?.role === 'contractor' && project?.engineer_signed_off),
    isReadOnly: user?.role === 'contractor',
  }
}
```

Components consume this:

```tsx
const { canEditEngineerProps } = usePermissions()
return <PropertyField editable={canEditEngineerProps && !isLocked} ... />
```

---

## 4. Tech Stack Decision Record

### 4.1 Stack

```yaml
runtime:
  node: '>=20.10'
  pnpm: '>=9.0'

framework:
  build_tool: vite@5  # NOT Next.js (we don't need SSR; SPA is sufficient)
  react: '^18.2'
  typescript: '^5.3' (strict mode mandatory)
  router: '@tanstack/react-router@1'  # Type-safe, file-based

state:
  client: zustand@4   # Local UI state (canvas viewport, modals, tool selection)
  server: '@tanstack/react-query@5'  # Server state, caching, optimistic updates
  forms: 'react-hook-form@7' + 'zod@3'

styling:
  framework: tailwindcss@3
  primitives: '@radix-ui/react-*'  # Headless components
  icons: '@tabler/icons-react'  # 4500+ icons, engineering-friendly
  animation: framer-motion@11 (sparingly)

canvas_2d:
  konva: '^9.3'
  react-konva: '^18.2'

canvas_3d:
  three: '^0.160'
  '@react-three/fiber': '^8.15'
  '@react-three/drei': '^9.96'

ifc:
  web-ifc: '^0.0.50'  # WASM IFC parser
  web-ifc-three: '^0.0.125'  # Three.js IFC renderer

data_table:
  '@tanstack/react-table': '^8.11'

charts:
  recharts: '^2.10'  # For LOD progress, validation trends

api:
  fetch: native fetch + custom wrapper (NOT axios)
  websocket: native WebSocket + reconnect logic
  schema: zod  # API response validation

dates:
  date-fns: '^3.0'
  date-fns-tz: '^2.0'

i18n:
  i18next: '^23'
  react-i18next: '^14'
  formats: th + en
  default: th

testing:
  unit: vitest@1
  component: '@testing-library/react@14'
  e2e: playwright@1.40
  storybook: '^7.6'

dev:
  eslint: '^8'
  prettier: '^3'
  husky: '^9'
  lint-staged: '^15'
```

### 4.2 Rejected Alternatives & Why

| Considered | Rejected | Reason |
|---|---|---|
| Next.js | ❌ | No SSR need; build complexity wasted on auth-only app |
| Redux Toolkit | ❌ | Zustand simpler; TanStack Query covers server state |
| Material-UI | ❌ | Heavy bundle, fights our design system |
| styled-components | ❌ | Runtime cost; Tailwind faster + zero runtime |
| Framer Motion (default) | ⚠️ Allowed but sparse | Most animations should be CSS transitions |
| Axios | ❌ | Native fetch + zod validation cleaner |
| Lucide Icons | ❌ | Tabler has more engineering icons |
| Chakra UI | ❌ | Same reason as MUI |
| react-router (v6) | ❌ | TanStack Router has type safety + file routes |

### 4.3 Bundle Budget

```
Initial JS (gzipped):     < 250 KB
Initial CSS (gzipped):    < 30 KB
Canvas page chunk:        < 400 KB (Konva is heavy)
3D page chunk:            < 800 KB (Three.js + IFC.js heavy)
Time to Interactive:      < 3.0s on cable, < 6.0s on 3G
Lighthouse (perf):        ≥ 85
```

---

## 5. Application Architecture

### 5.1 Folder Structure

```
src/
├── api/                   # API client + TanStack Query keys
│   ├── client.ts         # fetch wrapper with auth interceptor
│   ├── projects.ts       # project queries + mutations
│   ├── objects.ts        # BIM object queries + mutations
│   ├── catalog.ts        # type catalog queries
│   ├── documents.ts      # document generation + downloads
│   ├── validation.ts     # validation runner queries
│   ├── audit.ts          # audit log queries
│   ├── ai.ts             # Brief Mode AI streaming
│   └── auth.ts           # auth + session
│
├── components/           # See COMPONENT_LIBRARY.md for full list
│   ├── ui/              # Primitives (Button, Badge, Modal...)
│   ├── property/        # PropertyField, PropertyPanel, StatusIcon
│   ├── shell/           # TopBar, Sidebar, StatusBar, PageLayout
│   ├── canvas/          # CanvasViewport, layers, tools
│   ├── brief/           # ChatBubble, BriefInput, LivePreview
│   ├── documents/       # DocumentCard, ProjectPackage
│   ├── validation/      # IssueCard, RuleFilter
│   ├── engineer/        # SignOffPanel, DisciplineApproval
│   └── schedule/        # ScheduleTable, BoqRollup
│
├── pages/               # File-based routes (TanStack Router)
│   ├── _authenticated/
│   │   ├── projects.tsx           # /projects
│   │   ├── projects.$id.brief.tsx
│   │   ├── projects.$id.canvas.tsx
│   │   ├── projects.$id.canvas-3d.tsx
│   │   ├── projects.$id.schedule.tsx
│   │   ├── projects.$id.engineer.tsx
│   │   ├── projects.$id.validation.tsx
│   │   ├── projects.$id.documents.tsx
│   │   └── projects.$id.audit.tsx
│   ├── login.tsx
│   ├── signup.tsx
│   └── __root.tsx
│
├── stores/              # Zustand stores
│   ├── canvasStore.ts
│   ├── snapStore.ts
│   ├── briefStore.ts
│   └── uiStore.ts        # global modals, toasts, density
│
├── hooks/               # Custom hooks
│   ├── useCurrentUser.ts
│   ├── useCurrentProject.ts
│   ├── usePermissions.ts
│   ├── useProjectWebSocket.ts
│   ├── usePresence.ts
│   ├── useSnapEngine.ts
│   ├── useSaveStatus.ts
│   └── useKeyboardShortcut.ts
│
├── lib/
│   ├── cn.ts             # className merger
│   ├── format.ts         # Thai-aware formatters
│   ├── validation.ts     # zod schemas
│   ├── geometry.ts       # 2D math helpers
│   ├── snap.ts           # snap engine
│   └── i18n.ts
│
├── types/
│   ├── bim.ts            # BimObject, Wall, Door, Light, etc.
│   ├── property.ts       # Property<T>, PropertyStatus
│   ├── api.ts            # API request/response types
│   └── ws.ts             # WebSocket message types
│
├── locales/
│   ├── th.json
│   └── en.json
│
├── styles/
│   ├── globals.css
│   └── tailwind.css
│
├── App.tsx
└── main.tsx
```

### 5.2 Module Boundaries

**Strict rules** (enforced by ESLint):

- `pages/` may import from `components/`, `hooks/`, `api/`, `stores/`, `lib/`
- `components/` may import from `components/`, `hooks/`, `lib/`, `types/`. **Not** from `api/` directly (use hooks)
- `api/` may import from `lib/`, `types/`. **Not** from `components/`, `pages/`, `hooks/`
- `stores/` may import from `lib/`, `types/`. **Not** from anything else
- `hooks/` may import from `api/`, `stores/`, `lib/`, `types/`
- `lib/` and `types/` are leaves; they import only from each other or external packages

This prevents circular dependencies and keeps the API layer testable in isolation.

### 5.3 Data Flow

```
User action (click, key, drag)
         ↓
React component
         ↓
Hook (useFooMutation / useFooQuery)
         ↓
TanStack Query → fetch wrapper → backend
         ↓
Response validated by zod
         ↓
TanStack Query cache update
         ↓
Components re-render (useQuery returns new data)

For real-time updates:
WebSocket message → useProjectWebSocket → qc.setQueryData → re-render
```

---

## 6. Page Specifications

There are **9 pages**. Each has: route, audience, layout, key components, state, key interactions, and edge cases.

### 6.1 Project List (`/projects`)

**Route:** `/projects`
**Audience:** All authenticated users
**Layout:** Pattern C (1-column, max 1200px)

```
┌────────────────────────────────────────────────────────────┐
│ [Sidebar 56px] │ Projects                       [+ New]    │
│                │ ─────────────────                          │
│                │ Filter: [ My ▾ ] [ Active ▾ ] [ Search…]  │
│                │                                            │
│                │ ┌──────────────────────────────────────┐ │
│                │ │ 🏠 บ้านนายท่าน          v3 LOD 200   │ │
│                │ │ 142 m² · ฿2.5M est                  │ │
│                │ │ Eng: นายสมศักดิ์ · 17 docs · 2 issues│ │
│                │ │ Last: 2h ago by you                  │ │
│                │ └──────────────────────────────────────┘ │
│                │ (more cards...)                            │
└────────────────────────────────────────────────────────────┘
```

**Components used:**
- `<Card>`, `<Button>`, `<Badge>`, `<LodIndicator>`, `<Input>` (search), `<Select>` (filter)

**State:**
- `useProjectsQuery({ scope: 'mine' | 'assigned' | 'all', status })` — TanStack Query
- Local: search input, sort order

**Key interactions:**
- Click card → navigate to `/projects/$id/brief` (or last-visited tab)
- "+ New" → modal with project setup wizard (3 fields: name, lot size, occupants)
- Right-click card → contextual menu (Duplicate, Archive, Delete)

**Empty state:**
```
🏠 No projects yet.
   Start your first design with one Thai sentence.
   [+ New project]
```

**Loading state:** 6 skeleton cards (gray panels, no content)

**Edge cases:**
- User has 100+ projects → paginate (TanStack Query infinite scroll)
- User has revoked engineer license → show warning banner above list
- Project shared with you but original owner deleted account → show "[Owner archived]" badge

---

### 6.2 Brief Mode (`/projects/$id/brief`)

**Route:** `/projects/$id/brief`
**Audience:** Owner + Engineer (NOT Contractor)
**Layout:** Pattern B (chat 60% / preview 40%)

```
┌────────────────────────────────────────────────────────────┐
│ [TopBar tabs: ▸Brief Canvas Documents Engineer Review]    │
├──┬──────────────────────────────────┬───────────────────────┤
│Si│ Chat thread                      │ LIVE PREVIEW          │
│de│  S  รับทราบเจ้าค่ะ                 │                       │
│ba│     สร้าง Initial Model แล้ว     │ [Floor 2 mini-plan]   │
│r │  U  บ้าน 2 ชั้น 3 ห้องนอน...      │                       │
│  │  S  [stats grid: 142m² ...]      │ [Floor 1 mini-plan]   │
│  │     [Open Canvas → ปรับห้อง ...]  │                       │
│  │                                  │ Objects: 82           │
│  │  [Input: พิมพ์ข้อความ Omnia...]   │ Auto-defaults: 47     │
│  │                          [Send]  │ Open questions: 0     │
│  │                                  │ LOD: 200              │
│  │                                  │                       │
│  │                                  │                       │
└──┴──────────────────────────────────┴───────────────────────┘
```

**Components used:**
- `<ChatBubble variant="bot|user">`, `<ChatCard variant="info|warning">`
- `<Input>` (multi-line textarea variant), `<Button variant="primary">` (send)
- `<MiniFloorPlan>` (custom — see below)
- `<LiveStatsPanel>` (count + LOD)

**State:**
- `useBriefStore()` (Zustand) — chat history, draft, isStreaming
- `useProjectModel(projectId)` (TanStack Query) — for live preview rerender
- WebSocket for streaming AI responses

**Key interactions:**
- Type → send → bot streams response (with debouncing for cost control)
- Bot may emit "actions" (buttons): Open Canvas, Adjust rooms, Send to engineer
- Live preview updates immediately when model changes (server pushes via WS)
- Empty state shows starter prompts: "บ้าน 2 ชั้น", "ทาวน์เฮาส์", "บ้านสวน"

**MiniFloorPlan component:**
- SVG-based, simplified rendering (no Konva — it's a preview, not interactive)
- Shows rooms color-coded by use (bedroom blue, kitchen amber, bath sky)
- Click → navigate to Canvas centered on that room

**Loading states:**
- AI streaming → bot bubble shows pulsing cursor, text appears word-by-word
- Model regeneration → preview shows "rebuilding…" overlay

**Edge cases:**
- AI returns ambiguity → shows clarification card with 2-3 button choices
- AI fails to parse → graceful error: "Omnia ฟังไม่ออก ลองพิมพ์ใหม่อีกครั้ง"
- User on slow connection → streaming pauses, retry banner shown
- LOD < 200 after brief → "Open in Canvas" disabled with tooltip "Brief is still preliminary; finish required questions first"

---

### 6.3 Canvas 2D (`/projects/$id/canvas`)

**Route:** `/projects/$id/canvas`
**Audience:** Owner (read), Engineer (write), Contractor (read)
**Layout:** Pattern A (3-column)

```
┌────────────────────────────────────────────────────────────┐
│ [TopBar]                                                   │
├──┬──────────────┬──────────────────────────┬─────────────┤
│Si│ ToolPanel    │ Canvas (Konva Stage)     │ PropertyPanel│
│de│ 240px        │                          │ 280px        │
│ba│              │ [CanvasToolbar floats]   │              │
│r │ Disciplines  │                          │ Wall · W1    │
│  │ ☑ Arch       │                          │ Master bdrm  │
│  │ ☑ Elec       │                          │              │
│  │ ☐ Sani       │     ↑                    │ ▌Material    │
│  │ ☐ Civ        │   ╔═════╗                │  W1 wall  ✓ │
│  │              │   ║ Master ║              │              │
│  │ Type catalog │   ║ 16 m² ║              │ ▌Thickness   │
│  │ Walls        │   ╚═════╝                │  100 mm  ✨  │
│  │ ▶ W1 (default)│                          │              │
│  │   W2         │                          │ ▌Fire rating │
│  │ Doors        │                          │  — missing⚠ │
│  │ ▶ D1         │                          │              │
│  │              │                          │ ▌Load bearing│
│  │              │                          │  — pending🔒 │
├──┴──────────────┴──────────────────────────┴─────────────┤
│ StatusBar: saved · spec v3 · LOD 200 · 1m=50px · 1 user   │
└────────────────────────────────────────────────────────────┘
```

**Components used:**
- `<CanvasViewport>` (Konva)
- `<CanvasToolbar>` (floating)
- `<DisciplineFilter>`, `<TypeCatalogPanel>` (in ToolPanel)
- `<PropertyPanel>` (right)
- `<StatusBar>` (bottom)

**State:**
- `useCanvasStore()` — viewport, tool, selection, layers, snap, grid
- `useProjectModel(projectId)` — TanStack Query
- `useObjectMutation()` — for property edits (optimistic)
- WebSocket for real-time multi-user (cursor, edits)

**Key interactions:**

| Input | Tool | Action |
|---|---|---|
| Click empty | any | Deselect all |
| Click object | select | Select single |
| Shift + click | select | Add to selection |
| Drag empty | select | Marquee select |
| Click + drag object | select | Move (with snap) |
| Wheel | any | Zoom (centered on cursor) |
| Space + drag | any | Pan (temporary) |
| H | any | Switch to pan tool |
| V | any | Switch to select tool |
| M | any | Switch to measure tool |
| W | any | Switch to draw wall tool |
| Esc | any | Cancel current operation, deselect |
| Del / Backspace | any | Delete selected (with confirm if >5) |
| Cmd/Ctrl + Z | any | Undo last action |
| Cmd/Ctrl + Shift + Z | any | Redo |

**Performance constraints:**
- Smooth pan/zoom at 60 fps with up to 1000 objects
- Layer toggle re-render < 100ms
- First paint of model < 1500ms after data arrives

**Edge cases:**
- User selects object that another user is editing → show their cursor + lock indicator, disable property edits, "Being edited by ${name}"
- WebSocket disconnects → show banner "Working offline — changes will sync when reconnected", queue mutations
- Model has 5000+ objects → chunked rendering, viewport-culling, "show fewer details" hint

---

### 6.4 Canvas 3D (`/projects/$id/canvas-3d`)

**Route:** `/projects/$id/canvas-3d`
**Audience:** Same as Canvas 2D
**Layout:** Pattern A (3-column, but ToolPanel is simpler)

```
┌────────────────────────────────────────────────────────────┐
│ [TopBar]                                                   │
├──┬──────────────┬──────────────────────────┬─────────────┤
│Si│ ToolPanel    │ 3D Viewport (Three.js)   │ PropertyPanel│
│de│              │                          │              │
│ba│ View         │      ╔══════════╗         │  same as 2D  │
│r │ • Perspective│     ╱           ╲        │              │
│  │ ○ Top        │    ╱   3D model  ╲       │              │
│  │ ○ Front      │   ╱              ╲      │              │
│  │ ○ Side       │   ╲              ╱       │              │
│  │              │    ╲            ╱        │              │
│  │ Display      │     ╲══════════╱         │              │
│  │ ☑ Walls      │                          │              │
│  │ ☑ Furniture  │ [Cam controls float]     │              │
│  │ ☑ Lighting   │                          │              │
│  │ ☐ Annotations│                          │              │
│  │              │                          │              │
│  │ Lighting sim │                          │              │
│  │ Time: 14:00 │                          │              │
│  │ Date: Jun 21│                          │              │
└──┴──────────────┴──────────────────────────┴─────────────┘
```

**Components used:**
- `<Canvas3DViewport>` — Three.js + R3F
- `<ViewSelector>` (perspective/top/front/side)
- `<DisplayLayers>` (similar to 2D DisciplineFilter)
- `<LightingSimulator>` (slider for time of day)

**State:**
- `useCanvas3DStore()` — camera position, viewmode, displayed layers, sun position
- Same model query as 2D (shared cache)

**Key interactions:**
- Orbit/pan/zoom via OrbitControls
- Click object → select (same selectedIds shared with 2D!)
- Day/night slider → re-light scene
- Switch to 2D button → top-down camera then transition to 2D page

**Performance:**
- Use IFC.js for IFC import; otherwise extrude 2D walls to 3D meshes
- Geometry instancing for repeated objects (windows, doors)
- LOD-based mesh simplification when far from camera
- Target: 30+ fps with 5000 polygons

**Edge cases:**
- WebGL not available → fallback message + 2D-only mode
- Mobile/tablet → simplified controls, lower poly
- IFC import fails → graceful error, offer to retry or skip

---

### 6.5 Schedule (`/projects/$id/schedule`)

**Route:** `/projects/$id/schedule`
**Audience:** Same as Canvas (Owner R, Engineer R/W, Contractor R)
**Layout:** Pattern A (3-column)

```
┌────────────────────────────────────────────────────────────┐
│ [TopBar]                                                   │
├──┬──────────────┬───────────────────────────────────────────┤
│Si│ Sub-tabs     │ Door schedule                             │
│de│ • Doors (12)│                                            │
│ba│ ○ Windows(8)│ ┌──────────────────────────────────────┐│
│r │ ○ Walls (24)│ │ Type│Width│Height│Material│Qty│ Status ││
│  │ ○ Lighting  │ ├─────┼─────┼──────┼────────┼───┼────────┤│
│  │ ○ Outlets   │ │ D1  │ 900 │ 2100 │Solid   │ 8 │ ✓ confirmed│
│  │ ○ Pipes     │ │ D2  │ 700 │ 2100 │Hollow  │ 4 │ ✨ default │
│  │ ○ Fixtures  │ │ ... │     │      │        │   │            │
│  │              │ └──────────────────────────────────────┘│
│  │ Filters     │                                            │
│  │ Floor: All ▾│ Total: 12 doors · 4 types                 │
│  │ Disc: All ▾ │                                            │
│  │              │ [Export: XLSX] [Export: PDF]              │
└──┴──────────────┴───────────────────────────────────────────┘
```

**Components used:**
- `<ScheduleTable>` (built on `@tanstack/react-table`)
- `<Tabs>` for category sub-navigation
- `<Select>` for filters
- `<Badge>` for status column
- `<Button>` for exports

**State:**
- `useScheduleQuery({ projectId, category })` — server data
- Local: filters (floor, discipline), sort, column visibility

**Key interactions:**
- Click row → select object on Canvas (deep-link with state)
- Click status badge → opens explanation tooltip
- Inline edit (engineer only) → cell becomes input, Enter to save
- Export XLSX → uses backend endpoint, downloads with audit tag
- Bulk select → batch operations (set type, set status)

**Edge cases:**
- Schedule has 0 items → empty state per category ("No doors in this project")
- Inline edit conflicts with WS update → show stale-value warning, ask to merge
- Export fails → toast with retry button

---

### 6.6 Engineer Review (`/projects/$id/engineer`)

**Route:** `/projects/$id/engineer`
**Audience:** Engineer + Admin only
**Layout:** Pattern B (2-column, max 1100px)

```
┌────────────────────────────────────────────────────────────┐
│ [TopBar]                                                   │
├──┬──────────────────────────────────────────────────────────┤
│Si│ Engineer review                            ⚙ My Profile │
│de│ ─────────────────                                        │
│ba│ Project: บ้านนายท่าน · v3 · LOD 200                     │
│r │                                                          │
│  │ ┌─ Discipline status ──────────────────────────────────┐│
│  │ │ Architecture     ✓ Signed by ผม · 12 May 2026 14:30  ││
│  │ │ Electrical       ◌ 3 items pending review             ││
│  │ │   ├ Load schedule [Review]                            ││
│  │ │   ├ Single-line diagram [Review]                      ││
│  │ │   └ Lighting RCP [Review]                             ││
│  │ │ Sanitary         ⚠ 1 critical issue                   ││
│  │ │ Civil/Structural ◌ Not started                        ││
│  │ └──────────────────────────────────────────────────────┘│
│  │                                                          │
│  │ ┌─ Engineer-only properties (47) ──────────────────────┐│
│  │ │ ▌Wall load bearing             — pending  W1, W3     ││
│  │ │ ▌Beam dimensions               — pending  B1-B5      ││
│  │ │ ▌Foundation type               — pending  F1         ││
│  │ │ ... (44 more)                                         ││
│  │ │ [Bulk fill: I confirm all defaults are correct] ✓     ││
│  │ └──────────────────────────────────────────────────────┘│
│  │                                                          │
│  │ ┌─ My signoff ─────────────────────────────────────────┐│
│  │ │ I, นายสมศักดิ์ (PE 12345), have reviewed and approve  ││
│  │ │ Architecture / Electrical / Sanitary / Civil          ││
│  │ │ ☐ Architecture  ☐ Electrical  ☐ Sanitary  ☐ Civil    ││
│  │ │                                                       ││
│  │ │ Comments: [textarea]                                  ││
│  │ │                            [Cancel] [Sign off →]     ││
│  │ └──────────────────────────────────────────────────────┘│
└──┴──────────────────────────────────────────────────────────┘
```

**Components used:**
- `<DisciplineStatusList>`
- `<EngineerOnlyPropertyList>` (specialized PropertyField list)
- `<SignOffPanel>` (custom — handles license confirmation)
- `<Modal>` for confirmation flow

**State:**
- `useEngineerReviewQuery({ projectId })` — server data
- Local: selected disciplines for signoff, comment draft

**Key interactions:**
- "[Review]" button per item → opens drawer/modal with detail
- Bulk fill → confirms then sets all `engineer_only` defaults
- Sign off → modal: re-enter license number to confirm, generate signed PDF
- After signoff: status changes to "✓ Signed", regenerates documents with engineer stamp

**Critical UX:**
- Signoff is **legally binding** — show clear warning before final confirm
- Once signed, certain properties become permanently locked (audit trail)
- Engineer can revoke signoff (within 24h, beyond 24h requires admin)

**Edge cases:**
- Engineer's license expired → block signoff, show renewal link
- Multiple engineers assigned → only one can hold "primary" status; others can review but not signoff
- Signoff after-hours → no special handling, just timestamp
- Owner removes engineer from project → engineer's signoff is invalidated, owner notified

---

### 6.7 Validation Report (`/projects/$id/validation`)

**Route:** `/projects/$id/validation`
**Audience:** Owner R, Engineer R/W, Contractor R
**Layout:** Pattern B (2-column, max 1000px)

```
┌────────────────────────────────────────────────────────────┐
│ [TopBar]                                                   │
├──┬──────────────────────────────────────────────────────────┤
│Si│ Validation report                                        │
│de│ ─────────────────                                        │
│ba│ Last run: 2 min ago · 47 rules · 3 issues found         │
│r │                              [↻ Re-run validation]       │
│  │                                                          │
│  │ Filter: [All ▾] [All severities ▾] [All disc ▾] [Search]│
│  │                                                          │
│  │ ┌──────────────────────────────────────────────────────┐│
│  │ │▌CRITICAL · ARCH · TIS-1330                           ││
│  │ │ Insufficient daylight in Bedroom 2                    ││
│  │ │ Floor 1 · Bedroom 2                                  ││
│  │ │ Cause: Window/floor ratio is 8% (< 10% required)     ││
│  │ │ Suggestion: Enlarge window WD2 by 200mm              ││
│  │ │ Reference: TIS-1330 §5.3.2                           ││
│  │ │ [Jump to Canvas →] [✨ Explain] [✓ Mark resolved]   ││
│  │ └──────────────────────────────────────────────────────┘│
│  │                                                          │
│  │ ┌──────────────────────────────────────────────────────┐│
│  │ │▌WARNING · ELEC · NEC-2020-210.52                     ││
│  │ │ Outlet spacing exceeds 12 ft in Living room          ││
│  │ │ Floor 1 · Living room                                ││
│  │ │ ... (similar layout)                                  ││
│  │ └──────────────────────────────────────────────────────┘│
│  │                                                          │
│  │ ┌──────────────────────────────────────────────────────┐│
│  │ │▌INFO · CIV · TIS-2546                                ││
│  │ │ Beam B3 spans 4.5m — consider intermediate support   ││
│  │ │ ...                                                   ││
│  │ └──────────────────────────────────────────────────────┘│
└──┴──────────────────────────────────────────────────────────┘
```

**Components used:**
- `<ValidationIssueCard>` (see COMPONENT_LIBRARY.md B.10)
- `<RuleFilterBar>`
- `<Button variant="primary">` (Re-run)

**State:**
- `useValidationQuery({ projectId })` — issues + last_run_at
- WebSocket: when validation completes, refresh list

**Key interactions:**
- "Jump to Canvas" → navigate `/canvas?focus=${object_id}`, canvas centers + selects
- "✨ Explain" → modal with AI explanation in plain Thai
- "✓ Mark resolved" → engineer-only; marks issue as acknowledged (doesn't fix root cause)
- "↻ Re-run validation" → triggers backend job, button shows loading

**Edge cases:**
- 0 issues → celebratory empty state ("All checks passed! 🎉")
- 100+ issues → paginate; expose "Critical only" filter prominently
- Validation in progress → button replaced with spinner + ETA

---

### 6.8 Document Center (`/projects/$id/documents`)

**Route:** `/projects/$id/documents`
**Audience:** Owner R+DL, Engineer R/W+DL, Contractor DL only (post-signoff)
**Layout:** Pattern C (1-column, max 1100px)

```
┌────────────────────────────────────────────────────────────┐
│ [TopBar tabs: Brief Canvas ▸Documents Engineer Review]    │
├──┬──────────────────────────────────────────────────────────┤
│Si│ Documents                  [Regenerate all] [Download .zip]│
│de│ Generated from current model · last sync 2 min ago        │
│ba│                                                          │
│r │ ARCHITECTURE                                             │
│  │ [PDF Floor plans] [DXF CAD] [XLSX Door sched] [XLSX BOQ]│
│  │                                                          │
│  │ ELECTRICAL                                               │
│  │ [XLSX Load sched] [PDF SLD] [XLSX BOQ] [LSP AutoLISP]   │
│  │                                                          │
│  │ SANITARY / PLUMBING                                      │
│  │ [PDF Pipe layout] [XLSX Fixture sched] [PDF Pump calc]  │
│  │                                                          │
│  │ CIVIL / STRUCTURAL                                       │
│  │ [PDF Structural calc] [XLSX Rebar] [XLSX Concrete BOQ] │
│  │                                                          │
│  │ PROJECT PACKAGE                                          │
│  │ [Owner package] [Engineer package] [Contractor package] │
│  │                                                          │
│  │ 17 documents · 13 live · 1 stale · 3 preliminary        │
│  │ All exports tagged: SCAFFOLD-RUN:proj-001:v3:run-009    │
└──┴──────────────────────────────────────────────────────────┘
```

**Components used:**
- `<DocumentCard>` (see COMPONENT_LIBRARY.md B.9)
- `<ProjectPackageCard>` (3 audience-specific bundles)
- `<Button variant="primary">` (Regenerate all)
- Footer audit tag bar

**State:**
- `useDocumentsQuery(projectId)` — list with status per doc
- Mutation: `regenerateAll()`, `regenerateOne(docId)`, `downloadZip()`

**Key interactions:**
- Click document card → preview in modal (PDF inline, XLSX as table preview)
- Click Download → record in audit log, deliver file
- Regenerate all → triggers backend, cards update via WS
- Project package → bundles relevant docs into one download

**Document statuses:**
- `live` — model unchanged since last generation (green dot)
- `stale` — model edited after last generation (amber triangle)
- `preliminary` — project LOD < 200 (purple)
- `generating` — currently being built (spinner)

**Edge cases:**
- Document generation fails → red dot, "Retry" button, error message in tooltip
- Engineer hasn't signed off → contractor sees download disabled with "Pending engineer review"
- Owner package contains some non-public docs → filter, don't include
- Audit tag must always be visible — it's the chain-of-custody proof

---

### 6.9 Audit Log (`/projects/$id/audit`)

**Route:** `/projects/$id/audit`
**Audience:** Owner R own, Engineer R all, Contractor R own
**Layout:** Pattern C (1-column)

```
┌────────────────────────────────────────────────────────────┐
│ [TopBar]                                                   │
├──┬──────────────────────────────────────────────────────────┤
│Si│ Audit log                              [Export CSV]      │
│de│                                                          │
│ba│ Filter: [All actions ▾] [All users ▾] [7 days ▾] [Search]│
│r │                                                          │
│  │ ┌──────────────────────────────────────────────────────┐│
│  │ │ 12 May 2026 14:30:42                                  ││
│  │ │ ENGINEER SIGNOFF · Architecture                       ││
│  │ │ นายสมศักดิ์ (PE 12345)                                ││
│  │ │ Reference: SIGNOFF-arch-2026-05-12-1430              ││
│  │ ├──────────────────────────────────────────────────────┤│
│  │ │ 12 May 2026 14:25:18                                  ││
│  │ │ DOCUMENT GENERATED · Floor plans v3.pdf              ││
│  │ │ System (auto)                                         ││
│  │ │ Tag: SCAFFOLD-RUN:proj-001:v3:run-009                ││
│  │ ├──────────────────────────────────────────────────────┤│
│  │ │ 12 May 2026 14:20:55                                  ││
│  │ │ PROPERTY EDITED · Wall W1.thickness                   ││
│  │ │ นายสมศักดิ์ (engineer)                                ││
│  │ │ Old: 100 mm · New: 120 mm                            ││
│  │ │ ↩ Revert                                              ││
│  │ └──────────────────────────────────────────────────────┘│
│  │ (more entries…)                                         │
└──┴──────────────────────────────────────────────────────────┘
```

**Components used:**
- `<AuditLogEntry>` (custom)
- `<RuleFilterBar>` (similar to validation)
- `<Button>` (Export CSV)

**State:**
- `useAuditQuery({ projectId, ...filters })` — paginated, infinite-scroll

**Key interactions:**
- Click "↩ Revert" → only on certain action types, requires confirmation
- Click reference tag → highlights related entries
- Export CSV → audit-log-only download, includes all visible entries

**Edge cases:**
- Audit log grows large → server pagination + cursor
- Sensitive actions (signoff) immutable — no revert option
- Filter by user shows only that user's actions (privacy)

---

## 7. State Management Strategy

### 7.1 Three Layers of State

```
┌─────────────────────────────────────────────────────┐
│ 1. SERVER STATE (TanStack Query)                    │
│    Project, model, validation, documents, catalog,  │
│    audit, user, presence                            │
│    → Cached, refetch-on-focus, stale-while-revalidate│
├─────────────────────────────────────────────────────┤
│ 2. CLIENT UI STATE (Zustand)                        │
│    Canvas viewport, selected tool, layer toggles,   │
│    selection set, modals open, density mode         │
│    → Persisted to localStorage where appropriate    │
├─────────────────────────────────────────────────────┤
│ 3. FORM STATE (react-hook-form)                     │
│    Brief draft, property edits in progress,         │
│    signup forms, project create wizard              │
│    → Local only, validated by zod                   │
└─────────────────────────────────────────────────────┘
```

### 7.2 TanStack Query Keys

Centralized key factory:

```typescript
// api/queryKeys.ts
export const projectKeys = {
  all: ['projects'] as const,
  lists: () => [...projectKeys.all, 'list'] as const,
  list: (filters: ProjectListFilters) => [...projectKeys.lists(), filters] as const,
  details: () => [...projectKeys.all, 'detail'] as const,
  detail: (id: string) => [...projectKeys.details(), id] as const,
  model: (id: string) => [...projectKeys.detail(id), 'model'] as const,
}

export const validationKeys = {
  all: ['validation'] as const,
  byProject: (projectId: string) => [...validationKeys.all, projectId] as const,
}

export const documentKeys = {
  all: ['documents'] as const,
  byProject: (projectId: string) => [...documentKeys.all, projectId] as const,
}

export const auditKeys = {
  all: ['audit'] as const,
  byProject: (projectId: string, filters: AuditFilters) =>
    [...auditKeys.all, projectId, filters] as const,
}

export const catalogKeys = {
  all: ['catalog'] as const,
  byCategory: (category: CatalogCategory) => [...catalogKeys.all, category] as const,
}
```

### 7.3 Zustand Stores

Each store is a slice; **don't put server data in Zustand**.

```
useCanvasStore     — viewport, tool, selection, layers, snap, grid
useCanvas3DStore   — camera, view mode, sun position
useSnapStore       — current snap candidate (for rendering indicator)
useBriefStore      — chat draft, isStreaming
useUiStore         — global modals open, toaster queue, density
```

### 7.4 Optimistic Updates Pattern

```typescript
// hooks/useObjectMutation.ts
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { projectKeys } from '@/api/queryKeys'
import { updateObject } from '@/api/objects'
import { toast } from 'sonner'

export function useObjectMutation(projectId: string) {
  const qc = useQueryClient()

  return useMutation({
    mutationFn: updateObject,

    onMutate: async (variables) => {
      // Cancel outgoing fetches
      await qc.cancelQueries({ queryKey: projectKeys.model(projectId) })

      // Snapshot previous
      const previous = qc.getQueryData(projectKeys.model(projectId))

      // Optimistic update
      qc.setQueryData(projectKeys.model(projectId), (old: any) => ({
        ...old,
        objects: { ...old.objects, [variables.id]: variables.changes },
      }))

      return { previous }
    },

    onError: (err, _variables, context) => {
      // Rollback
      qc.setQueryData(projectKeys.model(projectId), context?.previous)
      toast.error('แก้ไขไม่สำเร็จ', { description: err.message })
    },

    onSettled: () => {
      qc.invalidateQueries({ queryKey: projectKeys.model(projectId) })
    },
  })
}
```

### 7.5 Persistence

```typescript
// stores/canvasStore.ts (relevant section)
import { persist } from 'zustand/middleware'

export const useCanvasStore = create(
  persist(
    (set) => ({
      // ... state
    }),
    {
      name: 'scaffold-canvas',
      partialize: (state) => ({
        // ONLY persist these — NOT viewport (always start fresh)
        layers: state.layers,
        snapEnabled: state.snapEnabled,
        gridSize: state.gridSize,
      }),
    },
  ),
)
```

---

## 8. API Contract

### 8.1 Base Configuration

```
Base URL:     https://api.scaffold.app/v1     (production)
              https://api.staging.scaffold.app/v1 (staging)
              http://localhost:8000/v1         (local dev)

Auth:         Bearer token in Authorization header
              Token issued on /auth/login, refresh via /auth/refresh
              Token TTL: 1 hour (access), 30 days (refresh)

Content type: application/json (request + response)
              multipart/form-data (file upload)
              application/octet-stream (file download)

Response envelope:
  { "data": {...}, "meta": {...} }   on success
  { "error": { "code": "...", "message": "..." }, "meta": {...} } on error

Pagination:
  ?cursor=...&limit=50
  Returns next_cursor in meta when more available

CORS:         Allowed origins:
              https://scaffold.app
              https://*.scaffold.app
              http://localhost:5173 (dev only)
```

### 8.2 Authentication Endpoints

```
POST /auth/login
  Body: { email: string, password: string }
  200:  { data: { access_token, refresh_token, user: User } }
  401:  invalid credentials

POST /auth/refresh
  Body: { refresh_token: string }
  200:  { data: { access_token } }

POST /auth/logout
  204:  no content

POST /auth/signup
  Body: { email, password, name, role: 'owner'|'engineer' }
  201:  { data: { user, access_token, refresh_token } }
  400:  validation error

POST /auth/forgot-password
  Body: { email }
  204:  always (don't leak existence)

GET  /auth/me
  200:  { data: User }
```

### 8.3 Project Endpoints

```
GET  /projects?scope=mine|assigned|all&status=active|archived&cursor=&limit=
  200:  { data: Project[], meta: { next_cursor } }

POST /projects
  Body: { name, description, lot_size_sqm, occupants, ...starter_fields }
  201:  { data: Project }

GET  /projects/{id}
  200:  { data: Project }

PATCH /projects/{id}
  Body: Partial<Project>
  200:  { data: Project }

DELETE /projects/{id}
  204:  no content

GET  /projects/{id}/model
  200:  { data: BimModel }    # full object graph

POST /projects/{id}/regenerate-defaults
  Body: { fields_to_reset: string[] }
  200:  { data: { affected_objects: string[] } }
```

### 8.4 Object Endpoints

```
GET  /projects/{id}/objects/{object_id}
  200:  { data: BimObject }

PATCH /projects/{id}/objects/{object_id}
  Body: { property_path: string, new_value: any }
  200:  { data: BimObject }
  Side: WS broadcast `object.updated`

POST /projects/{id}/objects
  Body: { kind: 'wall'|'door'|..., type_code: string, geometry: ... }
  201:  { data: BimObject }

DELETE /projects/{id}/objects/{object_id}
  204:  no content
  Side: WS broadcast `object.deleted`

POST /projects/{id}/objects/{object_id}/move
  Body: { delta: { x, y } } or { absolute: { x, y } }
  200:  { data: BimObject }
```

### 8.5 AI Service Endpoints `[DRAFT]`

```
POST /ai/brief/message
  Body: { project_id: string, message: string, role: 'user' }
  200:  Server-Sent Events stream
        - event: token
          data: { token: string }
        - event: action
          data: { action: 'open_canvas'|'adjust_rooms'|... }
        - event: done
          data: { final_message: string }

POST /ai/brief/initial
  Body: { project_id: string, brief_text: string }
  200:  { data: { initial_model: BimModel, questions: string[] } }

POST /ai/explain-issue
  Body: { project_id: string, issue_id: string }
  200:  { data: { explanation_th: string, explanation_en: string } }
```

### 8.6 Catalog Endpoints

```
GET  /catalog/{category}
  Where category ∈ wall|door|window|lighting|outlet|pipe|switch
  200:  { data: TypeCatalogEntry[] }

GET  /catalog/{category}/{code}
  200:  { data: TypeCatalogEntry }

PATCH /catalog/{category}/{code}
  Engineer only. Updates type catalog entry.
  Body: Partial<TypeCatalogEntry>
  200:  { data: TypeCatalogEntry }
  Side: WS broadcast to all projects using this type
```

### 8.7 Validation Endpoints

```
GET  /projects/{id}/validation
  200:  { data: { issues: ValidationIssue[], last_run_at, rule_count } }

POST /projects/{id}/validation/run
  202:  { data: { job_id: string } }
  Side: WS broadcast `validation.completed` when done

POST /projects/{id}/validation/issues/{issue_id}/resolve
  Engineer only.
  204:  no content
```

### 8.8 Document Endpoints

```
GET  /projects/{id}/documents
  200:  { data: Document[] }

POST /projects/{id}/documents/{doc_type}/regenerate
  Where doc_type ∈ floor_plan|sld|boq|...
  202:  { data: { job_id: string } }
  Side: WS broadcast `document.generated` when done

GET  /projects/{id}/documents/{doc_id}/download
  200:  binary file with appropriate content-type
        Headers: Content-Disposition: attachment; filename="..."

POST /projects/{id}/documents/regenerate-all
  202:  { data: { job_ids: string[] } }

GET  /projects/{id}/packages/{audience}.zip
  Where audience ∈ owner|engineer|contractor
  200:  application/zip
```

### 8.9 Engineer Endpoints

```
GET  /projects/{id}/engineer/review
  Engineer/Admin only.
  200:  { data: { discipline_status, engineer_only_props, signoff_history } }

POST /projects/{id}/engineer/signoff
  Engineer only.
  Body: { disciplines: ('arch'|'elec'|'sani'|'civ')[], comment, license_number }
  201:  { data: { signoff_id, signed_pdf_url } }

POST /projects/{id}/engineer/revoke-signoff/{signoff_id}
  Engineer only, within 24h.
  204:  no content
```

### 8.10 Audit Endpoints

```
GET  /projects/{id}/audit?action_type=&user_id=&from=&to=&cursor=&limit=
  200:  { data: AuditEntry[], meta: { next_cursor } }

GET  /projects/{id}/audit/export?format=csv
  200:  text/csv
```

### 8.11 Type Definitions (TypeScript)

```typescript
// types/api.ts
export interface User {
  id: string
  email: string
  name: string
  role: 'owner' | 'engineer' | 'contractor' | 'admin'
  license_number?: string  // engineer only
  created_at: string
}

export interface Project {
  id: string
  name: string
  description: string | null
  owner_id: string
  spec_version: number
  lod_level: 100 | 200 | 300 | 350 | 400 | 500
  status: 'active' | 'archived'
  engineer_signed_off: boolean
  total_area_sqm: number
  budget_estimate_thb: number | null
  created_at: string
  updated_at: string
}

export interface BimObject {
  id: string
  kind: string
  type_code: string
  property_groups: Record<string, PropertyGroup>
  locked: boolean
}

export interface PropertyGroup {
  label: string
  properties: Array<{
    name: string
    label: string
    property: Property<any>
    unit?: string
    variant: 'text' | 'numeric' | 'boolean'
    editable: boolean
  }>
}

export interface ApiError {
  code: string
  message: string
  details?: Record<string, unknown>
}

export interface ApiEnvelope<T> {
  data: T
  meta?: {
    next_cursor?: string
    total?: number
  }
}
```

---

## 9. WebSocket Protocol

### 9.1 Connection

```
URL:  wss://api.scaffold.app/ws/projects/{project_id}
Auth: First message must be { type: 'auth', token: '...' }
      Server responds { type: 'auth.ok' } or closes with code 4001

Heartbeat:
  Client sends { type: 'ping' } every 30s
  Server responds { type: 'pong' }
  No pong in 90s → reconnect
```

### 9.2 Message Types (Server → Client)

```typescript
type ServerMessage =
  | { type: 'auth.ok' }
  | { type: 'pong' }
  | { type: 'object.updated'; object_id: string; changes: Partial<BimObject>; by: string }
  | { type: 'object.created'; object: BimObject; by: string }
  | { type: 'object.deleted'; object_id: string; by: string }
  | { type: 'validation.completed'; summary: string; new_issue_count: number }
  | { type: 'document.generated'; doc_type: string; doc_id: string }
  | { type: 'engineer.signed_off'; discipline: string; engineer_name: string; signoff_id: string }
  | { type: 'presence.heartbeat'; users: PresenceUser[] }
  | { type: 'cursor.moved'; user_id: string; cursor: { x: number; y: number } }
  | { type: 'comment.added'; comment: Comment }
  | { type: 'lod.changed'; new_lod: number }
  | { type: 'ai.token'; conversation_id: string; token: string }
  | { type: 'ai.done'; conversation_id: string; final_message: string }
```

### 9.3 Message Types (Client → Server)

```typescript
type ClientMessage =
  | { type: 'auth'; token: string }
  | { type: 'ping' }
  | { type: 'cursor.moved'; cursor: { x: number; y: number } }
  | { type: 'object.editing'; object_id: string }
  | { type: 'object.editing.stop'; object_id: string }
```

### 9.4 Reconnection Strategy

```typescript
// Pseudocode in useProjectWebSocket
let backoff = 1000  // start at 1s
const MAX_BACKOFF = 30000  // cap at 30s

ws.addEventListener('close', (event) => {
  if (event.code === 4001) return  // auth failure, don't retry
  setTimeout(() => connect(), backoff)
  backoff = Math.min(backoff * 1.5, MAX_BACKOFF)
})

ws.addEventListener('open', () => {
  backoff = 1000  // reset
})
```

### 9.5 Optimistic Update Reconciliation

When client receives `object.updated` with `by !== currentUser.id`, update cache.
When client receives `object.updated` with `by === currentUser.id`, **ignore** (already optimistic).

---

## 10. Authentication & Authorization

### 10.1 Token Lifecycle

```
1. Login → server returns access_token (1h) + refresh_token (30d)
2. Access token stored in memory + httpOnly cookie (refresh)
3. Every API call: Authorization: Bearer <access_token>
4. On 401 (expired):
   a. Call /auth/refresh with refresh_token cookie
   b. Get new access_token
   c. Retry original request once
   d. If refresh also 401 → redirect to /login
```

### 10.2 Frontend Implementation

```typescript
// api/client.ts
let accessToken: string | null = null

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${BASE_URL}${path}`
  const headers = new Headers(init?.headers)

  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)
  if (init?.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  let response = await fetch(url, { ...init, headers, credentials: 'include' })

  // Refresh + retry once on 401
  if (response.status === 401 && accessToken) {
    accessToken = await refreshAccessToken()
    if (!accessToken) {
      window.location.href = '/login'
      throw new Error('Session expired')
    }
    headers.set('Authorization', `Bearer ${accessToken}`)
    response = await fetch(url, { ...init, headers, credentials: 'include' })
  }

  if (!response.ok) {
    const err = await response.json().catch(() => ({ error: { message: response.statusText } }))
    throw new ApiError(err.error?.message ?? 'Request failed', response.status, err.error?.code)
  }

  const envelope = await response.json()
  return envelope.data as T
}
```

### 10.3 Route Guarding

TanStack Router with `beforeLoad`:

```typescript
// pages/_authenticated/route.tsx
export const Route = createFileRoute('/_authenticated')({
  beforeLoad: async ({ location }) => {
    const user = await getCurrentUser()
    if (!user) {
      throw redirect({
        to: '/login',
        search: { redirect: location.href },
      })
    }
  },
})

// pages/_authenticated/projects.$id/engineer.tsx
export const Route = createFileRoute('/_authenticated/projects/$id/engineer')({
  beforeLoad: async () => {
    const user = await getCurrentUser()
    if (user.role !== 'engineer' && user.role !== 'admin') {
      throw redirect({ to: '/projects' })
    }
  },
})
```

---

## 11. Routing & Navigation

### 11.1 Route Map

```
/                           → redirect to /projects (if auth) or /login
/login                       → public
/signup                      → public
/forgot-password             → public

/_authenticated/             → guard: must be logged in
  /projects                  → list
  /projects/new              → wizard modal (overlay)
  /projects/$id/             → defaults to /brief
    /brief                   → Brief Mode
    /canvas                  → Canvas 2D
    /canvas-3d               → Canvas 3D
    /schedule                → Schedule
    /schedule/$category      → tab deep-link
    /engineer                → guard: engineer/admin
    /validation              → Validation
    /documents               → Documents
    /audit                   → Audit
  /account                   → user settings
  /settings                  → app preferences
  /help                      → help center

/admin/                      → guard: admin only
  /users
  /projects (all)
  /catalog (system-wide)
```

### 11.2 Deep-Link Patterns

```
Canvas with object focused:
  /projects/abc/canvas?focus=wall_xyz

Canvas at specific viewport:
  /projects/abc/canvas?cx=1500&cy=2000&zoom=0.5

Schedule with filter:
  /projects/abc/schedule/doors?floor=1&disc=arch

Validation pre-filtered:
  /projects/abc/validation?severity=critical&disc=elec

Documents in modal preview:
  /projects/abc/documents?preview=floor_plan_v3
```

### 11.3 Navigation State

Persist in URL search params (don't pollute Zustand). Use TanStack Router's typed search:

```typescript
const Route = createFileRoute('/projects/$id/canvas')({
  validateSearch: (search) => z.object({
    focus: z.string().optional(),
    cx: z.coerce.number().optional(),
    cy: z.coerce.number().optional(),
    zoom: z.coerce.number().optional(),
  }).parse(search),
})
```

---

## 12. Error Handling Patterns

### 12.1 Error Hierarchy

```
1. Network error           → toast + retry, don't lose state
2. Auth error (401)        → silent refresh, then redirect on fail
3. Permission error (403)  → toast "Not allowed" + log
4. Validation error (422)  → inline field errors via react-hook-form
5. Server error (500)      → toast + Sentry log + offer reload
6. Business error (400)    → contextual UI message
```

### 12.2 Error Boundary

```tsx
// app/ErrorBoundary.tsx
import { Component, type ReactNode } from 'react'
import { Button } from '@/components/ui/Button'
import { IconAlertTriangle } from '@tabler/icons-react'

export class AppErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null }

  static getDerivedStateFromError(error: Error) {
    return { error }
  }

  componentDidCatch(error: Error, info: React.ErrorInfo) {
    console.error('AppErrorBoundary caught', error, info)
    // Sentry.captureException(error, { extra: info })
  }

  render() {
    if (this.state.error) {
      return (
        <div className="h-screen w-screen grid place-items-center bg-canvas">
          <div className="max-w-md text-center">
            <IconAlertTriangle size={48} className="text-status-unknown mx-auto mb-3" />
            <h1 className="text-xl font-semibold text-text-primary mb-2">เกิดข้อผิดพลาด</h1>
            <p className="text-sm text-text-secondary mb-4">
              Something unexpected happened. The team has been notified.
            </p>
            <code className="block text-2xs font-mono text-text-muted mb-4 p-2 bg-panel rounded">
              {this.state.error.message}
            </code>
            <Button onClick={() => location.reload()}>Reload page</Button>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}
```

### 12.3 Loading States

```
Page loading:    Skeleton matching final layout (NOT spinner)
Inline loading:  Subtle pulse on the specific element
Mutation:        Button shows loading, form remains responsive
Background:      StatusBar indicator (saving / syncing / etc.)
Long jobs:       Progress with ETA if backend provides it
```

### 12.4 Empty States

Each page has a meaningful empty state. Never show "No data" alone:

```
Project list: "Start your first design with one Thai sentence. [+ New project]"
Validation:   "All checks passed! 🎉" (with subtle confetti animation)
Documents:    "Documents are generated from your model. [Generate now]"
Audit:        "No changes yet. Edits will appear here."
Selection:    "Click an object on the canvas to inspect its properties."
```

### 12.5 Offline Behavior

```
Service Worker (Phase 2):
  Cache shell + static assets
  Show "You're offline" banner
  Queue mutations until reconnect

For Phase 1 (no PWA):
  Detect online/offline events
  Banner: "Connection lost. Editing disabled."
  TanStack Query pauses background refetches
  WS reconnect with backoff
```

---

## 13. Performance Strategy

### 13.1 Bundle Splitting

```typescript
// pages/projects.$id.canvas.tsx
import { lazy, Suspense } from 'react'

const CanvasViewport = lazy(() => import('@/components/canvas/CanvasViewport'))

export default function CanvasPage() {
  return (
    <Suspense fallback={<CanvasSkeleton />}>
      <CanvasViewport />
    </Suspense>
  )
}
```

Heavy chunks (lazy-load):
- Konva + react-konva (Canvas 2D)
- Three.js + R3F + drei (Canvas 3D)
- web-ifc WASM (3D IFC import)
- Chart.js / Recharts (Analytics)

### 13.2 Image Optimization

- Floor plan thumbnails: SVG (re-rendered, not raster)
- Avatars: WebP with PNG fallback
- Documents preview: PDF.js streaming
- Type catalog icons: SVG sprite

### 13.3 Render Optimization

```
Critical paths:
- Canvas Stage: use Konva's Layer.batchDraw()
- PropertyPanel re-render: memoize via useMemo + React.memo
- Schedule table: TanStack Table virtualization for >100 rows
- Audit log: virtualize via @tanstack/react-virtual

Anti-patterns to avoid:
❌ Inline lambdas in render that change every cycle
❌ Calling useStore selector without selector function (reads whole store)
❌ Large arrays in JSX without keys
❌ Effect dependencies that include objects (not memoized)
```

### 13.4 Caching Strategy

```
TanStack Query defaults:
  staleTime: 30s            (server data fresh for 30s)
  gcTime: 5 min             (kept in memory for 5 min)
  refetchOnWindowFocus: true
  refetchOnReconnect: true

Per-query overrides:
  Catalog: staleTime infinite (until invalidated by WS)
  User: staleTime 10 min
  Project list: staleTime 30s
  Model: stale while connected via WS, fresh on reconnect
```

### 13.5 Web Vitals Targets

```
LCP (Largest Contentful Paint):  < 2.5s
FID (First Input Delay):          < 100ms
CLS (Cumulative Layout Shift):    < 0.1
TTI (Time to Interactive):        < 3.0s on cable, < 6.0s on 3G
INP (Interaction to Next Paint):  < 200ms
```

---

## 14. Testing Strategy

### 14.1 Test Pyramid

```
           ┌──────────┐
           │   E2E    │  Playwright — 5-10 critical user journeys
           │  ~10     │
           └──────────┘
        ┌────────────────┐
        │   Component    │  Testing Library — every interactive component
        │      ~80       │
        └────────────────┘
   ┌──────────────────────────┐
   │       Unit / Logic       │  Vitest — formatters, snap engine,
   │         ~200             │  permission helpers, zod schemas
   └──────────────────────────┘
```

### 14.2 What to Test

**Always test:**
- Permission helpers (every role × every action)
- Format functions (Thai numbers, dates, dimensions)
- Snap engine (corner, midpoint, grid)
- API client (mock fetch, verify URLs + headers)
- Property\<T\> rendering (each status variant)
- Optimistic update rollback on error

**Component tests:**
- Each component in COMPONENT_LIBRARY has a test file
- Render variations (variants, states)
- User interactions (clicks, keyboard)
- Accessibility (keyboard nav, ARIA, focus)

**E2E (Playwright):**
- Login → create project → brief → first model
- Engineer reviews + signs off
- Owner downloads document package
- Multi-user collaboration (presence + WS)
- Permission errors (contractor tries to edit)

### 14.3 Storybook

Every component in COMPONENT_LIBRARY has a `.stories.tsx`:

```tsx
// PropertyField.stories.tsx
export default {
  title: 'Property/PropertyField',
  component: PropertyField,
}

export const Confirmed = {
  args: {
    label: 'Material',
    property: { value: 'W1 wall', status: 'confirmed', source: 'user', confidence: 1 },
    editable: true,
  },
}

export const Default = {
  args: {
    label: 'Thickness',
    property: { value: 100, status: 'default', source: 'system_default', confidence: 0.85 },
    unit: 'mm',
    variant: 'numeric',
  },
}

// ... one story per status × variant
```

### 14.4 Accessibility Testing

```
Automated: vitest + axe-core on every component
Manual:    keyboard-only navigation, screen reader (VoiceOver)
Standard:  WCAG 2.1 AA
```

---

## 15. Deployment & Build

### 15.1 Environments

```
Local:       localhost:5173 (Vite dev) → localhost:8000 (backend)
Staging:     staging.scaffold.app → api.staging.scaffold.app
Production:  app.scaffold.app → api.scaffold.app
```

### 15.2 Environment Variables

```bash
# .env.local (gitignored)
VITE_API_BASE=http://localhost:8000/v1
VITE_WS_BASE=ws://localhost:8000/ws
VITE_SENTRY_DSN=
VITE_GOOGLE_OAUTH_CLIENT_ID=
VITE_FEATURE_3D=true
VITE_FEATURE_IFC=false
```

### 15.3 Build Process

```bash
pnpm install
pnpm typecheck       # tsc --noEmit
pnpm lint            # eslint
pnpm test            # vitest
pnpm build           # vite build
pnpm preview         # vite preview (smoke test)

Output: dist/
  index.html
  assets/
    main-[hash].js
    main-[hash].css
    canvas-[hash].js  (lazy)
    three-[hash].js   (lazy)
    web-ifc-[hash].wasm (lazy)
```

### 15.4 Hosting

```
Frontend (SPA):    Cloudflare Pages or Vercel (static)
                   Custom 404 → index.html (for SPA routing)
                   Cache headers: 1y immutable for /assets/*
                   Cache headers: 0 for /index.html

Backend:           Cloud Run (Anthropic-managed) — separate handoff

CDN:               Cloudflare (default)
DNS:               Cloudflare
SSL:               Auto (Cloudflare/Vercel)
```

### 15.5 CI/CD

```yaml
# .github/workflows/ci.yml
on:
  push:
    branches: [main]
  pull_request:

jobs:
  ci:
    steps:
      - checkout
      - setup-node@v4 (node 20, pnpm 9)
      - pnpm install --frozen-lockfile
      - pnpm typecheck
      - pnpm lint
      - pnpm test
      - pnpm build
      - upload artifacts: dist/

  deploy-staging:
    if: branch == main
    needs: ci
    steps:
      - download artifacts
      - cloudflare pages deploy --project=scaffold-staging

  deploy-production:
    if: tag == v*
    needs: ci
    steps:
      - download artifacts
      - cloudflare pages deploy --project=scaffold-production
```

### 15.6 Monitoring

```
Sentry:           Frontend errors + perf
Google Analytics: User flow, drop-off (anonymized)
PostHog:          Feature flags, session replay (opt-in)
LogRocket:        (optional) — for engineer-tier debugging
Web Vitals:       Send to backend via /metrics endpoint
```

### 15.7 Feature Flags

```typescript
// lib/features.ts
export const features = {
  CANVAS_3D: import.meta.env.VITE_FEATURE_3D === 'true',
  IFC_IMPORT: import.meta.env.VITE_FEATURE_IFC === 'true',
  AI_BRIEF_STREAMING: true,  // built-in
  ENGINEER_BULK_SIGNOFF: false,  // Phase 2
  CONTRACTOR_PORTAL: false,  // Phase 2
}

// Usage
{features.CANVAS_3D && <Link to="/canvas-3d">3D View</Link>}
```

---

## 16. AI Agent Operating Manual

This section is **specifically for AI agents** (Claude, GPT, Gemini, Codex) tasked with implementing or modifying SCAFFOLD frontend code.

### 16.1 Before You Code, Confirm These 5 Facts

1. **The 5 Mental Models** (Section 2) are your foundation. If your code conflicts with any, your code is wrong.
2. **Property\<T\> wraps every BIM value.** Never display a raw value.
3. **Documents are views, not sources.** Editing PDFs is meaningless.
4. **Three audiences, one model.** Permissions live on the action, not on data forks.
5. **The Canvas is a window onto the model**, not the model. Editing means mutating typed objects.

### 16.2 Architecture Rules (Don't Break These)

```
✅ DO:
  - Use components from COMPONENT_LIBRARY.md when one exists
  - Use design tokens from DESIGN.md (no inline hex)
  - Call API via TanStack Query hooks, not raw fetch
  - Put new server data in TanStack Query, new UI state in Zustand
  - Add tests for new logic
  - Add Storybook stories for new components
  - Type everything (no any, no implicit any)
  - Use the cn() helper for className merging
  - Lazy-load heavy chunks (3D, charts)

❌ DON'T:
  - Create new color values not in DESIGN.md Section 2
  - Use Material-UI / Chakra / styled-components
  - Use Redux Toolkit (we use Zustand + TanStack Query)
  - Import from api/ in components/ directly (use hooks)
  - Block the main thread (canvas math, large parsing → web worker)
  - Mix English and Thai font fallbacks incorrectly (use lang="th")
  - Show numbers without JetBrains Mono
  - Show numbers without units
  - Show data without Property<T> status
  - Hard-code role checks (use usePermissions())
  - Skip optimistic updates on edits (UX feels broken without)
  - Forget WebSocket reconciliation (your edit + server echo = double-apply)
  - Use border-radius >= 12px outside of pills
  - Use font-weight < 400
```

### 16.3 Common Tasks Recipes

#### Recipe: Add a new editable property to a BIM object

```
1. Update backend type to include Property<T> wrapper
2. Update types/bim.ts to include the new property
3. Add to PropertyPanel via property_groups (returned by API)
4. Verify status icon renders (it's automatic via PropertyField)
5. Add inline edit handler if engineer-editable
6. Test: render + edit + WS reconciliation
```

#### Recipe: Add a new page

```
1. Create file at pages/_authenticated/projects.$id.NAME.tsx
2. Define Route with beforeLoad (auth + role guard)
3. Add to TopBar NAV_TABS in components/shell/TopBar.tsx
4. Add to permission matrix in usePermissions()
5. Build page using <PageLayout>, components from COMPONENT_LIBRARY
6. Add route to deep-link table in this doc
7. Add E2E test for the page
```

#### Recipe: Add a new validation rule

```
Backend:
1. Add rule to /backend/validation/rules/
2. Re-deploy

Frontend:
- Nothing needed unless rule needs custom UI
- ValidationIssueCard handles all rules generically
- If standard reference link needed, expose standard_ref in ValidationIssue type
```

#### Recipe: Add a new document type

```
1. Backend implements generation pipeline
2. Frontend: register in DocumentCard's FORMAT_COLOR map
3. Add to /api/documents endpoint contract
4. Document Center auto-discovers via useDocumentsQuery
5. Update audit tag generation if needed
```

### 16.4 Visual Token Quick Reference

(For full reference, see DESIGN.md Section 2)

```
Most-used tokens:
  bg-canvas    #0F172A
  bg-panel     #1E293B
  border       #334155
  text-primary #F8FAFC
  text-muted   #64748B
  accent       #F59E0B   (use scarcely)

Most-used components:
  <PropertyField>   for any data display
  <Badge>           for inline status
  <Button>          for actions
  <Card>            for grouping
  <Tooltip>         for explanations

Most-used hooks:
  useProjectModel()    server data
  useObjectMutation()  optimistic edits
  usePermissions()     role checks
  useCanvasStore()     UI state
```

### 16.5 If You're Unsure

1. **Search COMPONENT_LIBRARY.md** for the closest existing component
2. **Search DESIGN.md** for the closest existing token
3. **Re-read the relevant Mental Model** in Section 2 of this doc
4. **Check the Permission Matrix** in Section 3
5. **Don't create new tokens or patterns** — propose and discuss

If a request seems to violate a Mental Model or permission rule, **ask before implementing**. Most contradictions are misunderstandings, not legitimate exceptions.

### 16.6 Forbidden Inventions

Without explicit instruction, AI agents must NOT introduce:

- ❌ New colors outside DESIGN.md Section 2
- ❌ New fonts outside Inter / JetBrains Mono / Sarabun
- ❌ New global state stores
- ❌ New top-level routes outside the route map
- ❌ New API endpoints (these go in backend handoff)
- ❌ New permission roles
- ❌ New mental models (re-read Section 2 first)
- ❌ Light theme variants (Phase 2)
- ❌ Mobile-specific gestures beyond what TouchEvent supports
- ❌ External integrations (Notion, Slack, Stripe...) without spec

If you genuinely need one of these, **stop and confirm with the user**.

### 16.7 Honest Disclosure Pattern

When implementing something where backend behavior is unspecified:

```typescript
// TODO(Phase 1): Backend API not yet finalized.
// This implementation assumes:
//   - Endpoint POST /api/foo accepts { bar: string }
//   - Returns { id: string }
// Verify against backend handoff before merging.
```

Don't silently make assumptions. Document them.

---

## Versioning & Updates

```
v1.0  (2026-05)  Initial release
                 - 9 page specifications
                 - 16 sections
                 - Production-ready architecture
                 - Reference: SCAFFOLD_DESIGN.md v1.0 + SCAFFOLD_COMPONENT_LIBRARY.md v1.0
                 - Backend reference: SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md + APPENDIX_v2_1.md

Pending for v1.1:
  - AI service spec finalization (Section 8.5 currently DRAFT)
  - Auth/license verification spec
  - PWA / offline mode (Phase 2)
  - Mobile app handoff (Phase 2)
```

End of `SCAFFOLD_FRONTEND_HANDOFF.md`.

Companion documents:
- `SCAFFOLD_DESIGN.md` — visual design system
- `SCAFFOLD_COMPONENT_LIBRARY.md` — component implementations
- `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` — backend architecture (separate)
- `SCAFFOLD_BIM_NATIVE_APPENDIX_v2_1.md` — operational backend details
