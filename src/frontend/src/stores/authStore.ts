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
