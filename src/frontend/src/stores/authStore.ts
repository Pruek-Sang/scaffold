import { create } from "zustand";

import type { CurrentUser } from "../services/scaffoldApi";

type AuthState = {
  accessToken: string | null;
  user: CurrentUser | null;
  clearAuth: () => void;
  setAccessToken: (token: string | null) => void;
  setUser: (user: CurrentUser | null) => void;
};

export const useAuthStore = create<AuthState>((set) => ({
  accessToken: null,
  user: null,
  clearAuth: () => set({ accessToken: null, user: null }),
  setAccessToken: (token) => set({ accessToken: token }),
  setUser: (user) => set({ user }),
}));
