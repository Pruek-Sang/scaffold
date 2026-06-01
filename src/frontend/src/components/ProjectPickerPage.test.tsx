import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

const mockNavigate = vi.fn();

vi.mock("react-router-dom", async () => {
  const actual =
    await vi.importActual<typeof import("react-router-dom")>(
      "react-router-dom",
    );
  return { ...actual, useNavigate: () => mockNavigate };
});

vi.mock("../stores/authStore", () => ({
  useAuthStore: vi.fn(() => ({
    accessToken: "mock-token",
    user: { id: "user-1", display_name: "Test User", roles: ["User"] },
    clearAuth: vi.fn(),
    setAccessToken: vi.fn(),
    setUser: vi.fn(),
  })),
}));

import * as api from "../services/scaffoldApi";
import { ProjectPickerPage } from "./ProjectPickerPage";

function createWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  return ({ children }: { children: ReactNode }) => (
    <MemoryRouter>
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    </MemoryRouter>
  );
}

const mockProjectsPage: api.ApiPage<api.ProjectRead> = {
  items: [
    {
      code: "P001",
      created_at: "2026-01-01T00:00:00Z",
      id: "proj-001",
      name: "House Test",
      owner_id: "owner-1",
      status: "active",
      updated_at: "2026-01-01T00:00:00Z",
    },
    {
      code: "P002",
      created_at: "2026-02-01T00:00:00Z",
      id: "proj-002",
      name: "Condo Project",
      owner_id: "owner-1",
      status: "draft",
      updated_at: "2026-02-01T00:00:00Z",
    },
  ],
  limit: 20,
  offset: 0,
  total: 2,
};

const emptyPage: api.ApiPage<api.ProjectRead> = {
  items: [],
  total: 0,
  offset: 0,
  limit: 20,
};

describe("ProjectPickerPage", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("renders project list from mocked API", async () => {
    vi.spyOn(api, "fetchProjects").mockResolvedValue(mockProjectsPage);

    render(<ProjectPickerPage target="brief" />, { wrapper: createWrapper() });

    expect(await screen.findByText("House Test")).toBeInTheDocument();
    expect(screen.getByText("Condo Project")).toBeInTheDocument();
    expect(screen.getByTestId("project-picker")).toBeInTheDocument();
  });

  it("click on project navigates to the correct route", async () => {
    vi.spyOn(api, "fetchProjects").mockResolvedValue(mockProjectsPage);
    const user = userEvent.setup();

    render(<ProjectPickerPage target="brief" />, { wrapper: createWrapper() });

    const firstButton = await screen.findByTestId(
      "project-picker-item-proj-001",
    );
    expect(firstButton).toBeInTheDocument();
    expect(firstButton).toHaveTextContent("House Test");

    await user.click(
      within(firstButton).getByRole("button", {
        name: /^House Test\s+P001 \/ active$/i,
      }),
    );
    expect(mockNavigate).toHaveBeenCalledWith("/projects/proj-001/brief");
  });

  it("archives a project through the real API contract and keeps audit deletion non-destructive", async () => {
    vi.spyOn(api, "fetchProjects").mockResolvedValue(mockProjectsPage);
    const archiveSpy = vi.spyOn(api, "archiveProject").mockResolvedValue();
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);
    const user = userEvent.setup();

    render(<ProjectPickerPage target="brief" />, { wrapper: createWrapper() });

    await screen.findByText("House Test");
    await user.click(screen.getByTestId("project-archive-button-proj-001"));

    await waitFor(() => {
      expect(archiveSpy).toHaveBeenCalled();
    });
    expect(archiveSpy.mock.calls[0]?.[0]).toBe("proj-001");
    expect(confirmSpy).toHaveBeenCalledWith(
      expect.stringContaining("audit evidence is retained"),
    );
  });

  it("shows create button and form when no projects exist", async () => {
    vi.spyOn(api, "fetchProjects").mockResolvedValue(emptyPage);
    const user = userEvent.setup();

    render(<ProjectPickerPage target="brief" />, { wrapper: createWrapper() });

    // Should show empty state first with create button
    expect(await screen.findByText("ยังไม่มีโปรเจกต์")).toBeInTheDocument();
    const createButton = screen.getByTestId("picker-create-button");
    expect(createButton).toBeInTheDocument();

    // Click create button -> should show create form (async state update)
    await user.click(createButton);
    expect(
      await screen.findByTestId("create-project-form"),
    ).toBeInTheDocument();
    expect(screen.getByTestId("project-name-input")).toBeInTheDocument();
    expect(screen.getByTestId("project-code-input")).toBeInTheDocument();
    expect(screen.getByTestId("create-project-submit")).toBeInTheDocument();
  });

  it("shows loading state", () => {
    vi.spyOn(api, "fetchProjects").mockImplementationOnce(
      () => new Promise(() => {}),
    );

    render(<ProjectPickerPage target="documents" />, {
      wrapper: createWrapper(),
    });

    expect(screen.getByText("กำลังโหลดรายการโปรเจกต์...")).toBeInTheDocument();
  });

  it("shows error state when fetch fails", async () => {
    vi.spyOn(api, "fetchProjects").mockRejectedValue(
      new Error("Network error"),
    );

    render(<ProjectPickerPage target="brief" />, { wrapper: createWrapper() });

    expect(
      await screen.findByText("โหลดโปรเจกต์ไม่สำเร็จ"),
    ).toBeInTheDocument();
  });

  it("shows create button when projects exist and clicking opens form", async () => {
    vi.spyOn(api, "fetchProjects").mockResolvedValue(mockProjectsPage);
    const user = userEvent.setup();

    render(<ProjectPickerPage target="canvas" />, { wrapper: createWrapper() });

    // Wait for projects to render
    await screen.findByText("House Test");
    const createButton = screen.getByTestId("picker-create-button");
    expect(createButton).toBeInTheDocument();
    expect(createButton).toHaveTextContent("สร้างโปรเจกต์ใหม่");

    // Click the create button (async state update)
    await user.click(createButton);
    expect(
      await screen.findByTestId("create-project-form"),
    ).toBeInTheDocument();
  });
});
