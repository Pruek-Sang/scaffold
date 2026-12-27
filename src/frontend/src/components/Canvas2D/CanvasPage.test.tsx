import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import * as api from "../../services/scaffoldApi";
import CanvasPage from "./CanvasPage";
import FixtureList from "./FixtureList";
import { samplePlan } from "./planLayers.fixture";
import type { FloorLayoutDTO } from "./types";

vi.mock("./CanvasViewport", () => ({
  default: ({
    visible,
    systems,
  }: {
    visible: ReadonlySet<string>;
    systems?: { devices: { id: string }[] };
  }) => (
    <div
      data-testid="canvas-viewport"
      data-visible={[...visible].join()}
      data-devices={systems?.devices.map((row) => row.id).join()}
    >
      Canvas viewport
    </div>
  ),
}));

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

describe("CanvasPage", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("uses the route-scoped project id and renders canvas data", async () => {
    const fetchCanvasMock = vi.spyOn(api, "fetchCanvasData").mockResolvedValue({
      floors: [
        {
          floor_id: "floor-1",
          floor_name: "Floor 1",
          floor_number: 1,
          circulation_component_count: 0,
          circulation_connected_room_count: 0,
          circulation_room_count: 0,
          circulation_status: "empty",
          geometry_lineage_status: "empty",
          layout_source_status: "empty",
          layout_variant: "area_rows",
          rooms: [],
          wall_segments: [],
          openings: [],
          origin_x: 0,
          origin_y: 0,
          total_length: 10,
          total_width: 8,
        },
      ],
      project_id: "proj-route",
      project_name: "Route Project",
      run_id: "run-1",
      spec_version: 1,
    });
    const fetchProjectsMock = vi.spyOn(api, "fetchProjects");

    render(<CanvasPage projectId="proj-route" />, { wrapper: createWrapper() });

    expect(await screen.findByText("Route Project")).toBeInTheDocument();
    expect(screen.getByTestId("canvas-viewport")).toBeInTheDocument();
    const layers = () =>
      screen.getByTestId("canvas-viewport").dataset.visible!.split(",");
    fireEvent.click(screen.getByRole("button", { name: /^ตัวช่วยอ่านผัง/ }));
    const grid = screen.getByRole("checkbox", { name: "เส้นตาราง 1 ม." });
    fireEvent.click(grid);
    expect(layers()).not.toContain("grid");
    expect(layers()).toContain("rooms");
    fireEvent.click(grid);
    expect(layers()).toContain("grid");
    // Systems load for the open run, without the 3D view or the blueprint.
    const requestMock = vi.spyOn(api, "apiRequest").mockResolvedValue({
      ...samplePlan(),
      project_id: "proj-route",
      lineage: { design_run_id: "run-1", spec_id: "s" },
      storeys: [
        { id: "floor-1", floor_number: 1, elevation_m: 0 },
        ...samplePlan().storeys.map((row) => ({
          ...row,
          elevation_m: row.elevation_m + 3,
        })),
      ],
    });
    fireEvent.click(screen.getByRole("checkbox", { name: "ดวงโคม" }));
    await waitFor(() =>
      expect(screen.getByTestId("canvas-viewport")).toHaveAttribute(
        "data-devices",
        "",
      ),
    );
    expect(requestMock.mock.calls.map(([path]) => path)).toEqual([
      "/projects/proj-route/design-runs/run-1/bim/scene.json?view=plan",
    ]);
    expect(layers()).toContain("lights");
    expect(
      screen.getByRole("checkbox", { name: "ดวงโคม" }),
    ).toHaveAccessibleDescription("ไม่มีบนชั้นนี้");
    const activeTab = screen.getByRole("tab", { name: /Floor 1/ });
    const tabPanel = screen.getByRole("tabpanel");
    expect(tabPanel).toHaveClass("canvas-floor-panel");
    expect(tabPanel).toHaveAttribute("aria-labelledby", activeTab.id);
    expect(activeTab).toHaveAttribute("aria-controls", tabPanel.id);
    expect(tabPanel).not.toContainElement(screen.getByRole("tablist"));
    expect(fetchCanvasMock).toHaveBeenCalledWith(
      "proj-route",
      undefined,
      expect.any(AbortSignal),
    );
    expect(fetchProjectsMock).not.toHaveBeenCalled();
  });

  it("stays on the upper floor while whole system groups are switched", async () => {
    const floor = (number: number) => ({
      floor_id: `f${number}`,
      floor_name: `Floor ${number}`,
      floor_number: number,
      circulation_component_count: 0,
      circulation_connected_room_count: 0,
      circulation_room_count: 0,
      circulation_status: "empty" as const,
      geometry_lineage_status: "empty" as const,
      layout_source_status: "empty" as const,
      layout_variant: "area_rows" as const,
      rooms: [],
      wall_segments: [],
      openings: [],
      origin_x: 0,
      origin_y: 0,
      total_length: 10,
      total_width: 8,
    });
    vi.spyOn(api, "fetchCanvasData").mockResolvedValue({
      floors: [floor(1), floor(2)],
      project_id: "p",
      project_name: "Two floors",
      run_id: "r",
      spec_version: 1,
    });
    const request = vi.spyOn(api, "apiRequest").mockResolvedValue(samplePlan());
    render(<CanvasPage projectId="p" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByRole("tab", { name: /Floor 2/ }));
    for (const name of [/^ไฟฟ้า.* ทั้งกลุ่ม$/, /^สุขาภิบาล.* ทั้งกลุ่ม$/]) {
      const group = screen.getByRole("checkbox", { name });
      for (const on of [true, false]) {
        fireEvent.click(group);
        if (on)
          await waitFor(() =>
            expect(screen.getByTestId("canvas-viewport")).toHaveAttribute(
              "data-devices",
            ),
          );
        expect(group).toHaveProperty("checked", on);
        expect(screen.getByRole("tab", { name: /Floor 2/ })).toHaveAttribute(
          "aria-selected",
          "true",
        );
      }
    }
    expect(request).toHaveBeenCalled();
  });

  it("uses the requested design run in both the query and API contract", async () => {
    const fetchCanvasMock = vi.spyOn(api, "fetchCanvasData").mockResolvedValue({
      floors: [
        {
          floor_id: "floor-1",
          floor_name: "Floor 1",
          floor_number: 1,
          circulation_component_count: 0,
          circulation_connected_room_count: 0,
          circulation_room_count: 0,
          circulation_status: "empty",
          geometry_lineage_status: "empty",
          layout_source_status: "empty",
          layout_variant: "area_rows",
          rooms: [],
          wall_segments: [],
          openings: [],
          origin_x: 0,
          origin_y: 0,
          total_length: 10,
          total_width: 8,
        },
      ],
      project_id: "proj-route",
      project_name: "Run-scoped Project",
      run_id: "run-verified",
      spec_version: 1,
    });

    const wrapper = ({ children }: { children: ReactNode }) => (
      <MemoryRouter initialEntries={["/canvas?run_id=run-verified"]}>
        <QueryClientProvider
          client={
            new QueryClient({
              defaultOptions: { queries: { retry: false } },
            })
          }
        >
          {children}
        </QueryClientProvider>
      </MemoryRouter>
    );

    render(<CanvasPage projectId="proj-route" />, { wrapper });

    expect(await screen.findByText("Run-scoped Project")).toBeInTheDocument();
    expect(fetchCanvasMock).toHaveBeenCalledWith(
      "proj-route",
      "run-verified",
      expect.any(AbortSignal),
    );
  });

  it("lists the drawn fixture codes by room and says when a run has none", () => {
    const floor = {
      rooms: [
        { room_id: "b3", name: "Bathroom 3" },
        { room_id: "bed", name: "Bedroom" },
      ],
      fixtures: [
        { fixture_id: "1", room_id: "b3", tag: "L02-WC-02" },
        { fixture_id: "2", room_id: "b3", tag: "L02-SHR-02" },
      ],
    } as FloorLayoutDTO;
    const { rerender } = render(<FixtureList floor={floor} />);
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
    expect(screen.getByRole("listitem")).toHaveTextContent(
      "Bathroom 3: L02-WC-02, L02-SHR-02",
    );
    rerender(<FixtureList floor={{ ...floor, fixtures: [] }} />);
    expect(screen.getByText("ชั้นนี้ไม่มีสุขภัณฑ์")).toBeInTheDocument();
    rerender(<FixtureList floor={{ ...floor, fixtures: undefined }} />);
    expect(screen.getByText(/ไม่มีบันทึกตำแหน่งสุขภัณฑ์/)).toBeInTheDocument();
  });

  it("shows a guided brief action when the project has no canvas model", async () => {
    vi.spyOn(api, "fetchCanvasData").mockRejectedValue(new Error("No floors"));

    render(<CanvasPage projectId="proj-empty" />, { wrapper: createWrapper() });

    expect(
      await screen.findByText("Canvas is waiting for a generated model"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Return to Brief Mode" }),
    ).toHaveAttribute("href", "/projects/proj-empty/brief");
  });
});
