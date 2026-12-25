import { ArrowRight, Minus, Plus } from "lucide-react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  type ComponentType,
  type FormEvent,
  lazy,
  Suspense,
  useState,
} from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ApiError, loginUser, registerUser } from "../../services/scaffoldApi";
import { useAuthStore } from "../../stores/authStore";
import "./AuthPage.css";

// The form must work before the drawing arrives, and without it.
const HouseShowcase = lazy<ComponentType>(() =>
  import("./HouseShowcase").catch(() => ({ default: () => null })),
);

const TOTP_REQUIRED = "E401005";

/** Where the reader was going before sign-in. Only the router sets this, so it stays in the app. */
export type ReturnState = { returnTo?: string } | null;

export function AuthPage({ mode }: { mode: "login" | "register" }) {
  const navigate = useNavigate();
  const returnState = useLocation().state as ReturnState;
  const queryClient = useQueryClient();
  const setAccessToken = useAuthStore((state) => state.setAccessToken);
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [totpOpen, setTotpOpen] = useState(false);
  const isLogin = mode === "login";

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
    onError: (error) => {
      if (error instanceof ApiError && error.code === TOTP_REQUIRED) {
        setTotpOpen(true);
      }
    },
  });

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    authMutation.mutate();
  };

  const closeTotp = () => {
    setTotpOpen(false);
    // A hidden code must not be sent or block the form.
    setTotpCode("");
  };

  return (
    <main className="login-page">
      <div className="login-screen">
        <section aria-labelledby="auth-title" className="auth-card login-card">
          <div className="login-brand">
            <svg aria-hidden="true" fill="currentColor" viewBox="0 0 44 48">
              <path d="M1 12 22 1 43 12 34 17 22 11 10 17Z M1 21 10 16 43 33 34 38Z M1 35 10 30 22 36 34 30 43 35 22 46Z" />
            </svg>
            <b>SCAFFOLD</b>
          </div>
          {import.meta.env.VITE_AGY_TEST === "true" ? (
            <p className="eyebrow">AGY TEST · ใช้ข้อมูลจำลองเท่านั้น</p>
          ) : null}
          <h1 id="auth-title">{isLogin ? "เข้าสู่ระบบ" : "สร้างบัญชี"}</h1>
          <form className="login-form" onSubmit={handleSubmit}>
            {isLogin ? null : (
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
            )}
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
                autoComplete={isLogin ? "current-password" : "new-password"}
                minLength={8}
                onChange={(event) => setPassword(event.target.value)}
                required
                type="password"
                value={password}
              />
            </label>
            {isLogin ? (
              <button
                aria-expanded={totpOpen}
                className="login-totp"
                onClick={() => (totpOpen ? closeTotp() : setTotpOpen(true))}
                type="button"
              >
                {totpOpen ? (
                  <Minus aria-hidden="true" size={16} />
                ) : (
                  <Plus aria-hidden="true" size={16} />
                )}
                ใช้รหัสยืนยันสองขั้นตอน (TOTP)
              </button>
            ) : null}
            {isLogin && totpOpen ? (
              <label>
                รหัสยืนยัน 6 หลัก
                <input
                  autoComplete="one-time-code"
                  autoFocus
                  inputMode="numeric"
                  maxLength={6}
                  onChange={(event) => setTotpCode(event.target.value)}
                  pattern="[0-9]{6}"
                  value={totpCode}
                />
              </label>
            ) : null}
            {authMutation.isError ? (
              <p className="login-error" role="alert">
                {authMutation.error instanceof Error
                  ? authMutation.error.message
                  : "เข้าสู่ระบบไม่สำเร็จ"}
              </p>
            ) : null}
            <button
              className="login-submit"
              disabled={authMutation.isPending}
              type="submit"
            >
              {authMutation.isPending
                ? "กำลังตรวจสอบ"
                : isLogin
                  ? "เข้าสู่ระบบ"
                  : "สร้างบัญชีและเข้าใช้งาน"}
              <ArrowRight aria-hidden="true" size={20} />
            </button>
          </form>
          <p className="login-switch">
            {isLogin ? "ยังไม่มีบัญชี?" : "มีบัญชีแล้ว?"}{" "}
            <Link
              onClick={() => {
                authMutation.reset();
                closeTotp();
              }}
              state={returnState}
              to={isLogin ? "/register" : "/login"}
            >
              {isLogin ? "สร้างบัญชี" : "เข้าสู่ระบบ"}
            </Link>
          </p>
        </section>
        <Suspense fallback={<div className="login-art" />}>
          <HouseShowcase />
        </Suspense>
      </div>
    </main>
  );
}
