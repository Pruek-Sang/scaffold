import { useQuery } from "@tanstack/react-query";
import { lazy, Suspense, useEffect } from "react";
import { AuthPage, type ReturnState } from "./components/AuthPage/AuthPage";
import ProjectCodeRedirect from "./components/ProjectCodeRedirect";
import {
  Link,
  Navigate,
  Outlet,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";
import {
  ApiError,
  explicitlySignedOut,
  fetchCurrentUser,
  refreshSession,
} from "./services/scaffoldApi";
import { useAuthStore } from "./stores/authStore";
import { WorkspaceShell, FullPageStatus } from "./WorkspaceShell";

const HouseGallery = lazy(
  () => import("./components/HouseGallery/HouseGallery"),
);

export default function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<AuthPage mode="login" />} />
      <Route path="/register" element={<AuthPage mode="register" />} />
      <Route element={<RequireAuth />}>
        <Route path="/" element={<WorkspaceShell />} />
        <Route path="/catalog" element={<WorkspaceShell />} />
        <Route
          path="/houses"
          element={
            <Suspense
              fallback={<FullPageStatus label="กำลังเปิดคลังแบบบ้าน" />}
            >
              <HouseGallery />
            </Suspense>
          }
        />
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
        <Route path="/architecture" element={<LegacyCanvasRedirect />} />
        <Route path="/handoff" element={<WorkspaceShell />} />
        <Route path="/validation" element={<WorkspaceShell />} />
        <Route path="/documents" element={<WorkspaceShell />} />
        <Route path="/audit" element={<WorkspaceShell />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

function LegacyCanvasRedirect() {
  const { search, hash } = useLocation();
  return <Navigate to={{ pathname: "/canvas", search, hash }} replace />;
}

function RequireAuth() {
  const { pathname, search, hash } = useLocation();
  const returnState: ReturnState = { returnTo: pathname + search + hash };
  const accessToken = useAuthStore((state) => state.accessToken);
  const setAccessToken = useAuthStore((state) => state.setAccessToken);
  const setUser = useAuthStore((state) => state.setUser);
  const clearAuth = useAuthStore((state) => state.clearAuth);

  const signedOut = !accessToken && explicitlySignedOut();
  const refreshQuery = useQuery({
    enabled: !accessToken && !signedOut,
    gcTime: 0,
    staleTime: 0,
    refetchOnReconnect: false,
    refetchOnWindowFocus: false,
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
    if (!signedOut && !accessToken && refreshQuery.data?.access_token) {
      setAccessToken(refreshQuery.data.access_token);
    }
  }, [accessToken, refreshQuery.data, setAccessToken, signedOut]);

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

  if (signedOut) return <Navigate to="/login" replace />;

  if (!accessToken && refreshQuery.isPending) {
    return <FullPageStatus label="กำลังตรวจ session" />;
  }

  if (!accessToken && refreshQuery.isError) {
    if (
      refreshQuery.error instanceof ApiError &&
      refreshQuery.error.status === 429
    ) {
      const wait = refreshQuery.error.retryAfterSeconds;
      return (
        <main className="auth-shell">
          <section className="auth-card" role="alert">
            <h1>ตรวจสอบเซสชันบ่อยเกินไป</h1>
            <p>
              {wait
                ? `โหลดหน้านี้ใหม่ได้ในอีกประมาณ ${Math.ceil(wait / 60)} นาที หรือเข้าสู่ระบบอีกครั้งเพื่อกลับมาหน้านี้`
                : "กรุณารอสักครู่ก่อนโหลดหน้านี้ใหม่ หรือเข้าสู่ระบบอีกครั้ง"}
            </p>
            <Link to="/login" state={returnState}>
              เข้าสู่ระบบ
            </Link>
          </section>
        </main>
      );
    }
    return <Navigate to="/login" replace state={returnState} />;
  }

  // The renewed token is stored just after this render. A page shown now would ask without it.
  if (!accessToken) {
    return <FullPageStatus label="กำลังตรวจ session" />;
  }

  if (meQuery.isPending) {
    return <FullPageStatus label="กำลังโหลดบัญชี" />;
  }

  if (meQuery.isError) {
    return <Navigate to="/login" replace state={returnState} />;
  }

  return <Outlet />;
}
