import { KeyRound } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, lazy, Suspense, useEffect, useState } from "react";
import ProjectCodeRedirect from "./components/ProjectCodeRedirect";
import {
  Link,
  Navigate,
  Outlet,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from "react-router-dom";
import {
  ApiError,
  explicitlySignedOut,
  fetchCurrentUser,
  loginUser,
  refreshSession,
  registerUser,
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

/** Where the reader was going before sign-in. Only the router sets this, so it stays in the app. */
type ReturnState = { returnTo?: string } | null;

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

  if (accessToken && meQuery.isPending) {
    return <FullPageStatus label="กำลังโหลดบัญชี" />;
  }

  if (accessToken && meQuery.isError) {
    return <Navigate to="/login" replace state={returnState} />;
  }

  return <Outlet />;
}

function AuthPage({ mode }: { mode: "login" | "register" }) {
  const navigate = useNavigate();
  const returnState = useLocation().state as ReturnState;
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
      navigate(returnState?.returnTo ?? "/", { replace: true });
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
            <p className="eyebrow">
              {import.meta.env.VITE_AGY_TEST === "true"
                ? "SCAFFOLD · AGY TEST · ใช้ข้อมูลจำลองเท่านั้น"
                : "SCAFFOLD"}
            </p>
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
          <Link
            to={mode === "login" ? "/register" : "/login"}
            state={returnState}
          >
            {mode === "login" ? "สร้างบัญชี" : "เข้าสู่ระบบ"}
          </Link>
        </p>
      </section>
    </div>
  );
}
