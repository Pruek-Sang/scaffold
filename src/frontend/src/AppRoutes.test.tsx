import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import App from "./App";
import * as api from "./services/scaffoldApi";
import { useAuthStore } from "./stores/authStore";
import { getActivePage, getInitialTheme } from "./workspaceNavigation";

const tokensOnScreen = vi.hoisted((): (string | null)[] => []);

vi.mock("./WorkspaceShell", () => ({
  FullPageStatus: () => null,
  WorkspaceShell: () => {
    const { pathname, search, hash } = useLocation();
    // The real page asks for its projects as soon as it is on screen.
    tokensOnScreen.push(useAuthStore.getState().accessToken);
    return <output>{pathname + search + hash}</output>;
  },
}));

afterEach(() => {
  cleanup();
  tokensOnScreen.length = 0;
  useAuthStore.getState().clearAuth();
  vi.restoreAllMocks();
  window.history.replaceState(null, "", "/");
});

it.each([
  ["/architecture", "/canvas"],
  ["/p/PRJ-01", "/projects/project-01/canvas"],
  [
    "/projects/project-01/engineer/review",
    "/projects/project-01/engineer/review",
  ],
])(
  "resolves %s inside the authenticated route without losing search or hash",
  async (path, target) => {
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    useAuthStore.getState().setAccessToken("test");
    vi.spyOn(api, "fetchCurrentUser").mockResolvedValue({
      id: "owner",
      display_name: "Owner",
      email: "user@example.test",
      is_active: true,
      is_superuser: false,
      roles: [],
    });
    const lookup = vi.spyOn(api, "fetchProjectByCode").mockResolvedValue({
      id: "project-01",
      owner_id: "owner",
      code: "PRJ-01",
      name: "Test",
      status: "draft",
      created_at: "",
      updated_at: "",
    });
    const suffix = "?theme=day&run=abc%2F123#detail";
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={[path + suffix]}>
          <App />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    await waitFor(() =>
      expect(screen.getByRole("status").textContent).toBe(target + suffix),
    );
    expect(lookup).toHaveBeenCalledTimes(path.startsWith("/p/") ? 1 : 0);
  },
);

it("preserves legacy page selection, including the root dashboard and Night CAD", () => {
  expect(getInitialTheme()).toBe("night");
  window.history.replaceState(null, "", "/?a=1&theme=day");
  expect(getInitialTheme()).toBe("day");
  expect(getActivePage("/")).toBe("dashboard");
  expect(getActivePage("/projects/one")).toBe("project");
  for (const page of ["brief", "canvas", "documents", "schedule"]) {
    expect(getActivePage("/projects/one/" + page)).toBe(page);
  }
  for (const page of [
    "catalog",
    "brief",
    "canvas",
    "documents",
    "command",
    "handoff",
    "validation",
    "audit",
  ]) {
    expect(getActivePage("/" + page)).toBe(page);
  }
  expect(getActivePage("/projects/one/engineer/review")).toBe("engineerReview");
});

it.each([
  [429, true],
  [401, false],
])(
  "returns to the open run after signing in again (%s)",
  async (status, limited) => {
    const target = "/projects/p1/documents?run_id=draft-4#boq";
    vi.spyOn(api, "refreshSession").mockRejectedValue(
      new api.ApiError("refused", status, null, undefined, 2739),
    );
    vi.spyOn(api, "loginUser").mockResolvedValue({
      access_token: "fresh",
      expires_in: 900,
      token_type: "bearer",
    });
    vi.spyOn(api, "fetchCurrentUser").mockResolvedValue({
      id: "owner",
      display_name: "Owner",
      email: "user@example.test",
      is_active: true,
      is_superuser: false,
      roles: [],
    });
    render(
      <QueryClientProvider
        client={
          new QueryClient({ defaultOptions: { queries: { retry: false } } })
        }
      >
        <MemoryRouter initialEntries={[target]}>
          <App />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    if (limited) {
      // The server said 2,739 seconds, so the card must not claim a full hour.
      expect(await screen.findByRole("alert")).toHaveTextContent("46 นาที");
      fireEvent.click(screen.getByRole("link", { name: "เข้าสู่ระบบ" }));
    }
    fireEvent.change(await screen.findByLabelText("Email"), {
      target: { value: "user@example.test" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "synthetic-pass" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() =>
      expect(screen.getByRole("status").textContent).toBe(target),
    );
  },
);

it("shows no page before the renewed token is stored", async () => {
  vi.spyOn(api, "refreshSession").mockResolvedValue({
    access_token: "renewed",
    token_type: "bearer",
  } as Awaited<ReturnType<typeof api.refreshSession>>);
  vi.spyOn(api, "fetchCurrentUser").mockResolvedValue({
    id: "owner",
    display_name: "Owner",
    email: "user@example.test",
    is_active: true,
    is_superuser: false,
    roles: [],
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={["/canvas"]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  await waitFor(() =>
    expect(screen.getByRole("status").textContent).toBe("/canvas"),
  );
  expect(tokensOnScreen).not.toContain(null);
});
