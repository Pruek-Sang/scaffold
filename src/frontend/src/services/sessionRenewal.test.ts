import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { storeRenewedToken, useAuthStore } from "../stores/authStore";
import {
  configureAuthTokenProvider,
  configureAuthTokenRenewal,
  createDesignRun,
  downloadExportFile,
  downloadProjectPackage,
  fetchDesignRunExports,
  packageDownloadError,
} from "./scaffoldApi";

const jwt = (sub: string, serial: number) =>
  `head.${btoa(JSON.stringify({ sub, serial }))}.sign${serial}`;
const OLD = jwt("user-1", 1);
const NEW = jwt("user-1", 2);
const OTHER = jwt("user-2", 3);

const json = (payload: unknown, status = 200) =>
  new Response(JSON.stringify(payload), {
    headers: { "Content-Type": "application/json" },
    status,
  });
const refused = (code = "E401001") =>
  json({ detail: { code, message: "Token expired or invalid" } }, 401);

/** A server that accepts one token and hands out another on refresh. */
function server(refresh: () => Response | Promise<Response>, accepted = NEW) {
  const calls = { refresh: 0, sent: [] as string[] };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit) => {
      if (url.endsWith("/auth/refresh")) {
        calls.refresh += 1;
        return refresh();
      }
      const token = new Headers(init.headers).get("Authorization") ?? "";
      calls.sent.push(`${init.method} ${token}`);
      if (token !== `Bearer ${accepted}`) return refused();
      return url.includes("/download")
        ? new Response("%PDF", {
            headers: { "Content-Type": "application/pdf" },
          })
        : json([]);
    }),
  );
  return calls;
}

describe("an access token that expires during work", () => {
  const restart = vi.fn();

  beforeEach(() => {
    localStorage.clear();
    restart.mockReset();
    useAuthStore.setState({ accessToken: OLD, session: 4, user: null });
    configureAuthTokenProvider(() => useAuthStore.getState().accessToken);
    configureAuthTokenRenewal((expired, renewed) =>
      storeRenewedToken(expired, renewed, restart),
    );
  });

  afterEach(() => {
    configureAuthTokenProvider(() => null);
    configureAuthTokenRenewal(null);
    useAuthStore.setState({ accessToken: null, session: 0, user: null });
    vi.unstubAllGlobals();
  });

  it("is renewed once for all requests and keeps the open page", async () => {
    const calls = server(() => json({ access_token: NEW }));
    await Promise.all([
      fetchDesignRunExports("run-1"),
      fetchDesignRunExports("run-2"),
      downloadExportFile("file-1"),
    ]);
    expect(calls.refresh).toBe(1);
    expect(calls.sent).toHaveLength(6);
    // The session number stays, so drafts and polling on the page go on.
    expect(useAuthStore.getState()).toMatchObject({
      accessToken: NEW,
      session: 4,
    });
    expect(restart).not.toHaveBeenCalled();
  });

  it("asks for a refused renewal only once", async () => {
    const calls = server(() => json({ detail: { code: "E429001" } }, 429));
    for (let turn = 0; turn < 3; turn += 1) {
      await expect(fetchDesignRunExports("run-1")).rejects.toMatchObject({
        status: 401,
      });
    }
    expect(calls.refresh).toBe(1);
  });

  it("asks for a new sign-in when a package cannot renew the session", async () => {
    const calls = server(() => refused());
    const result = downloadProjectPackage("project-1", "preview", "run-1");
    await expect(result).rejects.toMatchObject({ status: 401 });
    const message = await result.catch(packageDownloadError);
    expect(message).toContain("เซสชันหมดอายุ");
    expect(message).toContain("เข้าสู่ระบบ");
    expect(message).not.toContain("กรุณาลองใหม่");
    expect(message).not.toContain("Token expired");
    expect(calls.refresh).toBe(1);
    expect(calls.sent).toEqual([`GET Bearer ${OLD}`]);
  });

  it("tries again after a lost connection", async () => {
    let online = false;
    const calls = server(() => {
      if (!online) throw new TypeError("Failed to fetch");
      return json({ access_token: NEW });
    });
    await expect(fetchDesignRunExports("run-1")).rejects.toMatchObject({
      status: 401,
    });
    online = true;
    await fetchDesignRunExports("run-1");
    expect(calls.refresh).toBe(2);
  });

  it("does not renew after sign-out", async () => {
    const calls = server(() => json({ access_token: NEW }));
    localStorage.setItem("scaffold.signedOut", "1");
    await expect(fetchDesignRunExports("run-1")).rejects.toMatchObject({
      status: 401,
    });
    expect(calls.refresh).toBe(0);
  });

  it("drops a renewal that arrives after the page signed out", async () => {
    const calls = server(() => {
      useAuthStore.getState().clearAuth();
      return json({ access_token: NEW });
    });
    await expect(fetchDesignRunExports("run-1")).rejects.toMatchObject({
      status: 401,
    });
    expect(calls.sent).toHaveLength(1);
    expect(useAuthStore.getState().accessToken).toBeNull();
  });

  it("starts the page again when the cookie belongs to another account", async () => {
    const calls = server(() => json({ access_token: OTHER }), OTHER);
    await expect(fetchDesignRunExports("run-1")).rejects.toMatchObject({
      status: 401,
    });
    expect(restart).toHaveBeenCalledTimes(1);
    expect(calls.sent).toHaveLength(1);
    expect(useAuthStore.getState().accessToken).toBe(OLD);
  });

  it("leaves other refusals and explicit tokens alone", async () => {
    const calls = { refresh: 0 };
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.endsWith("/auth/refresh")) calls.refresh += 1;
        return refused("E401002");
      }),
    );
    await expect(createDesignRun("project-1", "spec-1")).rejects.toMatchObject({
      code: "E401002",
    });
    expect(calls.refresh).toBe(0);
  });
});
