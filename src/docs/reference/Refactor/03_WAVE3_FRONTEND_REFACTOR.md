# Wave 3 — Frontend Refactor (Decompose Fat Files, Scope Styles)

**Document:** `03_WAVE3_FRONTEND_REFACTOR.md`
**Status:** READY FOR IMPLEMENTATION
**Priority:** P2 (Code Health)
**Estimated Effort:** 3-4 days
**Owner:** TBD (single agent; CAN run parallel with Wave 2)
**Depends on:** Wave 1 (Auth Guard) — must be merged first
**Does NOT block:** Wave 4 (but Wave 4 will run integration tests against this)

**MANDATORY CURRENT-CODE OVERLAY:** Read
`2026-05-19_REFACTOR_CODE_WIRING_CORRECTIONS.md` before implementing. Use it
for exact frontend routing/import/API rules: `apiRequest` paths must not include
`/api/v1`, `DocumentsPage` must preserve named/default exports, and flat routes
must not silently choose `projects.items[0]`.

---

## Table of Contents

```
0. Pre-Flight
1. Problem Statement
2. Solution Architecture
3. Split BriefChat.tsx (865 LOC → 6 modules)
4. Split DocumentsPage.tsx (606 LOC → 5 modules)
5. Migrate Global CSS to Scoped Styles
6. Deprecate Silent Flat-Route Fallback
7. i18n Cleanup (deferred policy)
8. Tests (must preserve Phase 11B coverage)
9. Acceptance Criteria
10. Rollback Plan
11. Common Pitfalls
```

---

## 0. Pre-Flight

```
1. Confirm Wave 1 is merged on main
2. Pull latest; baseline tests pass:
   - cd src/frontend
   - npm install
   - npm run type-check
   - npm run lint
   - npm run test       (16 tests from Phase 11B)
   - npm run build
3. Read 00_REFACTOR_MASTER_PLAN.md §5.4
3a. Read 2026-05-19_REFACTOR_CODE_WIRING_CORRECTIONS.md for current frontend
    imports, service signatures, and project-route rules
4. Open BriefChat.tsx and DocumentsPage.tsx side by side; verify LOC matches:
   - wc -l src/frontend/src/components/BriefMode/BriefChat.tsx       (~865)
   - wc -l src/frontend/src/components/DocumentsPage.tsx             (~606)
5. Make a tracking branch from main
```

---

## 1. Problem Statement

### 1.1 Three Linked Code-Health Issues

```
Issue 1: BriefChat.tsx is 865 LOC and mixes 7 concerns
   - API calls (fetch + React Query)
   - Recursive mapping parser (nested → flat view-model)
   - Property grouping logic (Program/Site/Budget/Catalog/etc.)
   - Chat state machine (user/assistant/typing)
   - Chat bubble rendering
   - Mini floor plan preview
   - Live stats panel

Why it happened (corrective context):
   Phase 11B had to ship a real chat fast. Co-locating shipped on time.

Why it's a problem now:
   - One file = one PR-review touchpoint = nobody can review carefully
   - Hot-reload slow (865 LOC TSX re-parse on every keystroke during dev)
   - Test isolation impossible (test the parser → still loads the chat UI)
   - Reuse impossible (BriefPreviewPanel can't be used outside Brief)

Issue 2: DocumentsPage.tsx is 606 LOC with 6 concerns
   - Static document catalog (17 doc definitions)
   - React Query hooks (export list, generate, download)
   - Preview modal (PDF iframe, XLSX table, DXF text)
   - XLSX parser (lazy import read-excel-file)
   - Blob download helper
   - Package action buttons

Same root cause as Issue 1.

Issue 3: Global styles.css has been patched with page-specific selectors
   - .brief-chat-bubble, .brief-mapping-card, .brief-mini-plan, ...
   - .documents-card, .documents-status-pill, .documents-preview-modal, ...
   - These selectors are GLOBAL — they apply on any page
   - Risk: future page accidentally uses same class name → style collision

Why it happened:
   Phase 11B couldn't introduce CSS modules in one shot.
   Patches got crammed into one big stylesheet.

Issue 4: Flat routes silently fall back to projects.items[0]
   - /brief without project ID → picks first project user owns
   - User has 5 projects; they thought they were in Project A
   - But Brief shows the wrong project — they edit the wrong data
```

### 1.2 Impact

```
Severity:  MEDIUM (code health, no functional bug after Wave 1+2)
Class:     Maintainability + reviewability + confusing UX (silent project pick)
Trust:     Engineer who reviews PRs trusts smaller diffs more
Speed:     Refactor unblocks future feature work in Brief/Documents
```

### 1.3 Non-Goals

```
✗ NO visual changes (UX must look identical post-refactor)
✗ NO new features
✗ NO test rewrites (preserve Phase 11B tests exactly)
✗ NO API client changes (already clean)
✗ NO bundle-size optimization beyond what split naturally provides
```

---

## 2. Solution Architecture

### 2.1 Three Coordinated Changes

```
Change 1: Split BriefChat into 6 modules
   - 1 orchestration shell (<200 LOC)
   - 1 hook (state + API)
   - 1 pure adapter (parsing)
   - 4 pure components (Composer, PreviewPanel, MiniFloorPlan, LiveStatsPanel)

Change 2: Split DocumentsPage into 5 modules
   - 1 orchestration shell (<200 LOC)
   - 1 static catalog (data)
   - 1 hook (queries)
   - 2 components (PreviewModal, PackageActions)
   - 1 lazy loader (XlsxPreviewLoader)

Change 3: Scope styles
   - Brief-specific selectors → BriefMode/styles.module.css
   - Documents-specific selectors → DocumentsPage/styles.module.css
   - Global styles.css = shell + tokens only

Change 4: Explicit project picker on flat routes
   - /brief, /canvas, /documents → ProjectPickerPage
   - User selects project → redirected to canonical /projects/:id/brief
```

### 2.2 Decomposition Principles

```
One file = one responsibility:
- A hook is for STATE + ASYNC. No rendering. No business rules.
- An adapter is PURE FUNCTIONS. No state, no React, no async.
- A component is for RENDERING. Receives data via props.
- A page is ORCHESTRATION. Connects hooks → adapters → components.

File size targets:
- Hooks:        50-150 LOC
- Adapters:     50-200 LOC
- Components:   100-250 LOC
- Pages:        < 200 LOC

If a file exceeds the target, split it.
```

### 2.3 What MUST Not Change

```
1. DOM structure (so existing tests pass without mods)
2. CSS class names visible in DOM (so styles still apply)
3. Test imports (e.g., import { BriefChat } from "./BriefChat" still works)
4. Public API of components (props, callbacks)
5. Network requests (same URLs, same methods, same payloads)
```

---

## 3. Split BriefChat.tsx

### 3.1 Target Structure

```
src/frontend/src/components/BriefMode/
├── BriefChat.tsx                    ← orchestration shell (~150 LOC, was 865)
├── BriefChat.test.tsx               ← UNCHANGED (Phase 11B test)
├── BriefDynamicPreview.test.tsx     ← UNCHANGED
├── ChatBubble.tsx                   ← UNCHANGED (Phase 11B component)
├── PropertyBadge.tsx                ← UNCHANGED
├── PropertyPanel.tsx                ← UNCHANGED
├── types.ts                         ← UNCHANGED (may add types if needed)
├── styles.module.css                ← NEW — Brief-only scoped styles
│
├── useBriefConversation.ts          ← NEW — hook
├── briefMappingAdapter.ts           ← NEW — pure functions
├── BriefComposer.tsx                ← NEW — text input + send
├── BriefPreviewPanel.tsx            ← NEW — preview container
├── MiniFloorPlan.tsx                ← NEW — SVG preview
└── LiveStatsPanel.tsx               ← NEW — count + LOD + stats
```

