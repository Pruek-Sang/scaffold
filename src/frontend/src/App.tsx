import {
  AlertTriangle,
  Archive,
  Bell,
  BookOpen,
  Boxes,
  Braces,
  Building2,
  Check,
  CheckCircle2,
  ChevronRight,
  ClipboardCheck,
  Clock3,
  Code2,
  FileCheck2,
  FileText,
  Hammer,
  History,
  Home,
  Layers3,
  MessageSquareText,
  Moon,
  Network,
  PanelLeft,
  PenTool,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
  Sun,
  TerminalSquare,
  TriangleAlert,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import {
  fetchCommandSurfaceSnapshot,
  type CommandSurfaceSnapshot,
} from "./services/scaffoldApi";

type AppPage =
  | "command"
  | "brief"
  | "canvas"
  | "workflow"
  | "handoff"
  | "validation"
  | "documents"
  | "audit";

type ThemeMode = "night" | "day";
type GateTone = "pass" | "warn" | "block" | "review" | "info";
type NodeStatus = "done" | "active" | "review" | "queued";

interface NavItem {
  id: AppPage;
  label: string;
  Icon: LucideIcon;
}

interface Metric {
  label: string;
  value: string;
  detail: string;
  tone: GateTone;
}

interface Gate {
  label: string;
  status: string;
  detail: string;
  tone: GateTone;
  Icon: LucideIcon;
}

interface HandoffSection {
  title: string;
  detail: string;
  status: string;
  tone: GateTone;
  Icon: LucideIcon;
  items: string[];
}

interface PipelineNode {
  id: string;
  title: string;
  subtitle: string;
  status: NodeStatus;
  Icon: LucideIcon;
}

interface Artifact {
  title: string;
  type: string;
  state: string;
  detail: string;
  Icon: LucideIcon;
}

interface FloorBounds {
  left: string;
  top: string;
  width: string;
  height: string;
}

interface FloorRoom {
  label: string;
  meta: string;
  tone: "living" | "wet" | "sleep";
  bounds: FloorBounds;
}

interface FloorPlan {
  name: string;
  status: string;
  rooms: FloorRoom[];
  stair: {
    label: string;
    bounds: FloorBounds;
  };
}

const navigation: NavItem[] = [
  { id: "command", label: "Command Center", Icon: TerminalSquare },
  { id: "brief", label: "Brief Mode", Icon: MessageSquareText },
  { id: "canvas", label: "Canvas 2D", Icon: PenTool },
  { id: "handoff", label: "Handoff", Icon: BookOpen },
  { id: "validation", label: "Validation", Icon: ClipboardCheck },
  { id: "documents", label: "Documents", Icon: FileText },
  { id: "audit", label: "Audit", Icon: History },
];

const commandMetrics: Metric[] = [
  {
    label: "Model maturity",
    value: "LOD 240",
    detail: "Target LOD 300 before engineer sign-off",
    tone: "info",
  },
  {
    label: "Phase",
    value: "Initial BIM",
    detail: "Brief locked, parser output under review",
    tone: "review",
  },
  {
    label: "Open issues",
    value: "7",
    detail: "2 critical, 5 advisory",
    tone: "warn",
  },
  {
    label: "Artifacts",
    value: "12",
    detail: "8 fresh, 4 need regeneration",
    tone: "pass",
  },
];

const qualityGates: Gate[] = [
  {
    label: "Type catalog mapping",
    status: "Pass",
    detail: "48 objects mapped to approved residential archetypes.",
    tone: "pass",
    Icon: CheckCircle2,
  },
  {
    label: "Setback rule",
    status: "Review",
    detail: "South boundary needs engineer confirmation at 1.95 m.",
    tone: "review",
    Icon: ShieldCheck,
  },
  {
    label: "Egress path",
    status: "Blocked",
    detail: "Second floor bedroom path conflicts with stair headroom.",
    tone: "block",
    Icon: TriangleAlert,
  },
  {
    label: "Document bundle",
    status: "Queued",
    detail: "Owner pack waits for validation rerun and signature status.",
    tone: "info",
    Icon: FileCheck2,
  },
];

const recentChanges = [
  "Brief answer normalized into 2-floor residential program.",
  "Kitchen type upgraded to heavy-use catalog entry.",
  "Solar-ready roof zone reserved at 5 kWp future capacity.",
  "Validation flagged stair clearance and south setback.",
];

const blockers = [
  {
    title: "Stair headroom conflict",
    owner: "Engineer",
    severity: "Critical",
  },
  {
    title: "South setback source missing",
    owner: "Owner",
    severity: "Major",
  },
  {
    title: "Bathroom vent path unresolved",
    owner: "AI assist",
    severity: "Minor",
  },
];

const suggestions = [
  {
    title: "Run constraint explain",
    body: "Generate a focused note on why the south setback is uncertain.",
    Icon: Sparkles,
  },
  {
    title: "Open Canvas with issue overlay",
    body: "Jump to second floor stair conflict and show affected rooms.",
    Icon: Layers3,
  },
  {
    title: "Prepare handoff brief",
    body: "Freeze current assumptions for engineer review.",
    Icon: BookOpen,
  },
];

const briefStats = [
  ["Questions used", "3/5"],
  ["Generated rooms", "9"],
  ["Defaults applied", "47"],
  ["Confidence", "82%"],
] as const;

const pipelineNodes: PipelineNode[] = [
  {
    id: "brief-intake",
    title: "Brief intake",
    subtitle: "Owner text, budget, family size",
    status: "done",
    Icon: MessageSquareText,
  },
  {
    id: "model-parser",
    title: "Model parser",
    subtitle: "Normalize intent into BIM schema",
    status: "done",
    Icon: Braces,
  },
  {
    id: "initial-bim",
    title: "Initial BIM",
    subtitle: "Rooms, floors, catalog objects",
    status: "active",
    Icon: Boxes,
  },
  {
    id: "validation",
    title: "Validation",
    subtitle: "Rules, clashes, missing sources",
    status: "review",
    Icon: ClipboardCheck,
  },
  {
    id: "engineer-review",
    title: "Engineer Review",
    subtitle: "Resolve engineer-only properties",
    status: "queued",
    Icon: ShieldCheck,
  },
  {
    id: "documents",
    title: "Documents",
    subtitle: "Owner, engineer, contractor packs",
    status: "queued",
    Icon: FileText,
  },
];

const handoffSections: HandoffSection[] = [
  {
    title: "Loaded Source Docs",
    detail:
      "Source-of-truth in this repo is currently the available BIM native series and frontend docs under src/docs.",
    status: "Loaded",
    tone: "pass",
    Icon: BookOpen,
    items: [
      "BIM native Series: HANDOFF_v2, APPENDIX_v2, APPENDIX_v2_1.",
      "Frontend references: SCAFFOLD_DESIGN and SCAFFOLD_COMPONENT_LIBRARY.",
      "DB/ADR/source-of-truth docs were not found in repo search; work proceeds only from available files.",
    ],
  },
  {
    title: "Current Frontend State",
    detail:
      "This is a static Vite frontend mock for a Thai residential BIM command surface, not a backend-connected app yet.",
    status: "Static mock",
    tone: "info",
    Icon: Home,
    items: [
      "Brief, Canvas 2D, Validation, Documents, Audit, and Handoff are represented as frontend-only screens.",
      "Canvas 2D and Documents are the current CAD-first focus surfaces.",
      "BIM objects remain the mental model; the canvas is a rendered view, not arbitrary drawing state.",
    ],
  },
  {
    title: "Canvas Decisions",
    detail:
      "Canvas 2D should stay focused on plan editing and CAD-native review, with the projection rail removed from the main canvas.",
    status: "Locked",
    tone: "review",
    Icon: Building2,
    items: [
      "Three-floor preview uses a drawing-sheet composition instead of crude equal slicing.",
      "Left sidebar auto-hides and remains open for roughly 3 seconds after hover leaves.",
      "Front/side/section elevations belong in documents or generated drawing packs, not the Canvas 2D edit surface.",
    ],
  },
  {
    title: "Document Outputs",
    detail:
      "Documents must show the real construction deliverables, especially electrical, sanitary, civil, BOQ, and CAD exchange outputs.",
    status: "CAD first",
    tone: "warn",
    Icon: FileText,
    items: [
      "Electrical: SLD, load schedule, solar-ready layout.",
      "Sanitary/Civil: plumbing plan, foundation plan, review notes.",
      "Output formats mocked now: DXF, PDF, XLSX, IFC/Revit exchange, and BOQ workbook.",
    ],
  },
  {
    title: "Quality Review Status",
    detail:
      "Frontend changes should show their real verification status without implying unavailable review steps were completed.",
    status: "Local only",
    tone: "review",
    Icon: ClipboardCheck,
    items: [
      "Local type-check and production build are the current verification sources.",
      "Visual QA should compare desktop and mobile states before delivery.",
      "Review status stays explicit when a check has not been run.",
    ],
  },
  {
    title: "Known Gaps",
    detail:
      "This handoff page records incomplete areas so the next worker does not treat mock coverage as production readiness.",
    status: "Open",
    tone: "warn",
    Icon: TriangleAlert,
    items: [
      "PropertyField is noted as incomplete and needs a stronger pass later.",
      "Backend, React Query, WebSocket, and real document generation are not connected.",
      "ESLint v9 is blocked until an eslint.config.js is added.",
    ],
  },
  {
    title: "Handoff Checklist",
    detail:
      "Use this page as the short continuation brief before connecting backend services or expanding the BIM pipeline.",
    status: "Ready",
    tone: "pass",
    Icon: ClipboardCheck,
    items: [
      "Confirm target page and role before coding: Owner, Engineer, or Contractor.",
      "Run local frontend verification before delivery and keep incomplete checks visible.",
      "Keep CAD-only focus unless the scope expands to BIM backend or generated Revit/IFC pipeline.",
    ],
  },
];

const reviewGates: Gate[] = [
  {
    label: "TypeScript build",
    status: "Passed",
    detail: "The frontend compiles with the current Vite production build.",
    tone: "pass",
    Icon: Code2,
  },
  {
    label: "Visual smoke",
    status: "Passed",
    detail: "The local preview responds and renders from the clean worktree.",
    tone: "pass",
    Icon: ShieldCheck,
  },
  {
    label: "Responsive review",
    status: "Pending",
    detail: "Desktop and mobile screenshots still need one final visual pass.",
    tone: "review",
    Icon: FileCheck2,
  },
  {
    label: "Local frontend checks",
    status: "Passed",
    detail:
      "Prettier check, TypeScript type-check, Vite build, and browser smoke passed.",
    tone: "pass",
    Icon: CheckCircle2,
  },
  {
    label: "ESLint",
    status: "Blocked",
    detail: "ESLint 9 needs eslint.config.js before lint can run.",
    tone: "warn",
    Icon: TriangleAlert,
  },
];

const documentArtifacts: Artifact[] = [
  {
    title: "Architectural CAD Plan",
    type: "DXF",
    state: "Fresh",
    detail: "A-101/A-102 floor plans with BIM object layers and title blocks.",
    Icon: Layers3,
  },
  {
    title: "Electrical SLD",
    type: "PDF",
    state: "Needs update",
    detail:
      "Main board, branch circuits, breaker notes, and solar-ready tie-in.",
    Icon: ShieldCheck,
  },
  {
    title: "Load Schedule",
    type: "XLSX",
    state: "Fresh",
    detail:
      "Panel loads, demand factor, phase balance, and engineer-only checks.",
    Icon: Archive,
  },
  {
    title: "Solar Ready Layout",
    type: "PDF",
    state: "Queued",
    detail: "5 kWp reserved roof zone, inverter allowance, and conduit route.",
    Icon: Network,
  },
  {
    title: "Sanitary & Plumbing Plan",
    type: "DXF",
    state: "Preliminary",
    detail:
      "Fixture points, pipe runs, wet-area routing, and shaft assumptions.",
    Icon: FileCheck2,
  },
  {
    title: "Civil Foundation Plan",
    type: "DXF",
    state: "Preliminary",
    detail: "Grid, footing outline, soil-bearing default, and review notes.",
    Icon: Hammer,
  },
  {
    title: "BOQ Workbook",
    type: "XLSX",
    state: "Queued",
    detail:
      "Arch, electrical, sanitary, and civil quantities from model objects.",
    Icon: ClipboardCheck,
  },
  {
    title: "IFC / Revit Exchange",
    type: "IFC",
    state: "Locked",
    detail: "Model source package generated from the current spec version.",
    Icon: Code2,
  },
];

const floorPlans: FloorPlan[] = [
  {
    name: "Floor 1",
    status: "LOD 200",
    rooms: [
      {
        label: "Living",
        meta: "31 sqm",
        tone: "living",
        bounds: { left: "7%", top: "10%", width: "39%", height: "76%" },
      },
      {
        label: "Kitchen",
        meta: "Heavy",
        tone: "wet",
        bounds: { left: "50%", top: "10%", width: "19%", height: "32%" },
      },
      {
        label: "Dining",
        meta: "14 sqm",
        tone: "living",
        bounds: { left: "72%", top: "10%", width: "20%", height: "32%" },
      },
      {
        label: "Bath",
        meta: "5 sqm",
        tone: "wet",
        bounds: { left: "50%", top: "47%", width: "18%", height: "39%" },
      },
    ],
    stair: {
      label: "ST",
      bounds: { left: "70%", top: "48%", width: "18%", height: "38%" },
    },
  },
  {
    name: "Floor 2",
    status: "Auto-fit",
    rooms: [
      {
        label: "Master",
        meta: "16 sqm",
        tone: "sleep",
        bounds: { left: "7%", top: "10%", width: "39%", height: "36%" },
      },
      {
        label: "Bedroom 2",
        meta: "12 sqm",
        tone: "sleep",
        bounds: { left: "7%", top: "51%", width: "39%", height: "35%" },
      },
      {
        label: "Bedroom 3",
        meta: "12 sqm",
        tone: "sleep",
        bounds: { left: "50%", top: "10%", width: "28%", height: "36%" },
      },
      {
        label: "Bath",
        meta: "5 sqm",
        tone: "wet",
        bounds: { left: "50%", top: "51%", width: "18%", height: "35%" },
      },
    ],
    stair: {
      label: "ST",
      bounds: { left: "72%", top: "50%", width: "18%", height: "36%" },
    },
  },
  {
    name: "Floor 3",
    status: "Stacked",
    rooms: [
      {
        label: "Bed 4",
        meta: "12 sqm",
        tone: "sleep",
        bounds: { left: "7%", top: "10%", width: "36%", height: "35%" },
      },
      {
        label: "Study",
        meta: "9 sqm",
        tone: "living",
        bounds: { left: "7%", top: "50%", width: "36%", height: "36%" },
      },
      {
        label: "Bath",
        meta: "4 sqm",
        tone: "wet",
        bounds: { left: "48%", top: "10%", width: "18%", height: "35%" },
      },
      {
        label: "Roof",
        meta: "solar zone",
        tone: "living",
        bounds: { left: "48%", top: "50%", width: "30%", height: "36%" },
      },
    ],
    stair: {
      label: "ST",
      bounds: { left: "80%", top: "50%", width: "13%", height: "36%" },
    },
  },
];

function getInitialTheme(): ThemeMode {
  if (typeof window === "undefined") {
    return "night";
  }

  return new URLSearchParams(window.location.search).get("theme") === "day"
    ? "day"
    : "night";
}

export default function App() {
  const [activePage, setActivePage] = useState<AppPage>("command");
  const [theme, setTheme] = useState<ThemeMode>(getInitialTheme);
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);
  const sidebarHideTimer = useRef<number | undefined>(undefined);

  const activeNav = useMemo(
    () => navigation.find((item) => item.id === activePage) ?? navigation[0]!,
    [activePage],
  );

  const clearSidebarHideTimer = () => {
    if (sidebarHideTimer.current !== undefined) {
      window.clearTimeout(sidebarHideTimer.current);
      sidebarHideTimer.current = undefined;
    }
  };

  const openSidebar = () => {
    clearSidebarHideTimer();
    setIsSidebarOpen(true);
  };

  const scheduleSidebarClose = () => {
    clearSidebarHideTimer();
    sidebarHideTimer.current = window.setTimeout(() => {
      setIsSidebarOpen(false);
      sidebarHideTimer.current = undefined;
    }, 3000);
  };

  useEffect(() => clearSidebarHideTimer, []);

  const handleThemeChange = (nextTheme: ThemeMode) => {
    setTheme(nextTheme);

    const url = new URL(window.location.href);
    if (nextTheme === "night") {
      url.searchParams.delete("theme");
    } else {
      url.searchParams.set("theme", nextTheme);
    }
    window.history.replaceState(null, "", url);
  };

  return (
    <div className="app-shell" data-theme={theme}>
      <TopBar
        activeLabel={activeNav.label}
        theme={theme}
        onThemeChange={handleThemeChange}
      />
      <div
        className="workspace-shell"
        data-sidebar-state={isSidebarOpen ? "open" : "closed"}
      >
        <button
          className="sidebar-hot-zone"
          type="button"
          aria-label="Open project navigation"
          onClick={openSidebar}
          onFocus={openSidebar}
          onMouseEnter={openSidebar}
          onMouseLeave={scheduleSidebarClose}
        />
        <Sidebar
          activePage={activePage}
          onMouseEnter={openSidebar}
          onMouseLeave={scheduleSidebarClose}
          onNavigate={setActivePage}
        />
        <main className="main-surface" aria-labelledby="page-title">
          <PageHeader activePage={activePage} />
          <PageContent activePage={activePage} />
        </main>
      </div>
    </div>
  );
}

