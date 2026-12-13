import {
  Archive,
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
  Database,
  FileCheck2,
  FileText,
  FolderOpen,
  Home,
  KeyRound,
  LayoutDashboard,
  LogOut,
  MessageSquareText,
  Moon,
  Network,
  PanelLeft,
  PenTool,
  Plus,
  Search,
  ShieldCheck,
  Sparkles,
  Sun,
  TerminalSquare,
  TriangleAlert,
  UserCircle,
  type LucideIcon,
} from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Component,
  lazy,
  type FormEvent,
  type ReactNode,
  Suspense,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  engineerReviewText,
  humanKey,
} from "./components/BriefMode/briefMappingAdapter";
import {
  GENERATE_ALL_CODES,
  downloadBlob,
} from "./components/documentsCatalog";
import { CreateProjectPanel } from "./components/CreateProjectPanel";
import ProjectCodeRedirect from "./components/ProjectCodeRedirect";
import {
  Link,
  Navigate,
  NavLink,
  Route,
  Routes,
  useLocation,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";

const LazyCanvasPage = lazy(() => import("./components/Canvas2D/CanvasPage"));
const LazyBriefChat = lazy(() => import("./components/BriefMode/BriefChat"));
const LazyDocumentsPage = lazy(() => import("./components/DocumentsPage"));
const ProjectPickerPage = lazy(() =>
  import("./components/ProjectPickerPage").then((m) => ({
    default: m.ProjectPickerPage,
  })),
);

class CanvasErrorBoundary extends Component<
  { children: ReactNode },
  { hasError: boolean; error: Error | null }
> {
  state: { hasError: boolean; error: Error | null } = {
    hasError: false,
    error: null,
  };
  static getDerivedStateFromError = (error: Error) => ({
    hasError: true,
    error,
  });
  componentDidCatch(error: Error, info: React.ErrorInfo) {
    console.error("[CanvasErrorBoundary]", error, info.componentStack);
  }
  render() {
    if (this.state.hasError) {
      return (
        <FullPageStatus
          label={`ไม่สามารถโหลด Canvas ได้ — ${this.state.error?.message ?? "unknown error"}`}
        />
      );
    }
    return this.props.children;
  }
}
import {
  archiveProject,
  fetchAiQuota,
  draftRegions,
  type DraftRegion,
  fetchCatalogEntries,
  fetchPreliminaryPrices,
  fetchCommandSurfaceSnapshot,
  fetchCurrentUser,
  fetchEngineerReview,
  fetchProject,
  fetchProjectSchedule,
  fetchProjectSurfaceSnapshot,
  fetchProjects,
  loginUser,
  logoutUser,
  refreshSession,
  registerUser,
  revokeSignOff,
  signOffDisciplines,
  downloadProjectPackage,
  packageDownloadError,
  type AiQuota,
  type CatalogEntryRead,
  type CommandSurfaceSnapshot,
  type CurrentUser,
  type DisciplineReviewStatus,
  type ProjectScheduleRow,
} from "./services/scaffoldApi";
import { useAuthStore } from "./stores/authStore";

type AppPage =
  | "command"
  | "brief"
  | "canvas"
  | "workflow"
  | "handoff"
  | "schedule"
  | "engineerReview"
  | "validation"
  | "documents"
  | "audit";

type ShellPage = AppPage | "dashboard" | "catalog" | "project";
type ThemeMode = "night" | "day";
type GateTone = "pass" | "warn" | "block" | "review" | "info";
type NodeStatus = "done" | "active" | "review" | "queued";

interface NavItem {
  id: ShellPage;
  label: string;
  path: string;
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

const navigation: NavItem[] = [
  { id: "dashboard", label: "แดชบอร์ด", path: "/", Icon: LayoutDashboard },
  { id: "catalog", label: "แค็ตตาล็อก", path: "/catalog", Icon: Database },
  {
    id: "command",
    label: "ศูนย์ควบคุม",
    path: "/command",
    Icon: TerminalSquare,
  },
  { id: "brief", label: "Brief Mode", path: "/brief", Icon: MessageSquareText },
  { id: "canvas", label: "Canvas 2D", path: "/canvas", Icon: PenTool },
  {
    id: "validation",
    label: "Validation",
    path: "/validation",
    Icon: ClipboardCheck,
  },
  { id: "documents", label: "Documents", path: "/documents", Icon: FileText },
];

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

const DISCIPLINE_LABELS: Record<string, string> = {
  architecture: "Architecture",
  electrical: "Electrical",
  sanitary: "Sanitary / Plumbing",
  civil: "Structure / Civil",
};

function deriveOverallBadge(disciplines: DisciplineReviewStatus[]): {
  tone: GateTone;
  label: string;
} {
  if (disciplines.length === 0) {
    return { tone: "info", label: "No data" };
  }
  if (disciplines.every((d) => d.status === "signed")) {
    return { tone: "pass", label: "Signed" };
  }
  if (disciplines.some((d) => d.status === "blocked")) {
    return { tone: "block", label: "Blocked" };
  }
  if (disciplines.some((d) => d.status === "incomplete")) {
    return { tone: "warn", label: "Incomplete" };
  }
  return { tone: "review", label: "For Review" };
}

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

function getInitialTheme(): ThemeMode {
  if (typeof window === "undefined") {
    return "night";
  }

  return new URLSearchParams(window.location.search).get("theme") === "day"
    ? "day"
    : "night";
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<AuthPage mode="login" />} />
      <Route path="/register" element={<AuthPage mode="register" />} />
      <Route element={<RequireAuth />}>
        <Route path="/" element={<WorkspaceShell />} />
        <Route path="/catalog" element={<WorkspaceShell />} />
        <Route path="/projects/:projectId" element={<WorkspaceShell />} />
        {/* UX #5: friendly entry URL — /p/:code redirects to the canonical route */}
        <Route path="/p/:projectCode" element={<ProjectCodeRedirect />} />
        <Route path="/projects/:projectId/brief" element={<WorkspaceShell />} />
        <Route
          path="/projects/:projectId/canvas"
          element={<WorkspaceShell />}
        />
        <Route
          path="/projects/:projectId/documents"
          element={<WorkspaceShell />}
        />
        <Route
          path="/projects/:projectId/schedule"
          element={<WorkspaceShell />}
        />
        <Route
          path="/projects/:projectId/engineer/review"
          element={<WorkspaceShell />}
        />
        <Route path="/command" element={<WorkspaceShell />} />
        <Route path="/brief" element={<WorkspaceShell />} />
        <Route path="/canvas" element={<WorkspaceShell />} />
        <Route
          path="/architecture"
          element={<Navigate to="/canvas" replace />}
        />
        <Route path="/handoff" element={<WorkspaceShell />} />
        <Route path="/validation" element={<WorkspaceShell />} />
        <Route path="/documents" element={<WorkspaceShell />} />
        <Route path="/audit" element={<WorkspaceShell />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

function RequireAuth() {
  const accessToken = useAuthStore((state) => state.accessToken);
  const setAccessToken = useAuthStore((state) => state.setAccessToken);
  const setUser = useAuthStore((state) => state.setUser);
  const clearAuth = useAuthStore((state) => state.clearAuth);

  const refreshQuery = useQuery({
    enabled: !accessToken,
    queryFn: refreshSession,
    queryKey: ["auth", "refresh"],
    retry: false,
  });
  const meQuery = useQuery({
    enabled: Boolean(accessToken),
    queryFn: fetchCurrentUser,
    queryKey: ["me"],
  });

  useEffect(() => {
    if (refreshQuery.data?.access_token) {
      setAccessToken(refreshQuery.data.access_token);
    }
  }, [refreshQuery.data, setAccessToken]);

  useEffect(() => {
    if (meQuery.data) {
      setUser(meQuery.data);
    }
  }, [meQuery.data, setUser]);

  useEffect(() => {
    if (meQuery.isError) {
      clearAuth();
    }
  }, [clearAuth, meQuery.isError]);

  if (!accessToken && refreshQuery.isPending) {
    return <FullPageStatus label="กำลังตรวจ session" />;
  }

  if (!accessToken && refreshQuery.isError) {
    return <Navigate to="/login" replace />;
  }

  if (accessToken && meQuery.isPending) {
    return <FullPageStatus label="กำลังโหลดบัญชี" />;
  }

  if (accessToken && meQuery.isError) {
    return <Navigate to="/login" replace />;
  }

  return <WorkspaceShell />;
}

const LAST_PROJECT_STORAGE_KEY = "scaffold.activeProjectId.v1";

function WorkspaceShell() {
  const location = useLocation();
  const navigate = useNavigate();
  const { projectId: routeProjectId } = useParams();
  const queryClient = useQueryClient();
  const user = useAuthStore((state) => state.user);
  const clearAuth = useAuthStore((state) => state.clearAuth);
  const activePage = useMemo(
    () => getActivePage(location.pathname),
    [location.pathname],
  );
  const [theme, setTheme] = useState<ThemeMode>(getInitialTheme);
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);
  const [globalSearch, setGlobalSearch] = useState("");
  const sidebarHideTimer = useRef<number | undefined>(undefined);

  useEffect(() => {
    if (routeProjectId && typeof window !== "undefined") {
      try {
        window.sessionStorage.setItem(LAST_PROJECT_STORAGE_KEY, routeProjectId);
      } catch {
        // Ignore storage quota errors in restricted browsers.
      }
    }
  }, [routeProjectId]);

  const rememberedProjectId = useMemo(() => {
    if (routeProjectId) {
      return routeProjectId;
    }
    if (typeof window === "undefined") {
      return null;
    }
    try {
      return window.sessionStorage.getItem(LAST_PROJECT_STORAGE_KEY);
    } catch {
      return null;
    }
  }, [routeProjectId]);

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

  const logoutMutation = useMutation({
    mutationFn: logoutUser,
    onSettled: () => {
      clearAuth();
      queryClient.clear();
      navigate("/login", { replace: true });
    },
  });

  const handleGlobalSearchSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmed = globalSearch.trim();
    if (!trimmed) {
      return;
    }
    navigate(`/catalog?q=${encodeURIComponent(trimmed)}`);
  };

  return (
    <div className="app-shell" data-theme={theme}>
      <TopBar
        activeLabel={activeNav.label}
        theme={theme}
        searchValue={globalSearch}
        onSearchChange={setGlobalSearch}
        onSearchSubmit={handleGlobalSearchSubmit}
        onThemeChange={handleThemeChange}
        onLogout={() => logoutMutation.mutate()}
        user={user}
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
          activeProjectId={rememberedProjectId}
          onMouseEnter={openSidebar}
          onMouseLeave={scheduleSidebarClose}
        />
        <main className="main-surface" aria-labelledby="page-title">
          <PageHeader activePage={activePage} projectId={routeProjectId} />
          <PageContent activePage={activePage} />
        </main>
      </div>
    </div>
  );
}

function FullPageStatus({ label }: { label: string }) {
  return (
    <div className="auth-shell" data-testid="full-page-status">
      <div className="auth-card auth-card-compact">
        <div className="brand-mark">SC</div>
        <p className="eyebrow">SCAFFOLD</p>
        <h1>{label}</h1>
      </div>
    </div>
  );
}

function TopBar({
  activeLabel,
  user,
  theme,
  searchValue,
  onSearchChange,
  onSearchSubmit,
  onLogout,
  onThemeChange,
}: {
  activeLabel: string;
  user: CurrentUser | null;
  theme: ThemeMode;
  searchValue: string;
  onSearchChange: (value: string) => void;
  onSearchSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onLogout: () => void;
  onThemeChange: (theme: ThemeMode) => void;
}) {
  return (
    <header className="topbar">
      <div className="brand-lockup" aria-label="SCAFFOLD">
        <div className="brand-mark">SC</div>
        <div className="brand-copy">
          <span className="brand-name">SCAFFOLD</span>
          <span className="brand-context">Residential BIM Workspace</span>
        </div>
        <span className="topbar-tab" aria-current="page">
          {activeLabel}
        </span>
      </div>
      <form className="global-search" onSubmit={onSearchSubmit}>
        <Search aria-hidden="true" size={15} />
        <span className="sr-only">ค้นหาวัสดุและแค็ตตาล็อก</span>
        <input
          type="search"
          placeholder="ค้นหาวัสดุ, ผนัง, สุขภัณฑ์ในแค็ตตาล็อก..."
          value={searchValue}
          onChange={(event) => onSearchChange(event.target.value)}
        />
      </form>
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
        <div className="user-chip" aria-label="Current user">
          <UserCircle aria-hidden="true" size={16} />
          <span>{user?.display_name ?? "กำลังโหลด"}</span>
        </div>
        <button
          className="icon-button"
          type="button"
          aria-label="ออกจากระบบ"
          onClick={onLogout}
        >
          <LogOut aria-hidden="true" size={16} />
        </button>
        <div className="save-state">
          <Check aria-hidden="true" size={14} />
          API ready
        </div>
      </div>
    </header>
  );
}

function Sidebar({
  activePage,
  activeProjectId,
  onMouseEnter,
  onMouseLeave,
}: {
  activePage: ShellPage;
  activeProjectId: string | null;
  onMouseEnter: () => void;
  onMouseLeave: () => void;
}) {
  const resolvePath = (item: NavItem): string => {
    if (
      activeProjectId &&
      (item.id === "brief" || item.id === "canvas" || item.id === "documents")
    ) {
      return `/projects/${activeProjectId}/${item.id}`;
    }
    return item.path;
  };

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
        <span>เมนูหลัก</span>
      </div>
      <nav className="sidebar-nav">
        {navigation.map((item) => {
          const Icon = item.Icon;
          const isActive =
            item.id === activePage ||
            (activePage === "project" && item.id === "dashboard");

          return (
            <NavLink
              key={item.id}
              to={resolvePath(item)}
              className={isActive ? "nav-item active" : "nav-item"}
              aria-current={isActive ? "page" : undefined}
            >
              <Icon aria-hidden="true" size={17} />
              <span>{item.label}</span>
            </NavLink>
          );
        })}
      </nav>
    </aside>
  );
}