### 3.2 New File: `useBriefConversation.ts`

Pattern: hook that owns state + async.

**EXTRACTED FROM BriefChat.tsx**:

```typescript
/**
 * Hook owning the Brief conversation state + API calls.
 *
 * Returns:
 *   - messages: chat history
 *   - sendMessage: function to submit a new user turn
 *   - isSending: loading state
 *   - lastMapping: most recent brief mapping run from server
 *   - error: API error if any
 *
 * No rendering. No business rules. Pure state machine + I/O.
 */
import { useState, useCallback } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { submitBriefTurn, fetchBriefHistory } from "../../services/scaffoldApi";

import type { ChatMessage, BriefMappingRun, BriefResponse } from "./types";


export interface UseBriefConversationOptions {
  projectId: string;
}

export interface UseBriefConversationResult {
  messages: ChatMessage[];
  sendMessage: (text: string) => Promise<void>;
  isSending: boolean;
  lastMapping: BriefMappingRun | null;
  error: Error | null;
  refetchHistory: () => void;
}

export function useBriefConversation(
  options: UseBriefConversationOptions
): UseBriefConversationResult {
  const { projectId } = options;
  const queryClient = useQueryClient();

  // 1. History query
  const historyQuery = useQuery({
    queryKey: ["brief", "history", projectId],
    queryFn: () => fetchBriefHistory(projectId),
    enabled: !!projectId,
  });

  // 2. Optimistic message state (so user sees their turn instantly)
  const [optimisticMessages, setOptimisticMessages] = useState<ChatMessage[]>([]);

  // 3. Send mutation
  const sendMutation = useMutation({
    mutationFn: (text: string) => submitBriefTurn(projectId, { message: text }),
    onSuccess: (response: BriefResponse) => {
      // Drop optimistic; rely on history refetch
      setOptimisticMessages([]);
      queryClient.invalidateQueries({ queryKey: ["brief", "history", projectId] });
      // Also invalidate canvas if materialization happened
      if (response.materialization) {
        queryClient.invalidateQueries({ queryKey: ["canvas", projectId] });
      }
    },
    onError: () => {
      // Roll back optimistic message
      setOptimisticMessages([]);
    },
  });

  const sendMessage = useCallback(
    async (text: string) => {
      // Optimistic: append user message immediately
      setOptimisticMessages((prev) => [
        ...prev,
        {
          id: `optimistic-${Date.now()}`,
          role: "user",
          content: text,
          createdAt: new Date().toISOString(),
        },
      ]);
      await sendMutation.mutateAsync(text);
    },
    [sendMutation]
  );

  // Merge server history + optimistic; server is source of truth
  const messages = [
    ...(historyQuery.data?.messages ?? []),
    ...optimisticMessages,
  ];

  const lastMapping = historyQuery.data?.lastMappingRun ?? null;

  return {
    messages,
    sendMessage,
    isSending: sendMutation.isPending,
    lastMapping,
    error: (sendMutation.error as Error) ?? (historyQuery.error as Error) ?? null,
    refetchHistory: historyQuery.refetch,
  };
}
```

### 3.3 New File: `briefMappingAdapter.ts`

Pattern: pure functions, no React, no state, no async.

```typescript
/**
 * Pure adapter — converts server's nested BriefMappingRun shape
 * to the grouped view-model that PropertyPanel/MiniFloorPlan/etc consume.
 *
 * No React. No state. No async. Easily testable in isolation.
 *
 * Single source of truth for "how do we group fields for display".
 */
import type {
  BriefMappingRun,
  GroupedBriefProperties,
  PropertyGroup,
  DisplayProperty,
} from "./types";


/**
 * Property groups in display order. Each group has a label and a set
 * of nested paths that belong to it.
 */
const PROPERTY_GROUPS: PropertyGroup[] = [
  {
    key: "program",
    label_en: "Program",
    label_th: "ความต้องการ",
    paths: [
      "program.floor_count",
      "program.bedroom_count",
      "program.bathroom_count",
      "program.occupant_count",
      "program.car_count",
      "program.has_solar",
      "program.has_ev",
    ],
  },
  {
    key: "site",
    label_en: "Site",
    label_th: "ที่ตั้ง",
    paths: [
      "site.land_area_sqw",
      "site.front_orientation",
      "site.front_setback_m",
      "site.back_setback_m",
      "site.side_setback_m",
    ],
  },
  {
    key: "budget",
    label_en: "Budget",
    label_th: "งบประมาณ",
    paths: [
      "budget.total_thb",
      "budget.per_sqm_thb",
    ],
  },
  {
    key: "catalog",
    label_en: "Catalog",
    label_th: "วัสดุ",
    paths: [
      "catalog.structure_type",
      "catalog.roof_type",
      "catalog.wall_type",
    ],
  },
  {
    key: "engineer_defaults",
    label_en: "Engineer Defaults",
    label_th: "ค่าวิศวกร",
    paths: [
      "engineer.demand_factor",
      "engineer.ground_system",
    ],
  },
];


/**
 * Walk a nested object by dotted path. Returns the leaf or undefined.
 */
function _walkPath(obj: unknown, path: string): unknown {
  return path.split(".").reduce<unknown>((node, key) => {
    if (node == null || typeof node !== "object") return undefined;
    return (node as Record<string, unknown>)[key];
  }, obj);
}


/**
 * Extract a DisplayProperty from a nested mapping leaf.
 * Returns null if path doesn't resolve to a {value, source, confidence, ...} leaf.
 */
function _extractProperty(
  mapping: BriefMappingRun,
  path: string
): DisplayProperty | null {
  const leaf = _walkPath(mapping.spec_json, path);
  if (!leaf || typeof leaf !== "object" || !("value" in leaf)) return null;

  const obj = leaf as Record<string, unknown>;
  return {
    path,
    value: obj.value,
    source: (obj.source as string) ?? "unknown",
    confidence: typeof obj.confidence === "number" ? obj.confidence : 0,
    sourceRef: (obj.source_ref as string) ?? null,
    standardRef: (obj.standard_ref as string) ?? null,
    isAssumption: obj.source === "system_default",
  };
}


/**
 * Group a mapping run's nested spec into ordered display groups.
 * Fields not matched by any path go into 'unresolved'.
 */
export function groupBriefProperties(
  mapping: BriefMappingRun | null
): GroupedBriefProperties {
  if (!mapping) {
    return {
      groups: PROPERTY_GROUPS.map((g) => ({ ...g, properties: [] })),
      unresolved: [],
      assumptions: [],
    };
  }

  const matchedPaths = new Set<string>();
  const groups = PROPERTY_GROUPS.map((g) => {
    const props: DisplayProperty[] = [];
    for (const path of g.paths) {
      const p = _extractProperty(mapping, path);
      if (p) {
        props.push(p);
        matchedPaths.add(path);
      }
    }
    return { ...g, properties: props };
  });

  // Unresolved = fields that are in spec but no group claimed them
  const unresolved: DisplayProperty[] = [];
  // (Walk the full spec_json; collect any leaf that has .value but no group claimed it.)
  _collectUnresolved(mapping.spec_json, "", matchedPaths, unresolved);

  // Assumptions = any property where is_assumption is true
  const assumptions: DisplayProperty[] = groups.flatMap((g) =>
    g.properties.filter((p) => p.isAssumption)
  );

  return { groups, unresolved, assumptions };
}


function _collectUnresolved(
  node: unknown,
  prefix: string,
  matched: Set<string>,
  out: DisplayProperty[]
): void {
  if (!node || typeof node !== "object") return;
  const obj = node as Record<string, unknown>;
  if ("value" in obj) {
    // Leaf — check if matched
    if (!matched.has(prefix)) {
      out.push({
        path: prefix,
        value: obj.value,
        source: (obj.source as string) ?? "unknown",
        confidence: typeof obj.confidence === "number" ? obj.confidence : 0,
        sourceRef: null,
        standardRef: null,
        isAssumption: obj.source === "system_default",
      });
    }
    return;
  }
  // Recurse
  for (const [key, val] of Object.entries(obj)) {
    const childPrefix = prefix ? `${prefix}.${key}` : key;
    _collectUnresolved(val, childPrefix, matched, out);
  }
}
```

