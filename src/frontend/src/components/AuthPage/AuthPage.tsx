import { ArrowRight, Minus, Plus } from "lucide-react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  type ComponentType,
  type FormEvent,
  lazy,
  Suspense,
  useEffect,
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
export type ReturnState = {
  returnTo?: string;
  planSelection?: {
    project: string;
    run: string;
    floor: string;
    layers: string[];
  };
} | null;

function authError(error: unknown, isLogin: boolean) {
  if (error instanceof Error && error.message && !/[ก-๛]/.test(error.message)) {
    return error.message;
  }
  if (error instanceof ApiError) {
    if (error.code === TOTP_REQUIRED) return "Enter a valid verification code.";
    if (error.code === "E401001") return "Invalid email or password.";
    if (error.status === 429) return "Too many attempts. Try again later.";
  }
  return isLogin ? "Sign in failed. Try again." : "Could not create account.";
}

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

  // Leave the protected route before clearing the refused session. Otherwise
  // its guard can start another refresh with the same rejected cookie.
  useEffect(() => {
    if (!returnState?.planSelection) return;
    useAuthStore.getState().clearAuth();
    queryClient.clear();
  }, [queryClient, returnState?.planSelection]);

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
      navigate(returnState?.returnTo ?? "/", {
        replace: true,
        state: returnState?.planSelection
          ? { planSelection: returnState.planSelection }
          : null,
      });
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
    <main className="login-page" lang="en">
      <div className="login-screen">
        <section aria-labelledby="auth-title" className="auth-card login-card">
          <div className="login-brand">
            <svg aria-hidden="true" fill="currentColor" viewBox="0 0 44 48">
              <path d="M1 12 22 1 43 12 34 17 22 11 10 17Z M1 21 10 16 43 33 34 38Z M1 35 10 30 22 36 34 30 43 35 22 46Z" />
            </svg>
            <b>SCAFFOLD</b>
          </div>
          {import.meta.env.VITE_AGY_TEST === "true" ? (
            <p className="eyebrow">AGY TEST · Synthetic data only</p>
          ) : null}
          <h1 id="auth-title">{isLogin ? "Sign in" : "Create account"}</h1>
          <form className="login-form" onSubmit={handleSubmit}>
            {isLogin ? null : (
              <label>
                Display name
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
              Email
              <input
                autoComplete="email"
                onChange={(event) => setEmail(event.target.value)}
                required
                type="email"
                value={email}
              />
            </label>
            <label>
              Password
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
                Use two-factor code (TOTP)
              </button>
            ) : null}
            {isLogin && totpOpen ? (
              <label>
                6-digit verification code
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
                {authError(authMutation.error, isLogin)}
              </p>
            ) : null}
            <button
              className="login-submit"
              disabled={authMutation.isPending}
              type="submit"
            >
              {authMutation.isPending
                ? isLogin
                  ? "Signing in..."
                  : "Creating account..."
                : isLogin
                  ? "Sign in"
                  : "Create account & sign in"}
              <ArrowRight aria-hidden="true" size={20} />
            </button>
          </form>
          <p className="login-switch">
            {isLogin ? "Don't have an account?" : "Already have an account?"}{" "}
            <Link
              onClick={() => {
                authMutation.reset();
                closeTotp();
              }}
              state={returnState}
              to={isLogin ? "/register" : "/login"}
            >
              {isLogin ? "Create account" : "Sign in"}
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
