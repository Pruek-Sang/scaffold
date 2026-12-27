import {
  Check,
  ClipboardCheck,
  Database,
  FileText,
  House,
  LayoutDashboard,
  LogOut,
  MessageSquareText,
  Moon,
  PanelLeft,
  PenTool,
  Search,
  Sun,
  TerminalSquare,
  UserCircle,
  X,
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
import { GENERATE_ALL_CODES } from "./components/documentsCatalog";
import RunHistory from "./components/RunHistory";
import { NavLink, useLocation, useNavigate, useParams } from "react-router-dom";
import {
  fetchProject,
  fetchProjects,
  logoutUser,
  type CurrentUser,
} from "./services/scaffoldApi";
import { useAuthStore } from "./stores/authStore";
import {
  getInitialTheme,
  getActivePage,
  type ShellPage,
  type ThemeMode,
} from "./workspaceNavigation";
import {
  AuditPage,
  CatalogPage,
  CommandCenterPage,
  DashboardPage,
  HandoffPage,
  ProjectDetailPage,
  SchedulePage,
  EngineerReviewPage,
  ValidationPage,
  WorkflowPage,
} from "./WorkspacePages";

const LazyCanvasPage = lazy(() => import("./components/Canvas2D/CanvasPage"));
const LazyBriefChat = lazy(() => import("./components/BriefMode/BriefChat"));
const LayoutDraftLinks = lazy(
  () => import("./components/Canvas2D/LayoutDraftLinks"),
);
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
interface NavItem {
  id: ShellPage;
  label: string;
  path: string;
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

const openMenuLabel = "Open project navigation";
const closeMenuLabel = "Close project navigation";
const LAST_PROJECT_STORAGE_KEY = "scaffold.activeProjectId.v1";

export function WorkspaceShell() {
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
  const [menuRoute, setMenuRoute] = useState<string | null>(null);
  const isSidebarOpen = menuRoute === location.key;
  const [globalSearch, setGlobalSearch] = useState("");
  const menuButton = useRef<HTMLButtonElement>(null);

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

  useEffect(() => {
    if (!isSidebarOpen) return;
    const panel = document.getElementById("project-navigation");
    panel?.querySelector("a")?.focus();
    const dismiss = (event: Event) => {
      const target = event.target;
      if (!(target instanceof Node)) return;
      if (panel?.contains(target)) return;
      if (menuButton.current?.contains(target)) return;
      setMenuRoute(null);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setMenuRoute(null);
      menuButton.current?.focus();
    };
    document.addEventListener("pointerdown", dismiss);
    document.addEventListener("focusin", dismiss);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", dismiss);
      document.removeEventListener("focusin", dismiss);
      document.removeEventListener("keydown", escape);
    };
  }, [isSidebarOpen]);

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
        menuButton={
          <button
            ref={menuButton}
            type="button"
            className="brand-mark navigation-toggle"
            aria-label={isSidebarOpen ? closeMenuLabel : openMenuLabel}
            title={isSidebarOpen ? "ปิดเมนูหลัก" : "เปิดเมนูหลัก"}
            aria-controls="project-navigation"
            aria-expanded={isSidebarOpen}
            onClick={() => setMenuRoute(isSidebarOpen ? null : location.key)}
          >
            {isSidebarOpen ? <X size={20} /> : <PanelLeft size={20} />}
          </button>
        }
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
        <Sidebar
          activePage={activePage}
          activeProjectId={rememberedProjectId}
          onClose={() => setMenuRoute(null)}
        />
        <main className="main-surface" aria-labelledby="page-title">
          <PageHeader activePage={activePage} projectId={routeProjectId} />
          <PageContent activePage={activePage} />
        </main>
      </div>
    </div>
  );
}

export function FullPageStatus({ label }: { label: string }) {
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
  menuButton,
  activeLabel,
  user,
  theme,
  searchValue,
  onSearchChange,
  onSearchSubmit,
  onLogout,
  onThemeChange,
}: {
  menuButton: ReactNode;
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
        {menuButton}
        <div className="brand-mark mobile-brand">SC</div>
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
  onClose,
}: {
  activePage: ShellPage;
  activeProjectId: string | null;
  onClose: () => void;
}) {
  const { search } = useLocation();
  const { projectId } = useParams();
  const resolvePath = (item: NavItem): string => {
    if (
      activeProjectId &&
      (item.id === "brief" || item.id === "canvas" || item.id === "documents")
    ) {
      const base = `/projects/${activeProjectId}/${item.id}`;
      if (
        projectId === activeProjectId &&
        (activePage === "canvas" || activePage === "documents") &&
        item.id !== "brief"
      ) {
        const runs = new URLSearchParams(search).getAll("run_id");
        if (runs.length)
          return (
            base +
            "?" +
            new URLSearchParams(runs.map((id) => ["run_id", id])).toString()
          );
      }
      return base;
    }
    return item.path;
  };

  return (
    <aside
      className="sidebar-shell"
      id="project-navigation"
      aria-label="Project pages"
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
              onClick={onClose}
              className={isActive ? "nav-item active" : "nav-item"}
              aria-current={isActive ? "page" : undefined}
            >
              <Icon aria-hidden="true" size={17} />
              <span>{item.label}</span>
            </NavLink>
          );
        })}
        <NavLink
          className="nav-item"
          to="/houses"
          onClick={onClose}
          state={{ fromWorkspace: true }}
        >
          <House aria-hidden="true" size={17} />
          <span>คลังแบบบ้าน</span>
        </NavLink>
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
  const { search } = useLocation();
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
        {projectId &&
          (activePage === "canvas" || activePage === "documents") && (
            <RunHistory
              key={JSON.stringify([projectId, activePage, search])}
              projectId={projectId}
              projectName={activeProject?.name ?? projectId}
              page={activePage}
              openRun={new URLSearchParams(search).get("run_id") ?? undefined}
            />
          )}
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
  const runs = new URLSearchParams(useLocation().search).getAll("run_id");
  if (
    (activePage === "canvas" || activePage === "documents") &&
    (runs.length > 1 || (runs.length && !runs[0]?.trim()))
  ) {
    return <p role="alert">ระบุรุ่นแบบเพียงหนึ่งรุ่นต่อหน้า</p>;
  }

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
            <LazyCanvasPage
              key={JSON.stringify([projectId, runs[0]])}
              projectId={projectId}
            />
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
          <LayoutDraftLinks
            projectId={projectId}
            page="documents"
            openRunId={runs[0]}
          />
          <LazyDocumentsPage projectId={projectId} designRunId={runs[0]} />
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