### 3.4 New File: `BriefComposer.tsx`

Pattern: pure component, props-only API.

```typescript
/**
 * BriefComposer — the text input + send button.
 * Pure component. Owns its own draft state via useState only.
 */
import { useState, useCallback, KeyboardEvent } from "react";
import styles from "./styles.module.css";


export interface BriefComposerProps {
  onSend: (text: string) => void;
  isSending: boolean;
  placeholder?: string;
  disabled?: boolean;
}


export function BriefComposer(props: BriefComposerProps) {
  const { onSend, isSending, placeholder, disabled } = props;
  const [draft, setDraft] = useState("");

  const trimmed = draft.trim();
  const canSend = trimmed.length > 0 && !isSending && !disabled;

  const handleSend = useCallback(() => {
    if (!canSend) return;
    onSend(trimmed);
    setDraft("");
  }, [canSend, trimmed, onSend]);

  const handleKeyDown = useCallback(
    (e: KeyboardEvent<HTMLTextAreaElement>) => {
      // Enter sends; Shift+Enter inserts newline
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        handleSend();
      }
    },
    [handleSend]
  );

  return (
    <div className={styles.composer}>
      <textarea
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={handleKeyDown}
        placeholder={placeholder ?? "พิมพ์คำสั่งสำหรับ Brief..."}
        disabled={disabled}
        className={styles.composerInput}
        rows={3}
      />
      <button
        type="button"
        onClick={handleSend}
        disabled={!canSend}
        className={styles.composerSend}
      >
        {isSending ? "กำลังส่ง..." : "ส่ง"}
      </button>
    </div>
  );
}
```

### 3.5 New File: `BriefPreviewPanel.tsx`

```typescript
/**
 * BriefPreviewPanel — container for MiniFloorPlan + LiveStatsPanel.
 * Pure component.
 */
import { MiniFloorPlan } from "./MiniFloorPlan";
import { LiveStatsPanel } from "./LiveStatsPanel";
import { PropertyPanel } from "./PropertyPanel";
import styles from "./styles.module.css";

import type { GroupedBriefProperties, BriefMappingRun } from "./types";


export interface BriefPreviewPanelProps {
  mapping: BriefMappingRun | null;
  grouped: GroupedBriefProperties;
}


export function BriefPreviewPanel(props: BriefPreviewPanelProps) {
  const { mapping, grouped } = props;

  if (!mapping) {
    return (
      <div className={styles.previewEmpty}>
        <p>เริ่มต้น Brief เพื่อดู preview</p>
      </div>
    );
  }

  return (
    <div className={styles.previewPanel}>
      <MiniFloorPlan mapping={mapping} />
      <LiveStatsPanel grouped={grouped} />
      <PropertyPanel grouped={grouped} />
    </div>
  );
}
```

### 3.6 New File: `MiniFloorPlan.tsx`

(Extract the SVG rendering from BriefChat.tsx — keep DOM/SVG output byte-identical so tests pass.)

```typescript
/**
 * MiniFloorPlan — SVG preview of materialized floors/rooms.
 * Reads from mapping.materialization if present; falls back to spec-based estimate.
 */
import type { BriefMappingRun } from "./types";
import styles from "./styles.module.css";


export interface MiniFloorPlanProps {
  mapping: BriefMappingRun;
}


export function MiniFloorPlan({ mapping }: MiniFloorPlanProps) {
  const materialization = mapping.materialization;
  const floors = materialization?.floors ?? [];

  if (floors.length === 0) {
    return (
      <div className={styles.miniPlanEmpty}>
        <p>Floors not materialized yet</p>
      </div>
    );
  }

  return (
    <svg viewBox="0 0 400 300" className={styles.miniPlan}>
      {floors.map((floor, idx) => (
        <g key={floor.id} transform={`translate(0, ${idx * 100})`}>
          <rect
            x="20"
            y="20"
            width="360"
            height="80"
            fill="var(--surface-secondary)"
            stroke="var(--border)"
          />
          <text x="30" y="40" className={styles.miniPlanLabel}>
            Floor {floor.level}
          </text>
          {/* Render rooms inline */}
          {(floor.rooms ?? []).map((room, ridx) => (
            <text
              key={room.id}
              x={40 + ridx * 60}
              y={70}
              className={styles.miniPlanRoom}
            >
              {room.name_th ?? room.name}
            </text>
          ))}
        </g>
      ))}
    </svg>
  );
}
```

### 3.7 New File: `LiveStatsPanel.tsx`

```typescript
/**
 * LiveStatsPanel — count of mapped fields + LOD readiness.
 */
import type { GroupedBriefProperties } from "./types";
import styles from "./styles.module.css";


export interface LiveStatsPanelProps {
  grouped: GroupedBriefProperties;
}


export function LiveStatsPanel({ grouped }: LiveStatsPanelProps) {
  const totalMapped = grouped.groups.reduce((sum, g) => sum + g.properties.length, 0);
  const assumptionCount = grouped.assumptions.length;
  const unresolvedCount = grouped.unresolved.length;

  // Simplistic LOD estimate (refine if needed)
  let lod = 100;
  if (totalMapped >= 10) lod = 200;
  if (totalMapped >= 15 && assumptionCount < 3) lod = 300;

  return (
    <div className={styles.stats}>
      <div className={styles.statItem}>
        <span className={styles.statLabel}>Mapped fields</span>
        <span className={styles.statValue}>{totalMapped}</span>
      </div>
      <div className={styles.statItem}>
        <span className={styles.statLabel}>Assumptions</span>
        <span className={styles.statValue}>{assumptionCount}</span>
      </div>
      <div className={styles.statItem}>
        <span className={styles.statLabel}>Unresolved</span>
        <span className={styles.statValue}>{unresolvedCount}</span>
      </div>
      <div className={styles.statItem}>
        <span className={styles.statLabel}>LOD</span>
        <span className={styles.statValue}>{lod}</span>
      </div>
    </div>
  );
}
```

### 3.8 Modified `BriefChat.tsx` — Now Just an Orchestration Shell