function PageHeader({
  activePage,
  projectId,
}: {
  activePage: ShellPage;
  projectId?: string;
}) {
  const projectQuery = useQuery({
    enabled: Boolean(projectId),
    queryFn: ({ signal }) => fetchProject(projectId!, signal),
    queryKey: ["project", projectId],
  });
  const projectsQuery = useQuery({
    enabled: !projectId,
    queryFn: ({ signal }) => fetchProjects(signal),
    queryKey: ["projects"],
  });
  const activeProject = projectQuery.data ?? null;
  const projectCount = projectsQuery.data?.items.length ?? 0;

  const copy: Record<
    ShellPage,
    { eyebrow: string; title: string; body: string }
  > = {
    dashboard: {
      eyebrow: "Dashboard",
      title: "ภาพรวมโปรเจกต์และ session",
      body: "ศูนย์เริ่มงานสำหรับดูโปรเจกต์ล่าสุด quota การใช้ AI และทางลัดไปยังรายละเอียดโปรเจกต์",
    },
    catalog: {
      eyebrow: "Type Catalog",
      title: "วัสดุและอุปกรณ์",
      body: "ค้นรหัสสินค้า 16 หลักจากบัญชีหลัก หรือเลือกดูราคาอ้างอิงตามภูมิภาคสำหรับแบบร่าง",
    },
    project: {
      eyebrow: "Project detail",
      title: "รายละเอียดโปรเจกต์และพื้นผิวงาน",
      body: "รวมสถานะโปรเจกต์ เอกสาร ตารางห้อง การตรวจวิศวกร และทางลัดเข้าสู่ Brief Mode / Canvas 2D",
    },
    schedule: {
      eyebrow: "Schedule",
      title: "ตารางห้องและความพร้อมเอกสาร",
      body: "ตารางห้อง ชั้น สาขางาน และสถานะความพร้อมในการออกเอกสารจากแบบจำลองจริง",
    },
    engineerReview: {
      eyebrow: "Engineer review",
      title: "การตรวจรับรองโดยวิศวกร",
      body: "ตรวจประเด็นค้าง เอกสารที่ต้องออก เลขใบอนุญาต และสถานะการลงนามแยกตามสาขางาน",
    },
    audit: {
      eyebrow: "Audit trail",
      title: "ประวัติการเปลี่ยนแปลงโครงการ",
      body: "บันทึกสถานะโครงการ การตรวจสอบ และการสร้างเอกสาร",
    },
    brief: {
      eyebrow: "Brief Mode",
      title: "คุยความต้องการบ้านเพื่อสร้างแบบจำลอง BIM",
      body: "พิมพ์ความต้องการเป็นภาษาไทย ระบบจะแปลงเป็นพารามิเตอร์ BIM และแสดงตัวอย่างผังให้ตรวจทันที",
    },
    canvas: {
      eyebrow: "Canvas 2D",
      title: "ผังอาคาร 2 มิติจากแบบจำลอง",
      body: "ดูแปลนพื้นแต่ละชั้น แยกหมวดงานสถาปัตย์ ไฟฟ้า สุขาภิบาล โครงสร้าง และคุณสมบัติรายห้อง",
    },
    command: {
      eyebrow: "Command Center",
      title: "ศูนย์ควบคุมสถานะงาน",
      body: "ติดตามสถานะโปรเจกต์ล่าสุด ความพร้อมเอกสาร ประเด็นตรวจสอบ และทางลัดไปทำงานต่อ",
    },
    documents: {
      eyebrow: "Documents",
      title: "ศูนย์รวมเอกสารและไฟล์ 3D",
      body: `สร้างเอกสารครบ ${GENERATE_ALL_CODES.length} รายการ ดาวน์โหลดชุดเอกสาร และส่งออกโมเดล 3D (IFC4) สำหรับ Lapin`,
    },
    handoff: {
      eyebrow: "Handoff",
      title: "Continuation source of truth",
      body: "Developer documentation and verification summary.",
    },
    validation: {
      eyebrow: "Validation",
      title: "สถานะการตรวจสอบวิศวกรรม",
      body: "ตรวจประเด็นค้างของแต่ละสาขางานและความพร้อมของเอกสารก่อนลงนามรับรอง",
    },
    workflow: {
      eyebrow: "Workflow",
      title: "BIM and AI pipeline",
      body: "ลำดับการทำงานตั้งแต่ Brief Mode จนถึงการออกเอกสารก่อสร้างและโมเดล 3D",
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
        <span>{activeProject ? "โปรเจกต์ที่กำลังเปิด" : "พื้นที่ทำงาน"}</span>
        <strong>
          {activeProject
            ? activeProject.name
            : projectId
              ? "กำลังโหลดโปรเจกต์..."
              : projectCount > 0
                ? `${projectCount} โปรเจกต์ในระบบ`
                : "ยังไม่ได้เลือกโปรเจกต์"}
        </strong>
      </div>
    </section>
  );
}

function PageContent({ activePage }: { activePage: ShellPage }) {
  const { projectId } = useParams();

  switch (activePage) {
    case "audit":
      return <AuditPage />;
    case "brief":
      if (!projectId) {
        return (
          <Suspense fallback={<FullPageStatus label="กำลังโหลด" />}>
            <ProjectPickerPage target="brief" />
          </Suspense>
        );
      }
      return (
        <Suspense fallback={<FullPageStatus label="กำลังโหลด Brief Mode" />}>
          <LazyBriefChat projectId={projectId} />
        </Suspense>
      );
    case "catalog":
      return <CatalogPage />;
    case "canvas":
      if (!projectId) {
        return (
          <Suspense fallback={<FullPageStatus label="กำลังโหลด" />}>
            <ProjectPickerPage target="canvas" />
          </Suspense>
        );
      }
      return (
        <CanvasErrorBoundary>
          <Suspense fallback={<FullPageStatus label="กำลังโหลด Canvas" />}>
            <LazyCanvasPage projectId={projectId} />
          </Suspense>
        </CanvasErrorBoundary>
      );
    case "command":
      return <CommandCenterPage />;
    case "dashboard":
      return <DashboardPage />;
    case "documents":
      if (!projectId) {
        return (
          <Suspense fallback={<FullPageStatus label="กำลังโหลด" />}>
            <ProjectPickerPage target="documents" />
          </Suspense>
        );
      }
      return (
        <Suspense fallback={<FullPageStatus label="Loading Documents" />}>
          <LazyDocumentsPage projectId={projectId} />
        </Suspense>
      );
    case "handoff":
      return <HandoffPage />;
    case "project":
      return <ProjectDetailPage />;
    case "schedule":
      return <SchedulePage />;
    case "engineerReview":
      return <EngineerReviewPage />;
    case "validation":
      return <ValidationPage />;
    case "workflow":
      return <WorkflowPage />;
  }
}

function AuthPage({ mode }: { mode: "login" | "register" }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const setAccessToken = useAuthStore((state) => state.setAccessToken);
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [totpCode, setTotpCode] = useState("");

  const authMutation = useMutation({
    mutationFn: async () => {
      if (mode === "register") {
        await registerUser({
          display_name: displayName,
          email,
          password,
        });
      }
      return loginUser({
        email,
        password,
        totp_code: totpCode || undefined,
      });
    },
    onSuccess: async (response) => {
      setAccessToken(response.access_token);
      await queryClient.invalidateQueries({ queryKey: ["me"] });
      navigate("/", { replace: true });
    },
  });

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    authMutation.mutate();
  };

  return (
    <div className="auth-shell">
      <section className="auth-card" aria-labelledby="auth-title">
        <div className="auth-brand-row">
          <div className="brand-mark">SC</div>
          <div>
            <p className="eyebrow">SCAFFOLD</p>
            <h1 id="auth-title">
              {mode === "login"
                ? "เข้าสู่ระบบ workspace"
                : "สร้างบัญชี workspace"}
            </h1>
          </div>
        </div>
        <form className="auth-form" onSubmit={handleSubmit}>
          {mode === "register" ? (
            <label>
              ชื่อที่แสดง
              <input
                autoComplete="name"
                minLength={1}
                onChange={(event) => setDisplayName(event.target.value)}
                required
                value={displayName}
              />
            </label>
          ) : null}
          <label>
            อีเมล
            <input
              autoComplete="email"
              onChange={(event) => setEmail(event.target.value)}
              required
              type="email"
              value={email}
            />
          </label>
          <label>
            รหัสผ่าน
            <input
              autoComplete={
                mode === "login" ? "current-password" : "new-password"
              }
              minLength={8}
              onChange={(event) => setPassword(event.target.value)}
              required
              type="password"
              value={password}
            />
          </label>
          {mode === "login" ? (
            <label>
              TOTP ถ้ามี
              <input
                inputMode="numeric"
                maxLength={6}
                onChange={(event) => setTotpCode(event.target.value)}
                pattern="[0-9]{6}"
                value={totpCode}
              />
            </label>
          ) : null}
          {authMutation.isError ? (
            <p className="auth-error" role="alert">
              {authMutation.error instanceof Error
                ? authMutation.error.message
                : "เข้าสู่ระบบไม่สำเร็จ"}
            </p>
          ) : null}
          <button
            className="primary-action"
            disabled={authMutation.isPending}
            type="submit"
          >
            <KeyRound aria-hidden="true" size={17} />
            {authMutation.isPending
              ? "กำลังตรวจสอบ"
              : mode === "login"
                ? "เข้าสู่ระบบ"
                : "สร้างบัญชีและเข้าใช้งาน"}
          </button>
        </form>
        <p className="auth-switch">
          {mode === "login" ? "ยังไม่มีบัญชี?" : "มีบัญชีแล้ว?"}{" "}
          <Link to={mode === "login" ? "/register" : "/login"}>
            {mode === "login" ? "สร้างบัญชี" : "เข้าสู่ระบบ"}
          </Link>
        </p>
      </section>
    </div>
  );
}

