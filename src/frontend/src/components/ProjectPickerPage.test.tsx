import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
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

    render(<ProjectPickerPage target="brief" />, { wrapper: createWrapper() });

    const firstButton = await screen.findByTestId(
      "project-picker-item-proj-001",
    );
    expect(firstButton).toBeInTheDocument();
    expect(firstButton).toHaveTextContent("House Test");

    firstButton.click();
    expect(mockNavigate).toHaveBeenCalledWith("/projects/proj-001/brief");
  });

  it("shows empty state when no projects exist", async () => {
    vi.spyOn(api, "fetchProjects").mockResolvedValue({
      items: [],
      total: 0,
      offset: 0,
      limit: 20,
    });

    render(<ProjectPickerPage target="canvas" />, { wrapper: createWrapper() });

    expect(await screen.findByText("ยังไม่มีโปรเจกต์")).toBeInTheDocument();
    expect(screen.getByText(/สร้างโปรเจกต์ใหม่/)).toBeInTheDocument();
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
});