**BEFORE** (865 LOC summary — too long to show; structure was):

```typescript
// BriefChat.tsx (865 LOC) — all inline
export function BriefChat({ projectId }) {
  // 200 LOC of React Query + state hooks
  const [draft, setDraft] = useState("");
  const [messages, setMessages] = useState([]);
  const queryClient = useQueryClient();
  const sendMutation = useMutation(...);
  // ...

  // 150 LOC of parsing/grouping logic
  function parseMapping(mapping) {
    function walk(node, prefix) { ... }
    // ...
    return groups;
  }

  // 100 LOC of SVG mini floor plan
  function renderMiniPlan() { ... }

  // 100 LOC of stats calculations
  function calculateLOD() { ... }

  // 300 LOC of inline JSX
  return (
    <div>
      {/* chat bubbles */}
      {/* composer */}
      {/* preview */}
      {/* stats */}
      {/* property panel */}
    </div>
  );
}
```

**AFTER** (~150 LOC):

```typescript
/**
 * BriefChat — orchestration shell.
 *
 * Composes:
 *   - useBriefConversation     (state + API)
 *   - groupBriefProperties     (pure parsing)
 *   - ChatBubble * N           (existing)
 *   - BriefComposer            (input)
 *   - BriefPreviewPanel        (preview + stats + props)
 */
import { useMemo } from "react";
import { ChatBubble } from "./ChatBubble";
import { BriefComposer } from "./BriefComposer";
import { BriefPreviewPanel } from "./BriefPreviewPanel";
import { useBriefConversation } from "./useBriefConversation";
import { groupBriefProperties } from "./briefMappingAdapter";
import styles from "./styles.module.css";


export interface BriefChatProps {
  projectId: string;
}


export function BriefChat({ projectId }: BriefChatProps) {
  const conv = useBriefConversation({ projectId });

  // Pure derivation — memoize because grouping is non-trivial
  const grouped = useMemo(
    () => groupBriefProperties(conv.lastMapping),
    [conv.lastMapping]
  );

  return (
    <div className={styles.briefChat} data-testid="brief-chat">
      <section className={styles.chatArea} aria-label="Brief conversation">
        {conv.messages.map((msg) => (
          <ChatBubble key={msg.id} message={msg} />
        ))}
        {conv.error && (
          <div className={styles.error} role="alert">
            {conv.error.message}
          </div>
        )}
      </section>

      <BriefComposer
        onSend={conv.sendMessage}
        isSending={conv.isSending}
        disabled={!projectId}
      />

      <aside className={styles.previewArea} aria-label="Brief preview">
        <BriefPreviewPanel
          mapping={conv.lastMapping}
          grouped={grouped}
        />
      </aside>
    </div>
  );
}
```

### 3.9 Pattern Summary

```
Pattern: Orchestration shell + dedicated modules

Why this works:
- Each file does one thing; review is easy
- Unit-test the adapter in isolation (no React needed)
- Unit-test the hook with @testing-library/react-hooks
- Visual-test components individually
- Hot reload affects only the file you edited

Anti-pattern (what we are fixing):
- 865 LOC of mixed concerns
- Every keystroke re-parses the whole file
- Test setup loads everything even to test the parser
- Adding a new feature requires reading 800 LOC first
```

---

## 4. Split DocumentsPage.tsx

### 4.1 Target Structure

```
src/frontend/src/components/DocumentsPage/
├── index.tsx                        ← orchestration shell (~180 LOC, was 606)
├── DocumentsPage.test.tsx           ← UNCHANGED (Phase 11B test)
├── styles.module.css                ← NEW — scoped styles
│
├── documentDefinitions.ts           ← NEW — static catalog (17 docs)
├── useDocumentExports.ts            ← NEW — React Query hook
├── DocumentPreviewModal.tsx         ← NEW — PDF/XLSX/DXF preview
├── XlsxPreviewLoader.tsx            ← NEW — lazy import read-excel-file
└── PackageActions.tsx               ← NEW — ZIP download buttons
```

Note: `DocumentsPage.tsx` is renamed to `DocumentsPage/index.tsx` so imports remain `DocumentsPage`.

### 4.2 New File: `documentDefinitions.ts`

Pattern: static data, no React.

```typescript
/**
 * Static catalog of documents SCAFFOLD generates.
 * 17 documents across architecture, electrical, sanitary, civil, cross-cutting.
 *
 * Pure data. Imported by DocumentsPage; no logic, no rendering.
 */
import type { DocumentDefinition } from "./types";


export const DOCUMENT_DEFINITIONS: DocumentDefinition[] = [
  // Architecture
  { code: "A1", discipline: "architecture", name_en: "Floor Plans", name_th: "ผังพื้น", format: "pdf",
    audience: ["owner", "engineer", "contractor"], description_th: "ผังพื้นทุกชั้น" },
  { code: "A2", discipline: "architecture", name_en: "Elevations", name_th: "รูปด้าน", format: "pdf",
    audience: ["owner", "engineer", "contractor"] },
  { code: "A3", discipline: "architecture", name_en: "Door Schedule", name_th: "ตารางประตู", format: "xlsx",
    audience: ["engineer", "contractor"] },
  { code: "A4", discipline: "architecture", name_en: "Window Schedule", name_th: "ตารางหน้าต่าง", format: "xlsx",
    audience: ["engineer", "contractor"] },
  { code: "A5", discipline: "architecture", name_en: "Architecture BOQ", name_th: "BOQ สถาปัตยกรรม", format: "xlsx",
    audience: ["owner", "engineer", "contractor"] },
  // Electrical
  { code: "E1", discipline: "electrical", name_en: "Single Line Diagram", name_th: "SLD", format: "pdf",
    audience: ["engineer"] },
  { code: "E2", discipline: "electrical", name_en: "Load Schedule", name_th: "ตารางโหลด", format: "xlsx",
    audience: ["engineer", "contractor"] },
  { code: "E3", discipline: "electrical", name_en: "Lighting RCP", name_th: "ผังไฟส่องสว่าง", format: "pdf",
    audience: ["engineer", "contractor"] },
  { code: "E4", discipline: "electrical", name_en: "Receptacle Plan", name_th: "ผังเต้ารับ", format: "pdf",
    audience: ["engineer", "contractor"] },
  { code: "E5", discipline: "electrical", name_en: "AutoLISP Script", name_th: "AutoLISP", format: "lsp",
    audience: ["engineer"] },
  // Sanitary
  { code: "S1", discipline: "sanitary", name_en: "Pipe Layout", name_th: "ผังท่อ", format: "pdf",
    audience: ["engineer", "contractor"] },
  { code: "S2", discipline: "sanitary", name_en: "Fixture Schedule", name_th: "ตารางสุขภัณฑ์", format: "xlsx",
    audience: ["engineer", "contractor"] },
  { code: "S3", discipline: "sanitary", name_en: "Pump & Tank Calc", name_th: "คำนวณปั๊มและถัง", format: "pdf",
    audience: ["engineer"] },
  // Civil
  { code: "C1", discipline: "civil", name_en: "Structural Calculation", name_th: "คำนวณโครงสร้าง", format: "pdf",
    audience: ["engineer"] },
  { code: "C2", discipline: "civil", name_en: "Rebar Schedule", name_th: "ตารางเหล็กเสริม", format: "xlsx",
    audience: ["engineer", "contractor"] },
  { code: "C3", discipline: "civil", name_en: "Load Combinations", name_th: "ส่วนผสมโหลด", format: "pdf",
    audience: ["engineer"] },
  // Cross-discipline
  { code: "X1", discipline: "cross", name_en: "Project Summary", name_th: "สรุปโครงการ", format: "pdf",
    audience: ["owner", "engineer", "contractor"] },
  { code: "X2", discipline: "cross", name_en: "Validation Report", name_th: "รายงานตรวจสอบ", format: "pdf",
    audience: ["engineer"] },
];


export const PACKAGE_AUDIENCES = ["owner", "engineer", "contractor"] as const;
export type PackageAudience = typeof PACKAGE_AUDIENCES[number];
```

