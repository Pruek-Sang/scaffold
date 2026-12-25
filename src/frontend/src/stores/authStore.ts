import { create } from "zustand";

import type { CurrentUser } from "../services/scaffoldApi";

type AuthState = {
  session: number;
  accessToken: string | null;
  user: CurrentUser | null;
  clearAuth: () => void;
  setAccessToken: (token: string | null) => void;
  setUser: (user: CurrentUser | null) => void;
};

export const useAuthStore = create<AuthState>((set) => ({
  session: 0,
  accessToken: null,
  user: null,
  clearAuth: () =>
    set((state) => ({
      accessToken: null,
      user: null,
      session: state.session + 1,
    })),
  setAccessToken: (token) =>
    set((state) =>
      state.accessToken === token
        ? state
        : { accessToken: token, user: null, session: state.session + 1 },
    ),
  setUser: (user) =>
    set((state) => ({
      user,
      session: state.session + Number(state.user?.id !== user?.id),
    })),
}));

function tokenSubject(token: string): unknown {
  try {
    const payload = token.split(".")[1] ?? "";
    return JSON.parse(atob(payload.replace(/-/g, "+").replace(/_/g, "/"))).sub;
  } catch {
    return undefined;
  }
}

/**
 * Replaces an expired token without ending the session on screen.
 * Another tab may have signed in with a different account since. Its cookie
 * answers for that account, so the page starts again instead of mixing both.
 */
export function storeRenewedToken(
  expired: string,
  renewed: string,
  restart: () => void = () => window.location.reload(),
): boolean {
  if (useAuthStore.getState().accessToken !== expired) return false;
  const subject = tokenSubject(expired);
  if (subject === undefined || subject !== tokenSubject(renewed)) {
    restart();
    return false;
  }
  useAuthStore.setState({ accessToken: renewed });
  return true;
}