function TopBar({
  activeLabel,
  theme,
  onThemeChange,
}: {
  activeLabel: string;
  theme: ThemeMode;
  onThemeChange: (theme: ThemeMode) => void;
}) {
  return (
    <header className="topbar">
      <div className="brand-lockup" aria-label="SCAFFOLD">
        <div className="brand-mark">SC</div>
        <div className="brand-copy">
          <span className="brand-name">SCAFFOLD</span>
          <span className="brand-context">Aether BIM console</span>
        </div>
        <span className="topbar-tab" aria-current="page">
          {activeLabel}
        </span>
      </div>
      <label className="global-search">
        <Search aria-hidden="true" size={15} />
        <span className="sr-only">Search project</span>
        <input type="search" placeholder="Search model, docs, issues" />
      </label>
      <div className="topbar-actions">
        <div className="theme-switcher" aria-label="Theme mode">
          <button
            type="button"
            className={
              theme === "night" ? "theme-option active" : "theme-option"
            }
            aria-pressed={theme === "night"}
            onClick={() => onThemeChange("night")}
          >
            <Moon aria-hidden="true" size={14} />
            <span>Night CAD</span>
          </button>
          <button
            type="button"
            className={theme === "day" ? "theme-option active" : "theme-option"}
            aria-pressed={theme === "day"}
            onClick={() => onThemeChange("day")}
          >
            <Sun aria-hidden="true" size={14} />
            <span>Day Review</span>
          </button>
        </div>
        <button
          className="icon-button"
          type="button"
          aria-label="Notifications"
        >
          <Bell aria-hidden="true" size={16} />
        </button>
        <div className="save-state">
          <Check aria-hidden="true" size={14} />
          Static mock
        </div>
      </div>
    </header>
  );
}