### 4.3 New File: `useDocumentExports.ts`

```typescript
/**
 * Hook: queries the export API for a project's latest design run.
 * Returns merged view-model: each definition + its current status.
 */
import { useQuery } from "@tanstack/react-query";
import { fetchDesignRunExports, fetchLatestDesignRun } from "../../services/scaffoldApi";
import { DOCUMENT_DEFINITIONS } from "./documentDefinitions";

import type { DocumentExport, DocumentViewModel, ExportStatus } from "./types";


export interface UseDocumentExportsOptions {
  projectId: string;
  runId?: string;
}


export function useDocumentExports(options: UseDocumentExportsOptions) {
  const { projectId, runId } = options;

  // 1. Latest run (used if runId not provided)
  const latestRunQuery = useQuery({
    queryKey: ["design-run", "latest", projectId],
    queryFn: () => fetchLatestDesignRun(projectId),
    enabled: !!projectId && !runId,
  });

  const effectiveRunId = runId ?? latestRunQuery.data?.id;

  // 2. Exports for that run
  const exportsQuery = useQuery({
    queryKey: ["exports", effectiveRunId],
    queryFn: () => fetchDesignRunExports(effectiveRunId!),
    enabled: !!effectiveRunId,
  });

  // 3. Merge definitions + exports → view-model
  const exportsByCode = new Map<string, DocumentExport>();
  for (const exp of exportsQuery.data ?? []) {
    exportsByCode.set(exp.code, exp);
  }

  const documents: DocumentViewModel[] = DOCUMENT_DEFINITIONS.map((def) => {
    const exp = exportsByCode.get(def.code);
    return {
      ...def,
      status: _computeStatus(exp),
      export: exp ?? null,
    };
  });

  return {
    documents,
    runId: effectiveRunId,
    isLoading: latestRunQuery.isLoading || exportsQuery.isLoading,
    error: (exportsQuery.error as Error) ?? (latestRunQuery.error as Error) ?? null,
  };
}


function _computeStatus(exp: DocumentExport | undefined): ExportStatus {
  if (!exp) return "missing";
  if (exp.status === "generating") return "generating";
  if (exp.status === "failed") return "failed";
  if (exp.is_preliminary) return "preliminary";
  if (exp.is_stale) return "stale";
  return "live";
}
```

### 4.4 New File: `DocumentPreviewModal.tsx`

(Extract preview modal from DocumentsPage.tsx.)

```typescript
/**
 * Preview modal: PDF iframe, XLSX table, or DXF/LSP/text snippet.
 *
 * XLSX preview is lazy-loaded via XlsxPreviewLoader to keep initial bundle small.
 */
import { useEffect, useState } from "react";
import { downloadExportFile } from "../../services/scaffoldApi";
import { XlsxPreviewLoader } from "./XlsxPreviewLoader";
import styles from "./styles.module.css";

import type { DocumentViewModel } from "./types";


export interface DocumentPreviewModalProps {
  document: DocumentViewModel | null;
  onClose: () => void;
}


export function DocumentPreviewModal(props: DocumentPreviewModalProps) {
  const { document, onClose } = props;
  const [blob, setBlob] = useState<Blob | null>(null);
  const [textSnippet, setTextSnippet] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Load preview content when document changes
  useEffect(() => {
    if (!document?.export) return;
    let cancelled = false;

    setLoading(true);
    setError(null);
    setBlob(null);
    setTextSnippet(null);

    downloadExportFile(document.export.id, { asBlob: true })
      .then(async (data) => {
        if (cancelled) return;
        setBlob(data);
        if (document.format === "lsp" || document.format === "txt" || document.format === "dxf") {
          // Read first 4KB as text snippet
          const text = await data.slice(0, 4096).text();
          setTextSnippet(text);
        }
      })
      .catch((e) => !cancelled && setError(e.message))
      .finally(() => !cancelled && setLoading(false));

    return () => {
      cancelled = true;
    };
  }, [document?.export?.id, document?.format]);

  if (!document) return null;

  return (
    <div className={styles.modalBackdrop} role="dialog" aria-label="Document preview">
      <div className={styles.modalContent}>
        <header className={styles.modalHeader}>
          <h3>{document.name_th} — {document.code}</h3>
          <button onClick={onClose} aria-label="Close" className={styles.modalClose}>
            ×
          </button>
        </header>

        <div className={styles.modalBody}>
          {loading && <p>กำลังโหลด...</p>}
          {error && <p className={styles.error}>{error}</p>}

          {blob && document.format === "pdf" && (
            <iframe
              src={URL.createObjectURL(blob)}
              title={document.name_en}
              className={styles.pdfPreview}
            />
          )}

          {blob && document.format === "xlsx" && (
            <XlsxPreviewLoader blob={blob} />
          )}

          {textSnippet && (
            <pre className={styles.textPreview}>{textSnippet}</pre>
          )}
        </div>
      </div>
    </div>
  );
}
```

### 4.5 New File: `XlsxPreviewLoader.tsx`

Pattern: lazy import to avoid bundle bloat.

```typescript
/**
 * XlsxPreviewLoader — lazily imports read-excel-file only when needed.
 * Keeps initial bundle small.
 */
import { useEffect, useState } from "react";
import styles from "./styles.module.css";


export interface XlsxPreviewLoaderProps {
  blob: Blob;
  maxRows?: number;
}


export function XlsxPreviewLoader({ blob, maxRows = 20 }: XlsxPreviewLoaderProps) {
  const [rows, setRows] = useState<unknown[][] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    // Dynamic import — only loads when this component mounts
    import("read-excel-file")
      .then(async (mod) => {
        const readXlsx = mod.default;
        const data = await readXlsx(blob);
        if (cancelled) return;
        setRows((data as unknown[][]).slice(0, maxRows));
      })
      .catch((e) => !cancelled && setError(e.message));

    return () => {
      cancelled = true;
    };
  }, [blob, maxRows]);

  if (error) return <p className={styles.error}>{error}</p>;
  if (!rows) return <p>กำลังโหลด XLSX...</p>;

  if (rows.length === 0) return <p>ไม่มีข้อมูล</p>;

  // Render as HTML table
  return (
    <div className={styles.xlsxScroll}>
      <table className={styles.xlsxTable}>
        <tbody>
          {rows.map((row, ri) => (
            <tr key={ri}>
              {(row as unknown[]).map((cell, ci) => (
                <td key={ci}>{String(cell ?? "")}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
```

### 4.6 New File: `PackageActions.tsx`