function DashboardPage() {
  const user = useAuthStore((state) => state.user);
  const queryClient = useQueryClient();
  const projectsQuery = useQuery({
    queryFn: ({ signal }) => fetchProjects(signal),
    queryKey: ["projects"],
  });
  const quotaQuery = useQuery({
    queryFn: ({ signal }) => fetchAiQuota(signal),
    queryKey: ["ai", "quota"],
  });
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [archiveError, setArchiveError] = useState<string | null>(null);

  const archiveMutation = useMutation({
    mutationFn: archiveProject,
    onError: (error: Error) => {
      setArchiveError(error.message || "Archive failed");
    },
    onSuccess: async () => {
      setArchiveError(null);
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  const handleArchiveProject = (project: { id: string; name: string }) => {
    const ok = window.confirm(
      `Archive project "${project.name}"? It will disappear from active project lists, but audit evidence is retained.`,
    );
    if (!ok) {
      return;
    }
    archiveMutation.mutate(project.id);
  };

  const projects = projectsQuery.data?.items ?? [];
  const quota = quotaQuery.data;

  return (
    <div className="dashboard-grid">
      <section className="panel dashboard-hero">
        <div>
          <p className="eyebrow">Session</p>
          <h2>{user?.display_name ?? "SCAFFOLD user"}</h2>
          <p>
            Role: {user?.roles.join(", ") || "กำลังโหลด"} / วันที่{" "}
            {formatDate(new Date().toISOString())}
          </p>
        </div>
        <div style={{ display: "flex", gap: 12, alignItems: "flex-start" }}>
          <AiQuotaMeter quota={quota} />
        </div>
      </section>

      <section className="panel project-list-panel">
        <div className="panel-heading">
          <h2>โปรเจกต์ล่าสุด</h2>
          <span className="panel-note">
            {projectsQuery.isLoading ? "Loading" : `${projects.length} รายการ`}
          </span>
        </div>
        {projectsQuery.isError ? (
          <DataState label="โหลดโปรเจกต์ไม่สำเร็จ" tone="warn" />
        ) : showCreateForm ? (
          <CreateProjectPanel
            targetRoute="brief"
            onClose={() => setShowCreateForm(false)}
          />
        ) : (
          <>
            {projects.length === 0 ? (
              <DataState label="ยังไม่มีโปรเจกต์ใน backend" tone="info" />
            ) : (
              <div className="project-card-list">
                {projects.map((project) => (
                  <article
                    className="project-card project-card-with-actions"
                    key={project.id}
                    data-testid={`dashboard-project-card-${project.id}`}
                  >
                    <Link
                      className="project-card-main"
                      to={`/projects/${project.id}`}
                    >
                      <FolderOpen aria-hidden="true" size={18} />
                      <span>
                        <strong>{project.name}</strong>
                        <small>
                          {project.code} / {project.status} /{" "}
                          {formatDate(project.updated_at)}
                        </small>
                      </span>
                      <ChevronRight aria-hidden="true" size={16} />
                    </Link>
                    <button
                      className="project-archive-button"
                      type="button"
                      data-testid={`dashboard-archive-project-${project.id}`}
                      aria-label={`Archive project ${project.name}`}
                      disabled={archiveMutation.isPending}
                      onClick={() => handleArchiveProject(project)}
                    >
                      <Archive aria-hidden="true" size={15} />
                      <span>Archive</span>
                    </button>
                  </article>
                ))}
              </div>
            )}
            {archiveError ? (
              <p className="field-error" role="alert">
                {archiveError}
              </p>
            ) : null}
            <button
              className="primary-action"
              type="button"
              data-testid="dashboard-create-project-button"
              onClick={() => setShowCreateForm(true)}
              style={{ marginTop: 12 }}
            >
              <Plus aria-hidden="true" size={17} />
              สร้างโปรเจกต์
            </button>
          </>
        )}
      </section>

      <section className="panel">
        <div className="panel-heading">
          <h2>ทางลัด workspace</h2>
          <span className="panel-note">Protected routes</span>
        </div>
        <div className="quick-action-grid">
          <Link className="quick-action" to="/catalog">
            <Database aria-hidden="true" size={18} />
            <span>เปิด Type Catalog</span>
          </Link>
          <Link className="quick-action" to="/brief">
            <MessageSquareText aria-hidden="true" size={18} />
            <span>Brief Mode</span>
          </Link>
          <Link className="quick-action" to="/validation">
            <ClipboardCheck aria-hidden="true" size={18} />
            <span>Validation</span>
          </Link>
        </div>
      </section>
    </div>
  );
}

/**
 * Check if a catalog entry looks like a fixture/test/rough row.
 * Rough rows are pushed later in the display order (not hidden).
 */
function isRoughCatalogEntry(entry: CatalogEntryRead): boolean {
  const code = entry.code?.toUpperCase() ?? "";
  // Fixture/Test codes or names containing test-like patterns
  if (code.startsWith("FIXT-") || code.startsWith("TEST-")) {
    return true;
  }
  if (/Fixture\s+[A-Z]/i.test(entry.name)) {
    return true;
  }
  return false;
}

/**
 * Sanitize a catalog display string:
 * - Convert digit??digit to digit×digit (e.g. 900??2100 → 900×2100)
 * - Keep other content intact
 */
function sanitizeCatalogText(text: string): string {
  return text.replace(/(\d)\?\?(\d)/g, "$1×$2");
}

/**
 * Build a safe display description for a catalog entry.
 * Falls back to English when the original is null or empty.
 */
function displayCatalogDescription(entry: CatalogEntryRead): string {
  if (entry.description && entry.description.trim().length > 0) {
    return sanitizeCatalogText(entry.description);
  }
  return "Description pending";
}

function PreliminaryCatalogPanel({ query }: { query: string }) {
  const [region, setRegion] = useState<DraftRegion>("central_bkk");
  const prices = useQuery({
    queryFn: ({ signal }) => fetchPreliminaryPrices(region, signal),
    queryKey: ["catalog", "preliminary", region],
  });
  const book = prices.data;
  const needle = query.trim().toLowerCase();
  const rows = book?.items.filter((row) =>
    [row.name, row.code, row.display_unit, row.source]
      .join(" ")
      .toLowerCase()
      .includes(needle),
  );
  const amount = (value: number, digits = 2) =>
    value.toLocaleString("th-TH", {
      minimumFractionDigits: 2,
      maximumFractionDigits: digits,
    });
  return (
    <section
      className="panel catalog-reference"
      aria-label="ราคาอ้างอิงแบบร่าง"
    >
      <div className="catalog-stats">
        <label>
          ภูมิภาคสำหรับเทียบราคา{" "}
          <select
            value={region}
            onChange={(event) => setRegion(event.target.value as DraftRegion)}
          >
            {(Object.keys(draftRegions) as DraftRegion[]).map((key) => (
              <option value={key} key={key}>
                {draftRegions[key]}
              </option>
            ))}
          </select>
        </label>
        <StatusBadge tone="warn" label="ราคาประมาณ · ไม่รวม VAT" />
      </div>
      {prices.isError ? (
        <DataState label="ตรวจสอบบัญชีราคาอ้างอิงไม่สำเร็จ" tone="warn" />
      ) : !book || !rows ? (
        <DataState label="กำลังโหลดราคาอ้างอิง" tone="info" />
      ) : (
        <>
          <p aria-live="polite">
            {rows.length} จาก {book.items.length} รายการ · ฐานกรุงเทพฯ ไตรมาส 2
            ปี 2569 · วัสดุ ×{book.material_factor} · ค่าแรง ×
            {book.labor_factor}
          </p>
          <p>
            ราคาเป็นบาทต่อหน่วย คูณปัจจัยรายภาคแล้ว
            ใช้เทียบเฉพาะรายการที่ขาดราคาและตรงสเปก แยกจากยอดอนุมัติ
          </p>
          {rows.length === 0 ? (
            <DataState label="ไม่พบราคาอ้างอิงที่ตรงกับคำค้น" tone="info" />
          ) : (
            <div
              className="catalog-reference-scroll"
              tabIndex={0}
              role="region"
              aria-label="ตารางราคาวัสดุและค่าแรง"
            >
              <table>
                <thead>
                  <tr>
                    <th scope="col">รายการ</th>
                    <th scope="col">หน่วย</th>
                    <th scope="col">วัสดุ</th>
                    <th scope="col">ค่าแรง</th>
                    <th scope="col">รวม</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr key={row.code}>
                      <th scope="row">
                        {row.name}
                        {row.addendum ? " · รายการเสริม" : ""}
                        <details>
                          <summary>ที่มาและรหัสอ้างอิง</summary>
                          {row.source} · {row.code} · {book.version} ·{" "}
                          {book.origin === "bundled"
                            ? "ไฟล์อ้างอิงโครงการ"
                            : "บัญชีร่างในฐานข้อมูล"}
                        </details>
                      </th>
                      <td data-label="หน่วย">{row.display_unit}</td>
                      <td data-label="วัสดุ">{amount(row.material_thb, 4)}</td>
                      <td data-label="ค่าแรง">{amount(row.labor_thb, 4)}</td>
                      <td data-label="รวม">
                        <strong>{amount(row.total_thb)}</strong>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  );
}

function CatalogPage() {
  const [showReference, setShowReference] = useState(false);
  const [searchParams, setSearchParams] = useSearchParams();
  const query = searchParams.get("q") ?? "";
  const code = /^\d{16}$/.test(query.trim()) ? query.trim() : undefined;
  const catalogQuery = useQuery({
    enabled: !showReference,
    queryFn: ({ signal }) => fetchCatalogEntries(signal, code),
    queryKey: ["catalog", "entries", code],
  });
  const catalogEntries = catalogQuery.data?.items;

  const { sortedEntries, roughCount } = useMemo(() => {
    const entries = catalogEntries ?? [];
    const good: CatalogEntryRead[] = [];
    const rough: CatalogEntryRead[] = [];
    for (const entry of entries) {
      if (isRoughCatalogEntry(entry)) {
        rough.push(entry);
      } else {
        good.push(entry);
      }
    }
    return {
      sortedEntries: [...good, ...rough],
      roughCount: rough.length,
    };
  }, [catalogEntries]);

  const filteredEntries = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) {
      return sortedEntries;
    }
    if (code) return sortedEntries.filter((entry) => entry.code === code);
    return sortedEntries.filter((entry) =>
      [
        entry.display_name,
        entry.display_unit,
        entry.display_group,
        entry.name,
        entry.code,
        entry.kind,
        entry.discipline,
        sanitizeCatalogText(entry.description ?? ""),
      ]
        .join(" ")
        .toLowerCase()
        .includes(needle),
    );
  }, [sortedEntries, query, code]);

  const handleSearch = (value: string) => {
    if (!value) {
      setSearchParams({});
      return;
    }
    setSearchParams({ q: value });
  };

  return (
    <div className="catalog-layout">
      <section className="panel catalog-toolbar">
        <label className="docs-search">
          <Search aria-hidden="true" size={15} />
          <span className="sr-only">ค้นหา catalog</span>
          <input
            onChange={(event) => handleSearch(event.target.value)}
            placeholder={
              showReference
                ? "ชื่อวัสดุ รุ่น หรือรหัสอ้างอิง"
                : "ค้นชื่อในหน้านี้ หรือใส่รหัส 16 หลักเพื่อค้นทั้งบัญชี"
            }
            type="search"
            value={query}
          />
        </label>
        <div className="catalog-stats">
          <button
            type="button"
            className="brief-preset-chip"
            aria-pressed={!showReference}
            onClick={() => setShowReference(false)}
          >
            บัญชีหลัก
          </button>
          <button
            type="button"
            className="brief-preset-chip"
            aria-pressed={showReference}
            onClick={() => setShowReference(true)}
          >
            ราคาอ้างอิง 6 ภาค
          </button>
          {!showReference && (
            <>
              <StatusBadge
                tone="info"
                label={`${filteredEntries.length} results`}
              />
              <StatusBadge tone="pass" label="API catalog" />
              {roughCount > 0 ? (
                <StatusBadge tone="warn" label={`${roughCount} rough`} />
              ) : null}
            </>
          )}
        </div>
      </section>
      {showReference ? (
        <PreliminaryCatalogPanel query={query} />
      ) : catalogQuery.isError ? (
        <DataState label="โหลด Type Catalog ไม่สำเร็จ" tone="warn" />
      ) : catalogQuery.isLoading ? (
        <DataState label="กำลังโหลด Type Catalog" tone="info" />
      ) : (
        <section className="catalog-results" aria-live="polite">
          {filteredEntries.map((entry) => (
            <CatalogEntryCard entry={entry} key={entry.id} />
          ))}
          {filteredEntries.length === 0 ? (
            <DataState label="ไม่พบรายการที่ตรงกับคำค้น" tone="info" />
          ) : null}
        </section>
      )}
    </div>
  );
}

function ProjectDetailPage() {
  const { projectId = "" } = useParams();
  const projectQuery = useQuery({
    enabled: Boolean(projectId),
    queryFn: ({ signal }) => fetchProject(projectId, signal),
    queryKey: ["project", projectId],
  });
  const surfaceQuery = useQuery({
    enabled: Boolean(projectQuery.data),
    queryFn: ({ signal }) =>
      fetchProjectSurfaceSnapshot(projectQuery.data!, signal),
    queryKey: ["project-surface", projectId],
  });

  if (projectQuery.isLoading) {
    return <DataState label="กำลังโหลดโปรเจกต์" tone="info" />;
  }

  if (projectQuery.isError || !projectQuery.data) {
    return <DataState label="ไม่พบโปรเจกต์นี้" tone="warn" />;
  }

  const project = projectQuery.data;
  const surface = surfaceQuery.data;

  return (
    <div className="project-detail-grid">
      <section className="panel project-detail-hero">
        <div>
          <p className="eyebrow">{project.code}</p>
          <h2>{project.name}</h2>
          <p>
            Status: {project.status} / Updated {formatDate(project.updated_at)}
          </p>
        </div>
        <StatusBadge tone="pass" label="Backend project" />
      </section>
      <section className="panel">
        <div className="panel-heading">
          <h2>Surface summary</h2>
          <span className="panel-note">
            {surfaceQuery.isLoading ? "Loading" : "Live"}
          </span>
        </div>
        <div className="metrics-grid">
          <MetricCard
            metric={{
              detail: "Brief/review threads",
              label: "Conversations",
              tone: "info",
              value: String(surface?.conversationCount ?? 0),
            }}
          />
          <MetricCard
            metric={{
              detail: "Open validation rows",
              label: "Validation",
              tone: (surface?.validationIssueCount ?? 0) > 0 ? "warn" : "pass",
              value: String(surface?.validationIssueCount ?? 0),
            }}
          />
          <MetricCard
            metric={{
              detail: "Generated export records",
              label: "Exports",
              tone: "pass",
              value: String(surface?.exportCount ?? 0),
            }}
          />
          <MetricCard
            metric={{
              detail: "Review queue",
              label: "Tasks",
              tone: (surface?.reviewTaskCount ?? 0) > 0 ? "review" : "pass",
              value: String(surface?.reviewTaskCount ?? 0),
            }}
          />
        </div>
      </section>
      <section className="panel">
        <div className="panel-heading">
          <h2>ไปทำงานต่อ</h2>
          <span className="panel-note">ลิงก์ตรงเข้าสู่โปรเจกต์นี้</span>
        </div>
        <div className="quick-action-grid">
          <Link className="quick-action" to={`/projects/${project.id}/brief`}>
            <MessageSquareText aria-hidden="true" size={18} />
            <span>Brief Mode</span>
          </Link>
          <Link className="quick-action" to={`/projects/${project.id}/canvas`}>
            <PenTool aria-hidden="true" size={18} />
            <span>Canvas 2D</span>
          </Link>
          <Link
            className="quick-action"
            to={`/projects/${project.id}/documents`}
          >
            <FileText aria-hidden="true" size={18} />
            <span>Documents</span>
          </Link>
          <Link
            className="quick-action"
            to={`/projects/${project.id}/schedule`}
          >
            <Archive aria-hidden="true" size={18} />
            <span>Schedule</span>
          </Link>
          <Link
            className="quick-action"
            to={`/projects/${project.id}/engineer/review`}
          >
            <ShieldCheck aria-hidden="true" size={18} />
            <span>Engineer review</span>
          </Link>
        </div>
      </section>
    </div>
  );
}

function SchedulePage() {
  const { projectId = "" } = useParams();
  const [floorFilter, setFloorFilter] = useState("all");
  const [disciplineFilter, setDisciplineFilter] = useState("all");
  const scheduleQuery = useQuery({
    enabled: Boolean(projectId),
    queryFn: ({ signal }) => fetchProjectSchedule(projectId, signal),
    queryKey: ["project-schedule", projectId],
  });

  const rows = useMemo(
    () => scheduleQuery.data?.rows ?? [],
    [scheduleQuery.data?.rows],
  );
  const floors = useMemo(
    () => Array.from(new Set(rows.map((row) => row.floor))).sort(),
    [rows],
  );
  const filteredRows = useMemo(
    () =>
      rows.filter((row) => {
        const floorMatches = floorFilter === "all" || row.floor === floorFilter;
        const disciplineMatches =
          disciplineFilter === "all" || row.discipline === disciplineFilter;
        return floorMatches && disciplineMatches;
      }),
    [disciplineFilter, floorFilter, rows],
  );

  if (scheduleQuery.isLoading) {
    return <DataState label="Loading schedule" tone="info" />;
  }

  if (scheduleQuery.isError) {
    return <DataState label="Schedule API error" tone="warn" />;
  }

  return (
    <div className="schedule-layout">
      <section className="panel schedule-toolbar">
        <div>
          <p className="eyebrow">Live schedule</p>
          <h2>{scheduleQuery.data?.project_name ?? "Project schedule"}</h2>
        </div>
        <label>
          Floor
          <select
            value={floorFilter}
            onChange={(event) => setFloorFilter(event.target.value)}
          >
            <option value="all">All floors</option>
            {floors.map((floor) => (
              <option value={floor} key={floor}>
                {floor}
              </option>
            ))}
          </select>
        </label>
        <label>
          Discipline
          <select
            value={disciplineFilter}
            onChange={(event) => setDisciplineFilter(event.target.value)}
          >
            <option value="all">All disciplines</option>
            <option value="architecture">Architecture</option>
            <option value="electrical">Electrical</option>
            <option value="sanitary">Sanitary</option>
            <option value="civil">Civil</option>
          </select>
        </label>
      </section>
      <section className="panel schedule-table-panel">
        {filteredRows.length === 0 ? (
          <DataState label="No schedule rows" tone="info" />
        ) : (
          <table className="schedule-table">
            <thead>
              <tr>
                <th>Room</th>
                <th>Floor</th>
                <th>Discipline</th>
                <th>Status</th>
                <th>Export action</th>
              </tr>
            </thead>
            <tbody>
              {filteredRows.map((row) => (
                <ScheduleTableRow
                  key={`${row.room_id}-${row.discipline}`}
                  row={row}
                />
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}

function ScheduleTableRow({ row }: { row: ProjectScheduleRow }) {
  return (
    <tr>
      <td>{row.room}</td>
      <td>{row.floor}</td>
      <td>{row.discipline}</td>
      <td>
        <StatusBadge
          tone={row.status === "ready" ? "pass" : "warn"}
          label={row.status}
        />
      </td>
      <td>
        <span className="table-action-note">
          {row.export_codes.length > 0
            ? row.export_codes.join(", ")
            : "Waiting for export"}
        </span>
      </td>
    </tr>
  );
}

function EngineerReviewPage() {
  const { projectId = "" } = useParams();
  const queryClient = useQueryClient();
  const user = useAuthStore((state) => state.user);
  const [activeDiscipline, setActiveDiscipline] = useState<string | null>(null);
  const [reviewedRunId, setReviewedRunId] = useState<string | null>(null);
  const [licenseNumber, setLicenseNumber] = useState("");
  const [comment, setComment] = useState("");
  const [revokeComment, setRevokeComment] = useState("");
  const roles = user?.roles ?? [];
  const canWrite = roles.some((role) =>
    ["Engineer", "Design Engineer", "Admin", "Superuser"].includes(role),
  );

  const reviewQuery = useQuery({
    enabled: Boolean(projectId),
    queryFn: ({ signal }) => fetchEngineerReview(projectId, signal),
    queryKey: ["engineer-review", projectId, canWrite],
  });
  const signMutation = useMutation({
    mutationFn: () => {
      if (!reviewedRunId || reviewedRunId !== reviewQuery.data?.design_run_id) {
        throw new Error("The design changed. Reopen the current review.");
      }
      return signOffDisciplines(projectId, {
        comment,
        design_run_id: reviewedRunId,
        disciplines: activeDiscipline ? [activeDiscipline] : [],
        license_number: licenseNumber,
      });
    },
    onSuccess: async () => {
      setActiveDiscipline(null);
      setComment("");
      setLicenseNumber("");
      await queryClient.invalidateQueries({
        queryKey: ["engineer-review", projectId],
      });
    },
  });
  const revokeMutation = useMutation({
    mutationFn: (signOffId: string) =>
      revokeSignOff(projectId, signOffId, revokeComment),
    onSuccess: async () => {
      setRevokeComment("");
      await queryClient.invalidateQueries({
        queryKey: ["engineer-review", projectId],
      });
    },
  });
  const packageMutation = useMutation({
    mutationFn: () =>
      downloadProjectPackage(
        projectId,
        "engineer",
        reviewQuery.data!.design_run_id!,
      ),
    onSuccess: (blob) => {
      const safeName = (reviewQuery.data?.project_name || "scaffold-project")
        .replace(/[^a-zA-Z0-9ก-๙_-]+/g, "-")
        .replace(/^-+|-+$/g, "");
      downloadBlob(blob, `${safeName || "scaffold"}-engineer-pack.zip`);
    },
  });

  if (reviewQuery.isLoading) {
    return <DataState label="Loading engineer review" tone="info" />;
  }

  if (reviewQuery.isError || !reviewQuery.data) {
    return <DataState label="Engineer review API error" tone="warn" />;
  }

  const activeStatus = reviewQuery.data.discipline_status.find(
    (item) => item.discipline === activeDiscipline,
  );

  const disciplineStatuses = reviewQuery.data.discipline_status;
  const overallBadge = deriveOverallBadge(disciplineStatuses);

  return (
    <div className="engineer-review-grid" data-testid="engineer-review-page">
      {/* Header / summary */}
      <section className="panel engineer-review-summary">
        <div data-design-run-id={reviewQuery.data.design_run_id ?? ""}>
          <p className="eyebrow">Engineer Review</p>
          <h2>{reviewQuery.data.project_name}</h2>
          <p>
            สเปกรุ่น v{reviewQuery.data.spec_version} &middot;{" "}
            {reviewQuery.data.design_run_id
              ? "รันแบบจำลองล่าสุดพร้อมตรวจรับรอง"
              : "ยังไม่มีรันแบบจำลอง"}
          </p>
        </div>
        <div
          style={{
            display: "flex",
            gap: 8,
            alignItems: "center",
            flexWrap: "wrap",
          }}
        >
          <StatusBadge
            tone={overallBadge.tone}
            label={overallBadge.label}
            data-testid="engineer-review-status"
          />
          <Link className="quick-action" to={`/projects/${projectId}/brief`}>
            <MessageSquareText aria-hidden="true" size={15} />
            <span>Back to Brief</span>
          </Link>
          <Link className="quick-action" to={`/projects/${projectId}/canvas`}>
            <PenTool aria-hidden="true" size={15} />
            <span>Canvas</span>
          </Link>
          <Link
            className="quick-action"
            to={`/projects/${projectId}/documents`}
          >
            <FileText aria-hidden="true" size={15} />
            <span>Documents</span>
          </Link>
          <button
            className="primary-action"
            type="button"
            data-testid="engineer-review-pack-button"
            onClick={() => packageMutation.mutate()}
            disabled={
              !reviewQuery.data.design_run_id || packageMutation.isPending
            }
          >
            <Archive aria-hidden="true" size={17} />
            Engineer Pack
          </button>
        </div>
      </section>

      {packageMutation.isError && (
        <p
          className="documents-generation-error"
          role="alert"
          data-testid="engineer-download-error"
        >
          {packageDownloadError(packageMutation.error)}
        </p>
      )}

      {/* Owner read-only notice */}
      {!canWrite ? (
        <section
          className="panel data-state tone-info"
          data-testid="engineer-review-owner-readonly-notice"
          role="status"
        >
          <ShieldCheck aria-hidden="true" size={17} />
          <span>
            Engineer role required to sign or revoke disciplines. You can view
            review status and download the engineer pack.
          </span>
        </section>
      ) : null}

      {/* Discipline review panel */}
      <section className="panel discipline-lock-list">
        <div className="panel-heading">
          <h2>Discipline status</h2>
          <span className="panel-note">
            {disciplineStatuses.length} disciplines
          </span>
        </div>
        {disciplineStatuses.map((item) => (
          <DisciplineLockCard
            canWrite={canWrite}
            item={item}
            key={item.discipline}
            onSign={() => {
              signMutation.reset();
              setReviewedRunId(reviewQuery.data?.design_run_id ?? null);
              setActiveDiscipline(item.discipline);
              setComment("");
            }}
            onRevoke={(signOffId) => revokeMutation.mutate(signOffId)}
            revokeComment={revokeComment}
            setRevokeComment={setRevokeComment}
          />
        ))}
      </section>

      {/* Review blockers panel */}
      <section className="panel" data-testid="engineer-review-blockers">
        <div className="panel-heading">
          <h2>Review blockers</h2>
        </div>
        {disciplineStatuses.some(
          (d) =>
            d.pending_issues.length > 0 || d.missing_export_codes.length > 0,
        ) ? (
          <div className="engineer-prop-list">
            {disciplineStatuses.map((item) => (
              <div key={item.discipline}>
                {item.pending_issues.length > 0 ? (
                  <p>
                    <strong>
                      {DISCIPLINE_LABELS[item.discipline] ?? item.discipline}
                    </strong>
                    : {item.pending_issues.length} blocker(s)
                  </p>
                ) : null}
                {item.missing_export_codes.length > 0 ? (
                  <p>
                    <strong>
                      {DISCIPLINE_LABELS[item.discipline] ?? item.discipline}
                    </strong>
                    : Missing exports: {item.missing_export_codes.join(", ")}
                  </p>
                ) : null}
              </div>
            ))}
          </div>
        ) : (
          <DataState
            label="No review blockers reported by the current API"
            tone="info"
          />
        )}
      </section>

      {/* Engineer-only properties panel */}
      {canWrite && (
        <section className="panel" data-testid="engineer-only-fields">
          <div className="panel-heading">
            <h2>ข้อมูลสำหรับวิศวกรตรวจสอบ</h2>
            <span className="panel-note">
              {reviewQuery.data.engineer_only_props.length} รายการ
            </span>
          </div>
          <div className="engineer-prop-list">
            {reviewQuery.data.engineer_only_props.length === 0 ? (
              <DataState
                label="ไม่มีพารามิเตอร์เฉพาะวิศวกรที่ค้างอยู่"
                tone="info"
              />
            ) : (
              reviewQuery.data.engineer_only_props.map((item) => {
                const { label, value, unit, note } = engineerReviewText(item);
                return (
                  <div className="engineer-prop-item" key={String(item.key)}>
                    <strong>{label}</strong>{" "}
                    <span>{[value, unit].filter(Boolean).join(" ")}</span>
                    <small className="panel-note">{note}</small>
                  </div>
                );
              })
            )}
          </div>
        </section>
      )}

      {/* Signoff history panel */}
      <section className="panel">
        <div className="panel-heading">
          <h2>Sign-off history</h2>
          <span className="panel-note">
            {reviewQuery.data.signoff_history.length} records
          </span>
        </div>
        {reviewQuery.data.signoff_history.length === 0 ? (
          <DataState label="No sign-off history yet" tone="info" />
        ) : (
          <table className="schedule-table">
            <thead>
              <tr>
                <th>Discipline</th>
                <th>Status</th>
                <th>Signed at</th>
                <th>License</th>
                <th>Comment</th>
              </tr>
            </thead>
            <tbody>
              {reviewQuery.data.signoff_history.map((record, index) => (
                <tr key={`${String(record.discipline)}-${index}`}>
                  <td>
                    {DISCIPLINE_LABELS[String(record.discipline)] ??
                      String(record.discipline)}
                  </td>
                  <td>
                    <StatusBadge
                      tone={record.status === "approved" ? "pass" : "warn"}
                      label={String(record.status)}
                    />
                  </td>
                  <td>
                    {record.signed_at
                      ? formatDate(String(record.signed_at))
                      : "—"}
                  </td>
                  <td>{String(record.license_number ?? "—")}</td>
                  <td>{String(record.comment ?? "—")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {/* Signoff dialog */}
      {activeStatus ? (
        <section className="signoff-dialog" role="dialog" aria-modal="true">
          <div className="panel signoff-dialog-panel">
            <div className="panel-heading">
              <h2>
                Sign{" "}
                {DISCIPLINE_LABELS[activeStatus.discipline] ??
                  activeStatus.discipline}
              </h2>
              <StatusBadge
                tone={activeStatus.can_sign ? "pass" : "block"}
                label={activeStatus.status}
              />
            </div>
            <label>
              License number
              <input
                data-testid="engineer-review-license-input"
                value={licenseNumber}
                onChange={(event) => setLicenseNumber(event.target.value)}
              />
            </label>
            <label>
              Comment
              <textarea
                data-testid="engineer-review-comment-input"
                value={comment}
                onChange={(event) => setComment(event.target.value)}
              />
            </label>
            {reviewedRunId !== reviewQuery.data?.design_run_id ? (
              <p className="auth-error" role="alert">
                The design changed. Cancel and open the latest review before
                signing.
              </p>
            ) : null}
            {signMutation.isError ? (
              <p className="auth-error" role="alert">
                {signMutation.error instanceof Error
                  ? signMutation.error.message
                  : "Sign-off failed"}
              </p>
            ) : null}
            <div className="dialog-actions">
              <button type="button" onClick={() => setActiveDiscipline(null)}>
                Cancel
              </button>
              <button
                className="primary-action"
                type="button"
                data-testid="engineer-review-submit"
                disabled={
                  !reviewedRunId ||
                  reviewedRunId !== reviewQuery.data?.design_run_id ||
                  !licenseNumber.trim() ||
                  !comment.trim() ||
                  !activeStatus.can_sign ||
                  signMutation.isPending
                }
                onClick={() => signMutation.mutate()}
              >
                <ShieldCheck aria-hidden="true" size={17} />
                Lock discipline
              </button>
            </div>
          </div>
        </section>
      ) : null}
    </div>
  );
}

function DisciplineLockCard({
  canWrite,
  item,
  onSign,
  onRevoke,
  revokeComment,
  setRevokeComment,
}: {
  canWrite: boolean;
  item: DisciplineReviewStatus;
  onSign: () => void;
  onRevoke: (signOffId: string) => void;
  revokeComment: string;
  setRevokeComment: (value: string) => void;
}) {
  const isSigned = item.status === "signed";
  const label = DISCIPLINE_LABELS[item.discipline] ?? item.discipline;
  return (
    <article
      className="discipline-lock-card"
      data-testid="engineer-review-discipline-row"
    >
      <div>
        <p className="eyebrow">{label}</p>
        <h2>
          {isSigned ? "Locked" : item.can_sign ? "Ready" : "Needs review"}
        </h2>
        <p>
          Missing exports:{" "}
          {item.missing_export_codes.length > 0
            ? item.missing_export_codes.join(", ")
            : "none"}
        </p>
        <p>Blockers: {item.pending_issues.length}</p>
        {isSigned && item.signed_at ? (
          <p>
            Signed: {formatDate(item.signed_at)}
            {item.license_number ? ` · License: ${item.license_number}` : ""}
            {item.comment ? ` · ${item.comment}` : ""}
          </p>
        ) : null}
      </div>
      <StatusBadge
        tone={isSigned ? "pass" : item.can_sign ? "review" : "warn"}
        label={item.status}
      />
      {canWrite && item.can_sign ? (
        <button
          className="primary-action"
          type="button"
          data-testid="engineer-review-sign-button"
          onClick={onSign}
        >
          <ShieldCheck aria-hidden="true" size={17} />
          Sign
        </button>
      ) : null}
      {canWrite && isSigned && item.signoff_id ? (
        <div className="revoke-box">
          <input
            aria-label={`Revoke reason for ${label}`}
            placeholder="Revoke comment"
            value={revokeComment}
            onChange={(event) => setRevokeComment(event.target.value)}
          />
          <button
            type="button"
            data-testid="engineer-review-revoke-button"
            disabled={!revokeComment}
            onClick={() => onRevoke(item.signoff_id!)}
          >
            Revoke
          </button>
        </div>
      ) : null}
    </article>
  );
}

function AiQuotaMeter({ quota }: { quota: AiQuota | undefined }) {
  const used = quota?.used_count ?? 0;
  const limit = quota?.quota_limit ?? 0;
  const percent = limit > 0 ? Math.min((used / limit) * 100, 100) : 0;

  return (
    <div className="quota-meter" aria-label="AI quota">
      <span>
        AI quota / {quota?.role_name ?? "role"} /{" "}
        {quota ? formatDate(quota.quota_date) : "loading"}
      </span>
      <strong>
        {used}/{limit}
      </strong>
      <div className="quota-track">
        <span style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}

function CatalogEntryCard({ entry }: { entry: CatalogEntryRead }) {
  const isRough = isRoughCatalogEntry(entry);
  const displayName = sanitizeCatalogText(entry.display_name || entry.name);
  const displayDesc = displayCatalogDescription(entry);

  return (
    <article
      className={`catalog-entry-card${isRough ? " catalog-entry-card-rough" : ""}`}
    >
      <div>
        <div className="catalog-entry-header">
          <p className="eyebrow">{entry.discipline}</p>
          {isRough ? <StatusBadge tone="warn" label="Needs cleanup" /> : null}
        </div>
        <h2>{displayName}</h2>
        <p>{displayDesc}</p>
      </div>
      <div className="catalog-entry-meta">
        <StatusBadge
          tone={entry.is_active ? "pass" : "warn"}
          label={entry.display_group || humanKey(entry.kind)}
        />
        <span>หน่วย {entry.display_unit || entry.unit}</span>
        {entry.display_group ? (
          <span>หมวดค้นหาจากบัญชีกลาง · ตรวจราคาก่อนใช้</span>
        ) : null}
        <details>
          <summary>รหัสอ้างอิง</summary>
          <span>{entry.code}</span>
        </details>
      </div>
    </article>
  );
}

function DataState({ label, tone }: { label: string; tone: GateTone }) {
  return (
    <section className={`panel data-state tone-${tone}`} role="status">
      <StatusBadge tone={tone} label={label} />
    </section>
  );
}

function CommandCenterPage() {
  const navigate = useNavigate();
  const [snapshot, setSnapshot] = useState<CommandSurfaceSnapshot | null>(null);
  const [apiState, setApiState] = useState<
    "empty" | "loading" | "live" | "error"
  >("loading");

  useEffect(() => {
    const controller = new AbortController();
    setApiState("loading");

    fetchCommandSurfaceSnapshot(controller.signal)
      .then((nextSnapshot) => {
        if (!nextSnapshot) {
          setSnapshot(null);
          setApiState("empty");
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

  if (apiState === "loading") {
    return <DataState label="กำลังโหลดข้อมูลศูนย์ควบคุม..." tone="info" />;
  }

  if (apiState === "error") {
    return (
      <DataState
        label="โหลดข้อมูลศูนย์ควบคุมไม่สำเร็จ กรุณาลองใหม่"
        tone="warn"
      />
    );
  }

  if (!snapshot) {
    return (
      <section className="panel data-state tone-info">
        <div style={{ display: "grid", gap: 12, justifyItems: "center" }}>
          <StatusBadge tone="info" label="ยังไม่มีโปรเจกต์ที่เปิดใช้งาน" />
          <p>
            สร้างโปรเจกต์ใหม่ที่หน้าแดชบอร์ดก่อน เพื่อดูสถานะแบบจำลอง เอกสาร
            และรายการตรวจสอบจริง
          </p>
          <button
            className="primary-action"
            type="button"
            onClick={() => navigate("/")}
          >
            <LayoutDashboard aria-hidden="true" size={16} />
            กลับไปหน้าแดชบอร์ด
          </button>
        </div>
      </section>
    );
  }

  const activeMetrics: Metric[] = [
    {
      label: "สถานะโปรเจกต์",
      value: snapshot.projectStatus,
      detail: "ข้อมูลล่าสุดจากระบบ Backend",
      tone: "pass",
    },
    {
      label: "การสนทนา Brief",
      value: String(snapshot.conversationCount),
      detail: "ชุดบทสนทนาของโปรเจกต์นี้",
      tone: "info",
    },
    {
      label: "ประเด็นตรวจสอบค้าง",
      value: String(snapshot.validationIssueCount),
      detail: "รายการที่รอวิศวกรตรวจสอบ",
      tone: snapshot.validationIssueCount > 0 ? "warn" : "pass",
    },
    {
      label: "เอกสารที่สร้างแล้ว",
      value: String(snapshot.exportCount),
      detail: `${snapshot.reviewTaskCount} รายการค้างในคิวตรวจรับรอง`,
      tone: snapshot.exportCount > 0 ? "pass" : "info",
    },
  ];

  const liveGates: Gate[] = [
    {
      label: "Brief & พารามิเตอร์โครงการ",
      status: snapshot.conversationCount > 0 ? "พร้อมแล้ว" : "รอเริ่ม",
      detail: `มีบทสนทนา Brief ${snapshot.conversationCount} ชุด`,
      tone: snapshot.conversationCount > 0 ? "pass" : "info",
      Icon: MessageSquareText,
    },
    {
      label: "การตรวจสอบข้อกำหนด (Validation)",
      status: snapshot.validationIssueCount === 0 ? "ผ่าน" : "รอตรวจ",
      detail:
        snapshot.validationIssueCount === 0
          ? "ไม่พบประเด็นค้างจากระบบตรวจสอบ"
          : `พบ ${snapshot.validationIssueCount} ประเด็นที่ต้องตรวจเพิ่มเติม`,
      tone: snapshot.validationIssueCount === 0 ? "pass" : "warn",
      Icon: ShieldCheck,
    },
    {
      label: "เอกสารและแบบก่อสร้าง",
      status:
        snapshot.exportCount > 0
          ? `${snapshot.exportCount} ไฟล์`
          : "ยังไม่สร้าง",
      detail:
        snapshot.exportCount > 0
          ? "พร้อมเปิดดูและดาวน์โหลดในหน้า Documents"
          : `เข้าไปที่หน้า Documents เพื่อสร้างเอกสาร ${GENERATE_ALL_CODES.length} รายการหรือส่งออก 3D`,
      tone: snapshot.exportCount > 0 ? "pass" : "info",
      Icon: FileCheck2,
    },
    {
      label: "คิวตรวจรับรองโดยวิศวกร",
      status:
        snapshot.reviewTaskCount === 0
          ? "ไม่มีค้าง"
          : `${snapshot.reviewTaskCount} งาน`,
      detail: "ตรวจรับรองและลงนามแยกตามสาขางาน",
      tone: snapshot.reviewTaskCount === 0 ? "pass" : "review",
      Icon: CheckCircle2,
    },
  ];

  const liveActions = [
    {
      title: "เปิด Brief Mode เพื่อปรับข้อมูลบ้าน",
      body: "แก้ไขจำนวนห้อง ทิศทาง หรือความต้องการเพิ่มเติม",
      Icon: MessageSquareText,
      to: `/projects/${snapshot.projectId}/brief`,
    },
    {
      title: "เปิดผัง 2 มิติ (Canvas 2D)",
      body: "ดูแปลนพื้นแต่ละชั้นและแยกดูหมวดงาน",
      Icon: PenTool,
      to: `/projects/${snapshot.projectId}/canvas`,
    },
    {
      title: "เปิดศูนย์รวมเอกสาร & ส่งออก 3D Lapin",
      body: `สร้างเอกสาร ${GENERATE_ALL_CODES.length} รายการ ดาวน์โหลด BOQ ปร.4/ปร.5 และไฟล์ 3D`,
      Icon: FileText,
      to: `/projects/${snapshot.projectId}/documents`,
    },
    {
      title: "เปิดหน้าตรวจรับรองโดยวิศวกร",
      body: "ตรวจสอบประเด็นค้างและสถานะการลงนามรายสาขางาน",
      Icon: ShieldCheck,
      to: `/projects/${snapshot.projectId}/engineer/review`,
    },
  ];

  const doneCount =
    1 +
    (snapshot.conversationCount > 0 ? 1 : 0) +
    (snapshot.exportCount > 0 ? 2 : 0);

  return (
    <div className="command-grid">
      <section className="panel phase-panel">
        <div className="panel-heading">
          <div>
            <p className="eyebrow">โปรเจกต์ล่าสุด</p>
            <h2>{snapshot.projectName}</h2>
          </div>
          <StatusBadge tone="pass" label="ข้อมูลจริงจาก API" />
        </div>
        <div className="phase-track" aria-label="Phase progress">
          {["Brief", "แบบจำลอง", "ผัง 2D", "ตรวจสอบ", "เอกสาร", "รับรอง"].map(
            (step, index) => (
              <div
                className={index < doneCount ? "phase-step done" : "phase-step"}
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
          <h2>สถานะด่านตรวจสอบ</h2>
          <span className="panel-note">{liveGates.length} รายการ</span>
        </div>
        <div className="gate-list">
          {liveGates.map((gate) => (
            <GateRow key={gate.label} gate={gate} />
          ))}
        </div>
      </section>

      <section className="panel suggestions-panel">
        <div className="panel-heading">
          <h2>ขั้นตอนถัดไป</h2>
          <Sparkles aria-hidden="true" size={18} />
        </div>
        <div className="suggestion-list">
          {liveActions.map((action) => {
            const Icon = action.Icon;
            return (
              <button
                className="suggestion-card"
                type="button"
                key={action.title}
                onClick={() => navigate(action.to)}
              >
                <Icon aria-hidden="true" size={18} />
                <span>
                  <strong>{action.title}</strong>
                  <small>{action.body}</small>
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
              This screen must show real verification status. If a check has not
              run, the status stays pending instead of pretending it passed.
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
  const projectsQuery = useQuery({
    queryFn: ({ signal }) => fetchProjects(signal),
    queryKey: ["projects"],
  });
  const latestProject = projectsQuery.data?.items[0] ?? null;
  const reviewQuery = useQuery({
    enabled: Boolean(latestProject?.id),
    queryFn: ({ signal }) => fetchEngineerReview(latestProject!.id, signal),
    queryKey: ["engineer-review", latestProject?.id],
  });

  if (projectsQuery.isLoading || reviewQuery.isLoading) {
    return <DataState label="กำลังโหลดผลตรวจสอบโปรเจกต์..." tone="info" />;
  }

  if (!latestProject) {
    return (
      <section className="panel data-state tone-info">
        <div style={{ display: "grid", gap: 10, justifyItems: "center" }}>
          <StatusBadge tone="info" label="ยังไม่มีโปรเจกต์สำหรับตรวจสอบ" />
          <Link className="quick-action" to="/">
            <LayoutDashboard aria-hidden="true" size={16} />
            <span>ไปที่แดชบอร์ดเพื่อสร้างโปรเจกต์</span>
          </Link>
        </div>
      </section>
    );
  }

  const disciplines = reviewQuery.data?.discipline_status ?? [];
  const totalBlockers = disciplines.reduce(
    (sum, item) => sum + item.pending_issues.length,
    0,
  );
  const totalMissingExports = disciplines.reduce(
    (sum, item) => sum + item.missing_export_codes.length,
    0,
  );
  const signedCount = disciplines.filter(
    (item) => item.status === "signed",
  ).length;

  return (
    <div className="validation-layout">
      <section className="panel validation-summary">
        <MetricCard
          metric={{
            label: "ประเด็นติดขัด (Blockers)",
            value: String(totalBlockers),
            detail: `โปรเจกต์ ${latestProject.name}`,
            tone: totalBlockers > 0 ? "block" : "pass",
          }}
        />
        <MetricCard
          metric={{
            label: "เอกสารที่ยังไม่ได้สร้าง",
            value: String(totalMissingExports),
            detail: "สามารถกดสร้างได้ในหน้า Documents",
            tone: totalMissingExports > 0 ? "warn" : "pass",
          }}
        />
        <MetricCard
          metric={{
            label: "สาขาที่ลงนามรับรองแล้ว",
            value: `${signedCount}/${disciplines.length}`,
            detail: "ตรวจสอบรายละเอียดใน Engineer Review",
            tone:
              signedCount === disciplines.length && disciplines.length > 0
                ? "pass"
                : "info",
          }}
        />
      </section>
      <section className="panel issue-list">
        <div className="panel-heading">
          <h2>สถานะรายสาขางาน — {latestProject.name}</h2>
          <div style={{ display: "flex", gap: 8 }}>
            <Link
              className="quick-action"
              to={`/projects/${latestProject.id}/documents`}
            >
              <FileText aria-hidden="true" size={15} />
              <span>ไปหน้า Documents</span>
            </Link>
            <Link
              className="quick-action"
              to={`/projects/${latestProject.id}/engineer/review`}
            >
              <ShieldCheck aria-hidden="true" size={15} />
              <span>ไปหน้า Engineer Review</span>
            </Link>
          </div>
        </div>
        {disciplines.length === 0 ? (
          <DataState
            label="ยังไม่มีผลคำนวณแบบจำลองสำหรับโปรเจกต์นี้ กรุณารัน Design Model ใน Brief Mode ก่อน"
            tone="info"
          />
        ) : (
          disciplines.map((item) => {
            const label = DISCIPLINE_LABELS[item.discipline] ?? item.discipline;
            return (
              <article className="issue-card" key={item.discipline}>
                <TriangleAlert aria-hidden="true" size={18} />
                <div>
                  <strong>{label}</strong>
                  <p>
                    {item.pending_issues.length > 0
                      ? `พบประเด็นรอตรวจ ${item.pending_issues.length} รายการ`
                      : "ไม่พบประเด็นติดขัด"}
                    {item.missing_export_codes.length > 0
                      ? ` · เอกสารที่ยังไม่สร้าง: ${item.missing_export_codes.join(", ")}`
                      : " · เอกสารครบแล้ว"}
                  </p>
                </div>
                <StatusBadge
                  tone={
                    item.status === "signed"
                      ? "pass"
                      : item.status === "blocked"
                        ? "block"
                        : "warn"
                  }
                  label={item.status}
                />
              </article>
            );
          })
        )}
      </section>
    </div>
  );
}

function AuditPage() {
  // MOCK DATA NOTICE — Start of mock/static placeholder audit entries.
  // This is NOT real versioned history from the backend. The data below
  // is hardcoded frontend-only placeholder copy. When the audit trail API
  // endpoint is available, replace this entire block with a React Query
  // fetch from the backend (see fetchProjectAuditTrail or similar).
  //
  // MOCK DATA NOTICE — End of mock data section.
  //
  const entries = [
    ["15:42", "Aether", "Generated validation report from model v0.8"],
    ["15:36", "Owner", "Confirmed land area and orientation assumptions"],
    ["15:21", "Parser", "Mapped heavy kitchen to catalog type K-HEAVY-01"],
    ["15:04", "Engineer", "Marked stair headroom as critical review item"],
    ["14:47", "Document engine", "Queued owner concept pack regeneration"],
  ] as const;

  return (
    <section className="panel audit-panel" aria-label="Project audit timeline">
      <div className="panel-heading">
        <h2>Audit Trail</h2>
        <span className="status-badge tone-warn" data-testid="audit-mock-badge">
          ⚡ MOCK DATA — Not real project history
        </span>
      </div>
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

function getActivePage(pathname: string): ShellPage {
  if (pathname === "/" || pathname === "") {
    return "dashboard";
  }
  if (pathname.startsWith("/catalog")) {
    return "catalog";
  }
  if (pathname.startsWith("/projects/")) {
    if (pathname.endsWith("/brief")) {
      return "brief";
    }
    if (pathname.endsWith("/canvas")) {
      return "canvas";
    }
    if (pathname.endsWith("/documents")) {
      return "documents";
    }
    if (pathname.endsWith("/schedule")) {
      return "schedule";
    }
    if (pathname.endsWith("/engineer/review")) {
      return "engineerReview";
    }
    return "project";
  }
  if (pathname.startsWith("/brief")) {
    return "brief";
  }
  if (pathname.startsWith("/canvas") || pathname.startsWith("/architecture")) {
    return "canvas";
  }
  if (pathname.startsWith("/handoff")) {
    return "handoff";
  }
  if (pathname.startsWith("/validation")) {
    return "validation";
  }
  if (pathname.startsWith("/documents")) {
    return "documents";
  }
  if (pathname.startsWith("/audit")) {
    return "audit";
  }
  if (pathname.startsWith("/workflow")) {
    return "workflow";
  }
  return "command";
}

function formatDate(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "-";
  }
  const day = String(date.getDate()).padStart(2, "0");
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const year = String(date.getFullYear());
  return `${day}/${month}/${year}`;
}

function slugify(value: string): string {
  return value.toLowerCase().replace(/\s+/g, "-");
}