function Sidebar({
  activePage,
  onMouseEnter,
  onMouseLeave,
  onNavigate,
}: {
  activePage: AppPage;
  onMouseEnter: () => void;
  onMouseLeave: () => void;
  onNavigate: (page: AppPage) => void;
}) {
  return (
    <aside
      className="sidebar-shell"
      aria-label="Project pages"
      onFocus={onMouseEnter}
      onMouseEnter={onMouseEnter}
      onMouseLeave={onMouseLeave}
    >
      <div className="rail-title">
        <PanelLeft aria-hidden="true" size={15} />
        <span>System</span>
      </div>
      <nav className="sidebar-nav">
        {navigation.map((item) => {
          const Icon = item.Icon;
          const isActive = item.id === activePage;

          return (
            <button
              key={item.id}
              type="button"
              className={isActive ? "nav-item active" : "nav-item"}
              aria-current={isActive ? "page" : undefined}
              onClick={() => onNavigate(item.id)}
            >
              <Icon aria-hidden="true" size={17} />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>
    </aside>
  );
}

function PageHeader({ activePage }: { activePage: AppPage }) {
  const copy: Record<
    AppPage,
    { eyebrow: string; title: string; body: string }
  > = {
    audit: {
      eyebrow: "Audit trail",
      title: "Versioned project history",
      body: "Every assumption, validation run, document generation, and review action is visible as an immutable project record.",
    },
    brief: {
      eyebrow: "Brief Mode",
      title: "Intake conversation to initial BIM",
      body: "Owner intent is converted into a structured, reviewable model without calling a backend service.",
    },
    canvas: {
      eyebrow: "Canvas 2D",
      title: "Model-first drawing surface",
      body: "A high-fidelity static canvas mock showing rooms, validation overlays, source status, and object properties.",
    },
    command: {
      eyebrow: "Command Center",
      title: "Current project overview",
      body: "Operational control room for phase state, quality gates, blockers, recent changes, and next actions.",
    },
    documents: {
      eyebrow: "Documents",
      title: "Generated artifacts and bundles",
      body: "Supabase/Vercel-style artifact cards for views that are generated from the model snapshot.",
    },
    handoff: {
      eyebrow: "Handoff",
      title: "Continuation source of truth",
      body: "A compact continuation console showing available docs, locked UI decisions, known gaps, and current verification status.",
    },
    validation: {
      eyebrow: "Validation",
      title: "Rule checks and review actions",
      body: "Static report surface for critical issues, discipline filters, and engineer-ready next actions.",
    },
    workflow: {
      eyebrow: "Workflow",
      title: "BIM and AI pipeline",
      body: "n8n-inspired static pipeline from brief intake through documents, with tool and context links.",
    },
  };

  return (
    <section className="page-header">
      <div>
        <p className="eyebrow">{copy[activePage].eyebrow}</p>
        <h1 id="page-title">{copy[activePage].title}</h1>
        <p>{copy[activePage].body}</p>
      </div>
      <div className="project-pill" aria-label="Project summary">
        <span>Project</span>
        <strong>House Rattanathibet v0.8</strong>
      </div>
    </section>
  );
}

function PageContent({ activePage }: { activePage: AppPage }) {
  switch (activePage) {
    case "audit":
      return <AuditPage />;
    case "brief":
      return <BriefPage />;
    case "canvas":
      return <CanvasPage />;
    case "command":
      return <CommandCenterPage />;
    case "documents":
      return <DocumentsPage />;
    case "handoff":
      return <HandoffPage />;
    case "validation":
      return <ValidationPage />;
    case "workflow":
      return <WorkflowPage />;
  }
}

function CommandCenterPage() {
  const [snapshot, setSnapshot] = useState<CommandSurfaceSnapshot | null>(null);
  const [apiState, setApiState] = useState<"mock" | "loading" | "live" | "error">(
    "mock",
  );

  useEffect(() => {
    const controller = new AbortController();
    setApiState("loading");

    fetchCommandSurfaceSnapshot(controller.signal)
      .then((nextSnapshot) => {
        if (!nextSnapshot) {
          setApiState("mock");
          return;
        }
        setSnapshot(nextSnapshot);
        setApiState("live");
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        setApiState("error");
      });

    return () => controller.abort();
  }, []);

  const activeMetrics = useMemo<Metric[]>(() => {
    if (!snapshot) {
      return commandMetrics;
    }

    return [
      {
        label: "Project status",
        value: snapshot.projectStatus,
        detail: "Loaded from backend project API",
        tone: "pass",
      },
      {
        label: "Conversations",
        value: String(snapshot.conversationCount),
        detail: "Project-scoped brief and review threads",
        tone: "info",
      },
      {
        label: "Open validation",
        value: String(snapshot.validationIssueCount),
        detail: "Validation rows returned for this project",
        tone: snapshot.validationIssueCount > 0 ? "warn" : "pass",
      },
      {
        label: "Review tasks",
        value: String(snapshot.reviewTaskCount),
        detail: `${snapshot.exportCount} exports available`,
        tone: snapshot.reviewTaskCount > 0 ? "review" : "pass",
      },
    ];
  }, [snapshot]);

  const runtimeLabel =
    apiState === "live" ? "Live API" : apiState === "error" ? "API fallback" : "Static mock";
  const runtimeTone: GateTone =
    apiState === "live" ? "pass" : apiState === "error" ? "warn" : "info";

  return (
    <div className="command-grid">
      <section className="panel phase-panel">
        <div className="panel-heading">
          <div>
            <p className="eyebrow">Active phase</p>
            <h2>{snapshot?.projectName ?? "Initial BIM review"}</h2>
          </div>
          <StatusBadge tone={runtimeTone} label={runtimeLabel} />
        </div>
        <div className="phase-track" aria-label="Phase progress">
          {["Brief", "Parser", "BIM", "Validate", "Engineer", "Docs"].map(
            (step, index) => (
              <div
                className={index < 3 ? "phase-step done" : "phase-step"}
                key={step}
              >
                <span>{index + 1}</span>
                <strong>{step}</strong>
              </div>
            ),
          )}
        </div>
        <div className="metrics-grid">
          {activeMetrics.map((metric) => (
            <MetricCard key={metric.label} metric={metric} />
          ))}
        </div>
      </section>

      <section className="panel">
        <div className="panel-heading">
          <h2>Quality gates</h2>
          <span className="panel-note">4 checks</span>
        </div>
        <div className="gate-list">
          {qualityGates.map((gate) => (
            <GateRow key={gate.label} gate={gate} />
          ))}
        </div>
      </section>

      <section className="panel blocker-panel">
        <div className="panel-heading">
          <h2>Blockers</h2>
          <StatusBadge tone="block" label="2 critical" />
        </div>
        <div className="blocker-list">
          {blockers.map((blocker) => (
            <article className="blocker-row" key={blocker.title}>
              <AlertTriangle aria-hidden="true" size={17} />
              <div>
                <strong>{blocker.title}</strong>
                <span>
                  {blocker.owner} / {blocker.severity}
                </span>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="panel">
        <div className="panel-heading">
          <h2>Recent changes</h2>
          <span className="panel-note">Last 24h</span>
        </div>
        <ol className="change-list">
          {recentChanges.map((change) => (
            <li key={change}>{change}</li>
          ))}
        </ol>
      </section>

      <section className="panel suggestions-panel">
        <div className="panel-heading">
          <h2>Next actions</h2>
          <Sparkles aria-hidden="true" size={18} />
        </div>
        <div className="suggestion-list">
          {suggestions.map((suggestion) => {
            const Icon = suggestion.Icon;
            return (
              <button
                className="suggestion-card"
                type="button"
                key={suggestion.title}
              >
                <Icon aria-hidden="true" size={18} />
                <span>
                  <strong>{suggestion.title}</strong>
                  <small>{suggestion.body}</small>
                </span>
                <ChevronRight aria-hidden="true" size={16} />
              </button>
            );
          })}
        </div>
      </section>
    </div>
  );
}

function MetricCard({ metric }: { metric: Metric }) {
  return (
    <article className={`metric-card tone-${metric.tone}`}>
      <span>{metric.label}</span>
      <strong>{metric.value}</strong>
      <small>{metric.detail}</small>
    </article>
  );
}

function GateRow({ gate }: { gate: Gate }) {
  const Icon = gate.Icon;
  return (
    <article className="gate-row">
      <div className={`gate-icon tone-${gate.tone}`}>
        <Icon aria-hidden="true" size={17} />
      </div>
      <div>
        <strong>{gate.label}</strong>
        <span>{gate.detail}</span>
      </div>
      <StatusBadge tone={gate.tone} label={gate.status} />
    </article>
  );
}

function BriefPage() {
  return (
    <div className="brief-layout">
      <section className="panel chat-panel" aria-label="Brief conversation">
        <div className="chat-message owner">
          <span>Owner</span>
          <p>
            Two floors, three bedrooms, two bathrooms, heavy kitchen, 2.5M THB
            budget, future solar.
          </p>
        </div>
        <div className="chat-message agent">
          <span>Aether</span>
          <p>
            Initial model created with 47 Thai residential defaults. I only need
            land size, occupants, and front orientation.
          </p>
          <div className="brief-stat-grid">
            {briefStats.map(([label, value]) => (
              <div key={label}>
                <span>{label}</span>
                <strong>{value}</strong>
              </div>
            ))}
          </div>
        </div>
        <form className="chat-input" aria-label="Mock brief input">
          <label className="sr-only" htmlFor="brief-input">
            Add a brief instruction
          </label>
          <input
            id="brief-input"
            type="text"
            placeholder="Ask for a model adjustment"
          />
          <button type="button" aria-label="Send brief instruction">
            <Send aria-hidden="true" size={17} />
          </button>
        </form>
      </section>

      <section
        className="panel live-preview"
        aria-labelledby="brief-preview-title"
      >
        <div className="panel-heading">
          <div>
            <p className="eyebrow">Live model preview</p>
            <h2 id="brief-preview-title">LOD 200 snapshot</h2>
          </div>
          <StatusBadge tone="info" label="Static" />
        </div>
        <MiniPlan />
      </section>
    </div>
  );
}

function CanvasPage() {
  return (
    <div className="canvas-grid-layout">
      <section className="panel tool-panel" aria-label="Canvas tools">
        <h2>Type Catalog</h2>
        {["Room", "Wall", "Door", "Window", "Sanitary", "Electrical"].map(
          (item) => (
            <button className="catalog-item" type="button" key={item}>
              <Boxes aria-hidden="true" size={16} />
              <span>{item}</span>
            </button>
          ),
        )}
      </section>
      <section className="panel canvas-panel" aria-label="2D model canvas">
        <MiniPlan large />
        <div className="canvas-overlay issue-one">Stair headroom</div>
        <div className="canvas-overlay issue-two">Setback source</div>
      </section>
      <aside
        className="panel property-panel"
        aria-label="Selected object properties"
      >
        <div className="panel-heading">
          <h2>Selected object</h2>
          <StatusBadge tone="review" label="Engineer" />
        </div>
        <PropertyRow label="Object" value="Stair core" status="confirmed" />
        <PropertyRow label="Width" value="1.10 m" status="calculated" />
        <PropertyRow label="Headroom" value="1.92 m" status="blocked" />
        <PropertyRow label="Source" value="System default" status="default" />
      </aside>
    </div>
  );
}

function WorkflowPage() {
  return (
    <section className="workflow-surface" aria-label="BIM AI workflow">
      <div className="workflow-grid-bg" aria-hidden="true" />
      <div className="workflow-nodes">
        {pipelineNodes.map((node, index) => (
          <PipelineNodeCard
            key={node.id}
            node={node}
            showConnector={index < pipelineNodes.length - 1}
          />
        ))}
      </div>
      <div className="tool-links" aria-label="Tool and context links">
        <ToolLink label="Type Catalog" value="48 mappings" />
        <ToolLink label="Rule Context" value="7 checks" />
        <ToolLink label="Document Engine" value="6 outputs" />
      </div>
    </section>
  );
}

function PipelineNodeCard({
  node,
  showConnector,
}: {
  node: PipelineNode;
  showConnector: boolean;
}) {
  const Icon = node.Icon;
  return (
    <div className="pipeline-node-wrap">
      <article className={`pipeline-node status-${node.status}`}>
        <div className="node-icon">
          <Icon aria-hidden="true" size={20} />
        </div>
        <div>
          <h2>{node.title}</h2>
          <p>{node.subtitle}</p>
        </div>
        <StatusBadge tone={nodeStatusTone(node.status)} label={node.status} />
      </article>
      {showConnector ? (
        <div className="node-connector" aria-hidden="true" />
      ) : null}
    </div>
  );
}

function ToolLink({ label, value }: { label: string; value: string }) {
  return (
    <article className="tool-link">
      <Network aria-hidden="true" size={16} />
      <span>{label}</span>
      <strong>{value}</strong>
    </article>
  );
}

function HandoffPage() {
  return (
    <div className="docs-layout">
      <aside className="docs-rail" aria-label="Handoff categories">
        <label className="docs-search">
          <Search aria-hidden="true" size={14} />
          <span className="sr-only">Search handoff docs</span>
          <input type="search" placeholder="Search docs" />
        </label>
        {handoffSections.map((section) => (
          <a href={`#${slugify(section.title)}`} key={section.title}>
            {section.title}
          </a>
        ))}
      </aside>
      <section
        className="docs-content handoff-content"
        aria-label="Source of truth"
      >
        {handoffSections.map((section) => {
          const Icon = section.Icon;
          return (
            <article
              className="doc-section handoff-section"
              id={slugify(section.title)}
              key={section.title}
            >
              <Icon aria-hidden="true" size={20} />
              <div>
                <header className="handoff-section-header">
                  <h2>{section.title}</h2>
                  <StatusBadge tone={section.tone} label={section.status} />
                </header>
                <p>{section.detail}</p>
                <ul className="handoff-points">
                  {section.items.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            </article>
          );
        })}
        <article
          className="handoff-review-panel"
          aria-labelledby="review-gate-title"
        >
          <div>
            <p className="eyebrow">Review gate truth</p>
            <h2 id="review-gate-title">Verification visibility</h2>
            <p>
              This screen must show real verification status. If a check has
              not run, the status stays pending instead of pretending it
              passed.
            </p>
          </div>
          <div className="review-gate-grid">
            {reviewGates.map((gate) => {
              const Icon = gate.Icon;
              return (
                <article className="review-gate-card" key={gate.label}>
                  <Icon aria-hidden="true" size={17} />
                  <div>
                    <strong>{gate.label}</strong>
                    <span>{gate.detail}</span>
                  </div>
                  <StatusBadge tone={gate.tone} label={gate.status} />
                </article>
              );
            })}
          </div>
        </article>
      </section>
    </div>
  );
}

function ValidationPage() {
  return (
    <div className="validation-layout">
      <section className="panel validation-summary">
        <MetricCard
          metric={{
            label: "Critical",
            value: "2",
            detail: "Blocks document release",
            tone: "block",
          }}
        />
        <MetricCard
          metric={{
            label: "Major",
            value: "3",
            detail: "Engineer review required",
            tone: "warn",
          }}
        />
        <MetricCard
          metric={{
            label: "Advisory",
            value: "12",
            detail: "Can resolve after LOD 300",
            tone: "info",
          }}
        />
      </section>
      <section className="panel issue-list">
        {[
          [
            "Stair headroom below target",
            "Cause: stair landing and ceiling plane intersect.",
            "Critical",
          ],
          [
            "South setback has weak source",
            "Cause: owner brief lacks survey confirmation.",
            "Major",
          ],
          [
            "Bathroom vent path incomplete",
            "Cause: sanitary shaft not selected on floor 2.",
            "Advisory",
          ],
        ].map(([title, body, severity]) => (
          <article className="issue-card" key={title}>
            <TriangleAlert aria-hidden="true" size={18} />
            <div>
              <strong>{title}</strong>
              <p>{body}</p>
            </div>
            <span>{severity}</span>
          </article>
        ))}
      </section>
    </div>
  );
}

function DocumentsPage() {
  return (
    <div className="artifact-browser">
      <aside className="integration-rail" aria-label="Document categories">
        <label className="docs-search">
          <Search aria-hidden="true" size={14} />
          <span className="sr-only">Search artifacts</span>
          <input type="search" placeholder="Search artifacts" />
        </label>
        {["CAD Set", "Electrical", "Sanitary", "Civil", "BOQ / Source"].map(
          (item, index) => (
            <button
              className={index === 0 ? "rail-filter active" : "rail-filter"}
              type="button"
              key={item}
            >
              {item}
            </button>
          ),
        )}
      </aside>
      <section className="artifact-grid" aria-label="Generated artifacts">
        {documentArtifacts.map((artifact) => {
          const Icon = artifact.Icon;
          return (
            <article
              className="artifact-card"
              data-format={artifact.type}
              key={artifact.title}
            >
              <div className="artifact-thumb" data-format={artifact.type}>
                <Icon aria-hidden="true" size={28} />
                <span>{artifact.type}</span>
              </div>
              <div>
                <h2>{artifact.title}</h2>
                <p>{artifact.detail}</p>
              </div>
              <div className="artifact-footer">
                <StatusBadge
                  tone={artifactTone(artifact.state)}
                  label={artifact.state}
                />
                <button type="button">Preview</button>
              </div>
            </article>
          );
        })}
      </section>
    </div>
  );
}

function AuditPage() {
  const entries = [
    ["15:42", "Aether", "Generated validation report from model v0.8"],
    ["15:36", "Owner", "Confirmed land area and orientation assumptions"],
    ["15:21", "Parser", "Mapped heavy kitchen to catalog type K-HEAVY-01"],
    ["15:04", "Engineer", "Marked stair headroom as critical review item"],
    ["14:47", "Document engine", "Queued owner concept pack regeneration"],
  ] as const;

  return (
    <section className="panel audit-panel" aria-label="Project audit timeline">
      <div className="audit-filters">
        {["All", "Model", "Validation", "Documents", "People"].map((item) => (
          <button
            className={item === "All" ? "active" : ""}
            type="button"
            key={item}
          >
            {item}
          </button>
        ))}
      </div>
      <ol className="audit-timeline">
        {entries.map(([time, actor, action]) => (
          <li key={`${time}-${actor}`}>
            <Clock3 aria-hidden="true" size={16} />
            <time>{time}</time>
            <strong>{actor}</strong>
            <span>{action}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}

function MiniPlan({ large = false }: { large?: boolean }) {
  const visibleFloors = large ? floorPlans : floorPlans.slice(0, 1);

  return (
    <div
      className={large ? "mini-plan large" : "mini-plan"}
      role="img"
      aria-label={
        large
          ? "Static multi-floor residential floor plan"
          : "Static residential floor plan"
      }
    >
      {large ? (
        <div className="drawing-sheet" data-floor-count={visibleFloors.length}>
          <div className="floor-stack" data-count={visibleFloors.length}>
            {visibleFloors.map((floor) => (
              <FloorPlate floor={floor} key={floor.name} />
            ))}
          </div>
        </div>
      ) : (
        <FloorPlate floor={visibleFloors[0]!} />
      )}
    </div>
  );
}

function FloorPlate({ floor }: { floor: FloorPlan }) {
  return (
    <div className="floor-plate">
      <div className="plan-grid" aria-hidden="true" />
      <div className="floor-label">
        <span>{floor.name}</span>
        <strong>{floor.status}</strong>
      </div>
      {floor.rooms.map((room) => (
        <div
          className={`plan-room ${room.tone}`}
          key={`${floor.name}-${room.label}`}
          style={room.bounds}
        >
          {room.label}
          <strong>{room.meta}</strong>
        </div>
      ))}
      <div className="stair-core" style={floor.stair.bounds}>
        {floor.stair.label}
      </div>
    </div>
  );
}

function PropertyRow({
  label,
  value,
  status,
}: {
  label: string;
  value: string;
  status: "confirmed" | "calculated" | "blocked" | "default";
}) {
  return (
    <div className="property-row">
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{status}</small>
    </div>
  );
}

function StatusBadge({ tone, label }: { tone: GateTone; label: string }) {
  return <span className={`status-badge tone-${tone}`}>{label}</span>;
}

function nodeStatusTone(status: NodeStatus): GateTone {
  if (status === "done") {
    return "pass";
  }
  if (status === "active") {
    return "info";
  }
  if (status === "review") {
    return "review";
  }
  return "warn";
}

function artifactTone(state: string): GateTone {
  if (state === "Fresh" || state === "Locked") {
    return "pass";
  }
  if (state === "Needs update" || state === "Preliminary") {
    return "warn";
  }
  return "info";
}

function slugify(value: string): string {
  return value.toLowerCase().replace(/\s+/g, "-");
}