```typescript
/**
 * PackageActions — buttons to download owner/engineer/contractor ZIP packages.
 */
import { useState } from "react";
import { downloadPackage } from "../../services/scaffoldApi";
import { PACKAGE_AUDIENCES, type PackageAudience } from "./documentDefinitions";
import styles from "./styles.module.css";


export interface PackageActionsProps {
  projectId: string;
  runId: string | null;
}


export function PackageActions({ projectId, runId }: PackageActionsProps) {
  const [downloading, setDownloading] = useState<PackageAudience | null>(null);

  async function handleDownload(audience: PackageAudience) {
    if (!runId) return;
    setDownloading(audience);
    try {
      await downloadPackage(projectId, audience);
    } finally {
      setDownloading(null);
    }
  }

  return (
    <div className={styles.packageActions}>
      {PACKAGE_AUDIENCES.map((audience) => (
        <button
          key={audience}
          type="button"
          onClick={() => handleDownload(audience)}
          disabled={!runId || downloading !== null}
          className={styles.packageButton}
        >
          {downloading === audience ? "กำลังดาวน์โหลด..." : `Package — ${audience}`}
        </button>
      ))}
    </div>
  );
}
```

### 4.7 Modified `DocumentsPage/index.tsx` — Shell

**AFTER** (~180 LOC):

```typescript
/**
 * DocumentsPage — orchestration shell.
 * Renames from DocumentsPage.tsx → DocumentsPage/index.tsx so imports stay the same.
 */
import { useState } from "react";
import { useDocumentExports } from "./useDocumentExports";
import { DocumentPreviewModal } from "./DocumentPreviewModal";
import { PackageActions } from "./PackageActions";
import styles from "./styles.module.css";

import type { DocumentViewModel } from "./types";


export interface DocumentsPageProps {
  projectId: string;
}


export function DocumentsPage({ projectId }: DocumentsPageProps) {
  const { documents, runId, isLoading, error } = useDocumentExports({ projectId });
  const [previewDoc, setPreviewDoc] = useState<DocumentViewModel | null>(null);

  return (
    <div className={styles.documentsPage} data-testid="documents-page">
      <header className={styles.header}>
        <h2>Documents</h2>
        <PackageActions projectId={projectId} runId={runId ?? null} />
      </header>

      {isLoading && <p>กำลังโหลด...</p>}
      {error && <p className={styles.error}>{error.message}</p>}

      <ul className={styles.documentGrid}>
        {documents.map((doc) => (
          <li key={doc.code} className={styles.documentCard} data-status={doc.status}>
            <div className={styles.documentMeta}>
              <span className={styles.documentCode}>{doc.code}</span>
              <span className={styles.documentName}>{doc.name_th}</span>
            </div>
            <div className={styles.documentStatus}>
              <span className={`${styles.statusPill} ${styles[`statusPill_${doc.status}`]}`}>
                {doc.status}
              </span>
            </div>
            <div className={styles.documentActions}>
              {doc.export && (
                <button onClick={() => setPreviewDoc(doc)}>Preview</button>
              )}
            </div>
          </li>
        ))}
      </ul>

      {previewDoc && (
        <DocumentPreviewModal
          document={previewDoc}
          onClose={() => setPreviewDoc(null)}
        />
      )}
    </div>
  );
}
```

### 4.8 Pattern Summary

```
Pattern: Data (catalog) + Hook (queries) + Components (rendering) + Shell (compose)

Why this works:
- Adding a new document type = edit ONE file (documentDefinitions.ts)
- Changing preview behavior = edit ONE file (DocumentPreviewModal.tsx)
- Lazy XLSX import keeps initial JS bundle small (~150KB saving)
- Test the static catalog without any React setup

Anti-pattern (what we are fixing):
- 606 LOC mixing data, queries, UI, and lazy imports
- Adding a doc type requires reading 600 LOC first
- XLSX library loaded on every page load even when no preview opened
```

---

## 5. Migrate Global CSS to Scoped Styles

### 5.1 Identify Brief-Specific Selectors

Find them with:

```bash
grep -E "^\.brief-|^\.chat-bubble-|^\.mini-plan-|^\.live-stats-" src/frontend/src/styles.css
```

### 5.2 Migration Pattern

**BEFORE** (global `src/frontend/src/styles.css`):

```css
/* Brief — accumulated patches */
.brief-chat-bubble {
  padding: 12px 16px;
  border-radius: 16px;
  ...
}
.brief-mapping-card {
  border-left: 3px solid var(--accent);
  ...
}
.brief-mini-plan {
  width: 100%;
  height: 240px;
  ...
}
```

**AFTER** (new `src/frontend/src/components/BriefMode/styles.module.css`):

```css
/* Scoped — only applies inside CSS module imports */
.briefChat {
  display: grid;
  grid-template-columns: 1fr 320px;
  ...
}
.chatArea {
  padding: 16px;
  overflow-y: auto;
  ...
}
.composer { ... }
.composerInput { ... }
.composerSend { ... }
.previewPanel { ... }
.miniPlan { ... }
.miniPlanLabel { ... }
.miniPlanRoom { ... }
.stats { ... }
.statItem { ... }
.statLabel { ... }
.statValue { ... }
.error { ... }
/* etc. */
```

Imported in component:

```typescript
import styles from "./styles.module.css";
// Use: className={styles.briefChat}
```

### 5.3 Same Pattern for DocumentsPage

```
src/frontend/src/components/DocumentsPage/styles.module.css
  .documentsPage, .documentGrid, .documentCard, .statusPill,
  .statusPill_live, .statusPill_missing, .statusPill_preliminary,
  .modalBackdrop, .modalContent, .pdfPreview, .xlsxTable, .xlsxScroll,
  .packageActions, .packageButton, .error, etc.
```

### 5.4 Reduce Global styles.css

```
What stays GLOBAL:
- CSS variables (--accent, --bg-primary, --text-primary, etc.)
- Reset / normalize
- Body / html / global typography
- Layout shell (.app, .topbar, .sidebar)
- Utility classes used everywhere (.sr-only)

What MOVES OUT:
- Anything starting with .brief-* → BriefMode/styles.module.css
- Anything starting with .documents-* → DocumentsPage/styles.module.css
- Anything starting with .canvas-* → Canvas2D/styles.module.css (if not done in Phase 11B)
```

### 5.5 Verification

After migration:

```bash
# styles.css size should shrink significantly
wc -l src/frontend/src/styles.css

# Grep for selectors that should have moved
grep -E "^\.brief-|^\.documents-" src/frontend/src/styles.css
# Expected: zero matches

# Visual smoke test
npm run dev
# Open /projects/<id>/brief — should look identical to Phase 11B
# Open /projects/<id>/documents — same
```

### 5.6 Pattern Summary

```
Pattern: One CSS module per component folder

Why this works:
- Class names are local to the module (no global collisions)
- Renaming a class doesn't break other pages
- Hot reload limited to the component using the style
- Dead style elimination on build

Anti-pattern (what we are fixing):
- Global stylesheet that grows forever
- Selector collisions when two pages use .card
- "Where does this class come from?" archaeology
```

---

## 6. Deprecate Silent Flat-Route Fallback

### 6.1 Problem

```
Current behavior:
   User navigates to /brief (no project ID)
   Code: const projectId = projects.items[0]?.id
   ⚠ Silently selects whichever project happened to be first

User confusion:
   "I was editing my house project but it showed me my office project"
```

### 6.2 New Behavior

