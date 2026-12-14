import { useLayoutEffect, useMemo } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { ApiError } from "../../services/scaffoldApi";
import { useAuthStore } from "../../stores/authStore";

type Action = "turn" | "edit" | "run";

function read(key: string) {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

// React may batch two clicks before isPending is rendered. Acquire synchronously.
// Each mounted project/session owns its callbacks and its last observed draft.
export function useBriefGuard(
  projectId: string,
  warn: (message: string) => void,
) {
  const navigate = useNavigate();
  const client = useQueryClient();
  const owner = useAuthStore((state) => state.user?.id);
  const session = useAuthStore((state) => state.session);
  const key = owner
    ? `scaffold.brief.v2.${owner}.${projectId}`
    : `scaffold.brief.v1.${projectId}`;
  const guard = useMemo(() => {
    let mounted = false;
    let busy: Action | undefined;
    let last = read(key);
    let stale = false;
    const current = () => {
      if (!mounted || useAuthStore.getState().session !== session) return false;
      if (!stale && read(key) !== last) {
        stale = true;
        warn("อีกแท็บแก้ไข Brief แล้ว กรุณาโหลดหน้าใหม่ก่อนทำรายการต่อ");
      }
      return !stale;
    };
    return {
      key,
      mount() {
        mounted = true;
        const check = (event: StorageEvent) => {
          if (event.key === key) current();
        };
        window.addEventListener("storage", check);
        return () => {
          mounted = false;
          window.removeEventListener("storage", check);
        };
      },
      load: () => last,
      save(value: string) {
        if (busy || !current()) return;
        try {
          window.localStorage.setItem(key, value);
          last = value;
        } catch {
          /* Restricted storage */
        }
      },
      begin(action: Action) {
        if (busy || !current()) return false;
        busy = action;
        return true;
      },
      finish(action: Action) {
        if (busy === action) busy = undefined;
      },
      current,
      accept(error: unknown) {
        if (!current()) return false;
        if (error instanceof ApiError && error.status === 401) {
          useAuthStore.getState().clearAuth();
          client.clear();
          navigate("/login", { replace: true });
          return false;
        }
        if (error instanceof ApiError && error.code === "STALE_BRIEF") {
          stale = true;
          warn("อีกแท็บกำลังแก้ไข Brief กรุณาโหลดหน้าใหม่เพื่ออ่านคำตอบล่าสุด");
          return false;
        }
        return true;
      },
      async send<T>(fn: () => Promise<T>): Promise<T> {
        function sendIfCurrent() {
          if (!current()) throw new Error("Inactive Brief session");
          return fn();
        }
        if (!navigator.locks) return sendIfCurrent();
        return navigator.locks.request(
          key,
          { ifAvailable: true },
          async (lock) => {
            if (!lock)
              throw new ApiError(
                "Brief busy in another tab",
                409,
                "STALE_BRIEF",
              );
            return sendIfCurrent();
          },
        );
      },
    };
  }, [client, key, navigate, session, warn]);
  useLayoutEffect(() => guard.mount(), [guard]);
  return guard;
}