```
Flat routes redirect to /projects (a picker page).
Picker shows all user's projects with friendly metadata.
User selects → redirected to /projects/:id/brief (or canvas, documents).
```

### 6.3 New File: `src/frontend/src/components/ProjectPicker/ProjectPickerPage.tsx`

```typescript
/**
 * ProjectPickerPage — shown when user lands on a flat route without project ID.
 * Lets the user explicitly choose, then redirects to the canonical project-scoped route.
 */
import { useNavigate, useLocation } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { fetchProjects } from "../../services/scaffoldApi";
import styles from "./styles.module.css";


export interface ProjectPickerPageProps {
  redirectTo: "brief" | "canvas" | "documents";
}


export function ProjectPickerPage({ redirectTo }: ProjectPickerPageProps) {
  const navigate = useNavigate();
  const { data: projects, isLoading, error } = useQuery({
    queryKey: ["projects"],
    queryFn: fetchProjects,
  });

  function handleSelect(projectId: string) {
    navigate(`/projects/${projectId}/${redirectTo}`, { replace: true });
  }

  if (isLoading) return <p>กำลังโหลด...</p>;
  if (error) return <p className={styles.error}>{(error as Error).message}</p>;

  return (
    <div className={styles.picker}>
      <h2>เลือก Project</h2>

      {projects && projects.length === 0 && (
        <p>ยังไม่มี project ของคุณ — กรุณาสร้าง project ใหม่ก่อน</p>
      )}

      <ul className={styles.projectList}>
        {(projects ?? []).map((p) => (
          <li key={p.id}>
            <button
              type="button"
              onClick={() => handleSelect(p.id)}
              className={styles.projectButton}
            >
              <span className={styles.projectName}>{p.name}</span>
              <span className={styles.projectMeta}>
                {p.description ?? "ไม่มีคำอธิบาย"}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
```

### 6.4 Update Routing in `App.tsx`

**BEFORE**:

```typescript
<Route path="/brief" element={<BriefChat projectId={firstProjectId} />} />
<Route path="/canvas" element={<CanvasPage projectId={firstProjectId} />} />
<Route path="/documents" element={<DocumentsPage projectId={firstProjectId} />} />
<Route path="/projects/:projectId/brief" element={<BriefChat />} />
<Route path="/projects/:projectId/canvas" element={<CanvasPage />} />
<Route path="/projects/:projectId/documents" element={<DocumentsPage />} />
```

**AFTER**:

```typescript
{/* Flat routes go through explicit picker — no silent fallback */}
<Route path="/brief" element={<ProjectPickerPage redirectTo="brief" />} />
<Route path="/canvas" element={<ProjectPickerPage redirectTo="canvas" />} />
<Route path="/documents" element={<ProjectPickerPage redirectTo="documents" />} />

{/* Canonical project-scoped routes (Phase 11B) */}
<Route path="/projects/:projectId/brief" element={<BriefChatRoute />} />
<Route path="/projects/:projectId/canvas" element={<CanvasPageRoute />} />
<Route path="/projects/:projectId/documents" element={<DocumentsPageRoute />} />
```

Where `*Route` components extract projectId from useParams and pass to the underlying component:

```typescript
function BriefChatRoute() {
  const { projectId } = useParams<{ projectId: string }>();
  if (!projectId) return <Navigate to="/brief" replace />;
  return <BriefChat projectId={projectId} />;
}
```

### 6.5 Pattern Summary

```
Pattern: Explicit picker on ambiguous entry

Why this works:
- User chose which project — no surprise
- URL after picker is canonical
- Browser back button works correctly
- E2E tests can target stable URL after picker

Anti-pattern (what we are fixing):
- projects.items[0] silent fallback
- Bookmark to /brief sometimes shows project A, sometimes B
- Confusing for users with multiple projects
```

---

## 7. i18n Cleanup (Deferred Policy)

### 7.1 Status

Per Phase 11B notes (and master plan §7-E):

```
"Decide Catalog language policy — Recommended: English operational labels
 for now, Thai only where curated."

DECISION_PENDING in Wave 3. Do NOT attempt major i18n migration
in this refactor. Surface the issue, document the inventory, defer the change.
```

### 7.2 What to Do in Wave 3

```
1. Add a TODO comment on every string that should eventually go through i18n
2. Don't extract strings yet — wait for policy decision
3. Document the inventory in a TODO file

Example TODO marker:
   // i18n-todo: catalog policy pending — see master plan §7-E
   <h2>เลือก Project</h2>
```

### 7.3 Inventory File

Create `src/frontend/I18N_INVENTORY.md`:

```markdown
# i18n Inventory (Wave 3, decision pending)

## Strings that need policy decision

### Brief Mode
- "พิมพ์คำสั่งสำหรับ Brief..." (composer placeholder) — KEEP Thai (chat is Thai-native)
- "กำลังส่ง..." (sending) — KEEP Thai
- "ส่ง" (send button) — KEEP Thai
- ...

### Documents Page
- "Preview" (button) — DECISION PENDING (EN ops label vs Thai)
- "กำลังโหลด..." — DECISION PENDING
- "Package — owner" — DECISION PENDING
- ...

### Project Picker
- "เลือก Project" — DECISION PENDING
- "ไม่มีคำอธิบาย" — DECISION PENDING

## Policy Options
A) Keep all Thai (consistency with Brief)
B) English ops labels everywhere except Brief chat itself
C) Per-page setting

Decision needed by: end of Wave 3 + 1 week (so Phase 12 can act)
```

---

## 8. Tests

### 8.1 Preserve Phase 11B Tests Unchanged

```
Critical: do NOT modify these files:
- BriefChat.test.tsx
- BriefDynamicPreview.test.tsx
- CanvasPage.test.tsx
- DocumentsPage.test.tsx
- scaffoldApi.contract.test.ts
- e2e/frontend-smoke.spec.ts
- e2e/live-integration.spec.ts

They should pass against the refactored code without modification.
If a test breaks, the refactor is wrong (not the test).
```

### 8.2 New Test File: `briefMappingAdapter.test.ts`

```typescript
import { groupBriefProperties } from "./briefMappingAdapter";


describe("groupBriefProperties", () => {
  it("returns empty groups when mapping is null", () => {
    const result = groupBriefProperties(null);
    expect(result.groups).toHaveLength(5);  // program, site, budget, catalog, engineer
    result.groups.forEach((g) => expect(g.properties).toHaveLength(0));
    expect(result.unresolved).toHaveLength(0);
  });

  it("groups program fields together", () => {
    const mapping = {
      spec_json: {
        program: {
          floor_count: { value: 2, source: "user", confidence: 1.0 },
          bedroom_count: { value: 3, source: "user", confidence: 1.0 },
        },
      },
    } as any;
    const result = groupBriefProperties(mapping);
    const programGroup = result.groups.find((g) => g.key === "program");
    expect(programGroup?.properties).toHaveLength(2);
  });

  it("flags is_assumption when source is system_default", () => {
    const mapping = {
      spec_json: {
        site: {
          front_orientation: { value: "south", source: "system_default", confidence: 0.6 },
        },
      },
    } as any;
    const result = groupBriefProperties(mapping);
    expect(result.assumptions).toHaveLength(1);
    expect(result.assumptions[0].path).toBe("site.front_orientation");
  });

  it("puts unmapped paths in unresolved", () => {
    const mapping = {
      spec_json: {
        weird: {
          field: { value: "x", source: "user", confidence: 1.0 },
        },
      },
    } as any;
    const result = groupBriefProperties(mapping);
    expect(result.unresolved.length).toBeGreaterThan(0);
    expect(result.unresolved.some((p) => p.path === "weird.field")).toBe(true);
  });
});
```

### 8.3 New Test File: `useBriefConversation.test.ts`

```typescript
import { renderHook, act, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useBriefConversation } from "./useBriefConversation";

// Mock the API module
jest.mock("../../services/scaffoldApi", () => ({
  submitBriefTurn: jest.fn(),
  fetchBriefHistory: jest.fn(),
}));

import { submitBriefTurn, fetchBriefHistory } from "../../services/scaffoldApi";


function makeWrapper() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}


describe("useBriefConversation", () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it("sends a message and shows it optimistically", async () => {
    (fetchBriefHistory as jest.Mock).mockResolvedValue({ messages: [], lastMappingRun: null });
    (submitBriefTurn as jest.Mock).mockResolvedValue({ mapping_run: {}, spec: null });

    const { result } = renderHook(() => useBriefConversation({ projectId: "p1" }), {
      wrapper: makeWrapper(),
    });

    await waitFor(() => expect(result.current.messages).toEqual([]));

    await act(async () => {
      await result.current.sendMessage("test");
    });

    expect(submitBriefTurn).toHaveBeenCalledWith("p1", { message: "test" });
  });

  // ... more cases: error rollback, materialization invalidates canvas, etc.
});
```

---

## 9. Acceptance Criteria

### 9.1 BriefChat Split

- [ ] `BriefChat.tsx` is < 200 LOC
- [ ] `useBriefConversation.ts` exists and is < 150 LOC
- [ ] `briefMappingAdapter.ts` exists and is pure (no React imports)
- [ ] `BriefComposer.tsx`, `BriefPreviewPanel.tsx`, `MiniFloorPlan.tsx`, `LiveStatsPanel.tsx` exist
- [ ] All Phase 11B Brief tests pass unmodified
- [ ] New adapter unit tests pass

### 9.2 DocumentsPage Split

- [ ] `DocumentsPage/index.tsx` is < 200 LOC
- [ ] `documentDefinitions.ts` contains 17 doc definitions, no logic
- [ ] `useDocumentExports.ts` exists
- [ ] `DocumentPreviewModal.tsx`, `XlsxPreviewLoader.tsx`, `PackageActions.tsx` exist
- [ ] All Phase 11B Documents tests pass unmodified
- [ ] XLSX library lazy-loaded (verified via build report)

### 9.3 Styles

- [ ] `BriefMode/styles.module.css` exists
- [ ] `DocumentsPage/styles.module.css` exists
- [ ] No `.brief-*` selectors remain in global `styles.css`
- [ ] No `.documents-*` selectors remain in global `styles.css`
- [ ] Visual diff (manual smoke or screenshot test) shows no regression

### 9.4 Routing

- [ ] `/brief`, `/canvas`, `/documents` → ProjectPickerPage
- [ ] ProjectPickerPage lists projects, redirects to canonical route on select
- [ ] No `projects.items[0]` silent fallback anywhere in codebase
- [ ] Canonical `/projects/:projectId/{brief,canvas,documents}` work as before

### 9.5 i18n

- [ ] `I18N_INVENTORY.md` created
- [ ] No string extraction yet (deferred)
- [ ] TODO comments on strings that need policy decision

### 9.6 Quality Gates

- [ ] `npm run type-check` passes
- [ ] `npm run lint` passes
- [ ] `npm run test` passes (Phase 11B tests + new adapter/hook tests)
- [ ] `npm run build` passes
- [ ] `npm run e2e` passes (without `SCAFFOLD_LIVE_E2E`)
- [ ] Bundle size: XLSX library does NOT appear in main chunk
- [ ] No file > 300 LOC in modified components

---

## 10. Rollback Plan

```
1. Revert PR
2. No DB or backend changes — pure frontend revert
3. Deploy
4. No data impact

Recovery time: < 15 minutes
```

---

## 11. Common Pitfalls

### 11.1 Breaking Test Imports

```typescript
// WRONG — renames break test imports
// Renamed: BriefChat.tsx → BriefChat/index.tsx
// Test file imports: import { BriefChat } from "./BriefChat"
// This still works IF BriefChat is a folder with index.tsx ✓

// WRONG — different rename
// Renamed: BriefChat.tsx → BriefChatShell.tsx
// Test file: import { BriefChat } from "./BriefChat"
// ⚠ Breaks: file no longer exists

// RIGHT — keep folder/index pattern so imports stay the same
```

### 11.2 CSS Module Class Names Different from Global

```typescript
// WRONG — test expects DOM class but className is hashed by CSS module
<div className={styles.briefChat} data-testid="brief-chat">

test('renders', () => {
  // ⚠ This fails — actual className is "BriefMode_briefChat__abc123"
  expect(screen.getByClassName("brief-chat")).toBeInTheDocument();
});

// RIGHT — use data-testid in tests
test('renders', () => {
  expect(screen.getByTestId("brief-chat")).toBeInTheDocument();
});
```

### 11.3 Forgetting to Re-export from index.tsx

```typescript
// DocumentsPage/index.tsx
export function DocumentsPage(props: DocumentsPageProps) { ... }

// External code does:
import { DocumentsPage } from "./components/DocumentsPage";
// This resolves to ./components/DocumentsPage/index.tsx ✓
// Named export works as expected
```

### 11.4 Lazy Import in Wrong Place

```typescript
// WRONG — imports at top-level negate the lazy benefit
import readXlsx from "read-excel-file";  // ⚠ loads on initial bundle

export function XlsxPreviewLoader({ blob }) {
  const rows = readXlsx(blob);
  // ...
}

// RIGHT — dynamic import inside the function
export function XlsxPreviewLoader({ blob }) {
  useEffect(() => {
    import("read-excel-file").then((mod) => mod.default(blob).then(setRows));
  }, [blob]);
}
```

### 11.5 Optimistic State Inside Hook Without Rollback

```typescript
// WRONG — append optimistic message but never roll back on error
async function sendMessage(text) {
  setOptimisticMessages((prev) => [...prev, { role: "user", content: text }]);
  await sendMutation.mutateAsync(text);
  // ⚠ if mutation fails, optimistic message stays forever
}

// RIGHT — onError clears optimistic
const sendMutation = useMutation({
  mutationFn: (text) => submitBriefTurn(projectId, { message: text }),
  onSuccess: () => setOptimisticMessages([]),
  onError: () => setOptimisticMessages([]),  // ← roll back
});
```

### 11.6 Moving Files Without Updating Imports

```bash
# After rename, run:
grep -r "from.*BriefChat\"" src/frontend/src
grep -r "from.*DocumentsPage\"" src/frontend/src
# Update any path that points to the old location.
```

---

## End of Wave 3

When Wave 3 PR merges:

```
1. Update Master Plan §9 — check off Wave 3 items
2. Update this doc: "Status: COMPLETE"
3. Notify นายท่าน
4. Wave 4 (Semantic Tests) can now verify both Wave 2 and Wave 3 changes
5. Coordinate with Wave 2 owner if any contract changes affected this work
```

Good luck. Refactor work feels less heroic than features, but it makes everything that comes after possible.
