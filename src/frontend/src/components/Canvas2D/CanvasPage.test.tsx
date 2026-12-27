import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { Link, MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import * as history from "../../services/runHistory";
import * as api from "../../services/scaffoldApi";
import { useAuthStore } from "../../stores/authStore";
import { AuthPage } from "../AuthPage/AuthPage";
import CanvasPage from "./CanvasPage";
import FixtureList from "./FixtureList";
import { LAYER_GROUPS } from "./planLayers";
import { samplePlan } from "./planLayers.fixture";
import type { CanvasDataDTO, FloorLayoutDTO, RoomLayoutDTO } from "./types";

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

function planOf(
  run: string,
  version: number,
  is_latest: boolean,
): CanvasDataDTO {
  const room = (room_code: string, name: string): RoomLayoutDTO => ({
    area_m2: 10,
    design_run_id: run,
    dimension_source: "persisted_boundary",
    geometry_lineage_status: "run_scoped",
    length: 2.5,
    name,
    room_code,
    room_id: name,
    room_type: "bedroom",
    source_spec_id: `spec-${version}`,
    source_status: "preliminary",
    width: 4,
    x: 0,
    y: 0,
  });
  return {
    floors: [
      {
        floor_id: "floor-1",
        floor_name: "Floor 1",
        floor_number: 1,
        circulation_component_count: 0,
        circulation_connected_room_count: 0,
        circulation_room_count: 0,
        circulation_status: "empty",
        geometry_lineage_status: "run_scoped",
        layout_source_status: "preliminary",
        layout_variant: "area_rows",
        rooms: [room("LIV-01", "Living"), room("DIN-01", "Dining")],
        wall_segments: [],
        openings: [],
        origin_x: 0,
        origin_y: 0,
        total_length: 10,
        total_width: 8,
      },
    ],
    is_latest,
    project_id: "p",
    project_name: `Plan V${version}`,
    run_id: run,
    spec_version: version,
  };
}

function historyOf(id: string, version: number, is_current: boolean) {
  const project_id = "p";
  return {
    project_id,
    has_more: false,
    runs: [
      {
        id,
        project_id,
        spec_id: `spec-${version}`,
        version,
        status: "completed",
        created_at: "2026-12-27T00:00:00Z",
        draft_status: null,
        is_current,
      },
    ],
  };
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

  it("returns to the same run, floor and layers after a refused session", async () => {
    const data = planOf("r", 1, true);
    const ground = data.floors[0]!;
    const fetchCanvas = vi.spyOn(api, "fetchCanvasData").mockResolvedValue({
      ...data,
      floors: [
        { ...ground, floor_id: "f2", rooms: [] },
        {
          ...ground,
          floor_id: "f1",
          floor_name: "Upper",
          floor_number: 2,
          rooms: [],
        },
      ],
    });
    vi.spyOn(api, "fetchLayoutDrafts").mockResolvedValue([]);
    const request = vi
      .spyOn(api, "apiRequest")
      .mockRejectedValueOnce(new api.ApiError("private detail", 401))
      .mockResolvedValue(samplePlan());
    vi.spyOn(api, "loginUser").mockResolvedValue({
      access_token: "fresh",
      expires_in: 900,
      token_type: "bearer",
    });
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    client.setQueryData(["old-account"], "private");
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={["/projects/p/canvas"]}>
          <Routes>
            <Route
              path="/projects/p/canvas"
              element={<CanvasPage projectId="p" />}
            />
            <Route path="/login" element={<AuthPage mode="login" />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    await userEvent.click(await screen.findByRole("tab", { name: /Upper/ }));
    await userEvent.click(screen.getByRole("checkbox", { name: "ท่อน้ำดี" }));
    const signIn = await screen.findByRole("button", {
      name: /เข้าสู่ระบบใหม่/,
    });
    await userEvent.click(screen.getByRole("checkbox", { name: "ดวงโคม" }));
    expect(request).toHaveBeenCalledOnce();
    expect(screen.queryByText(/private detail/)).toBeNull();
    expect(screen.getByTestId("canvas-viewport")).not.toHaveAttribute(
      "data-devices",
    );
    await userEvent.click(signIn);
    expect(client.getQueryData(["old-account"])).toBeUndefined();
    fireEvent.change(await screen.findByLabelText("Email"), {
      target: { value: "user@example.test" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "synthetic-pass" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() =>
      expect(screen.getByTestId("canvas-viewport").dataset.devices).toContain(
        "l1",
      ),
    );
    expect(fetchCanvas.mock.calls.at(-1)?.slice(0, 2)).toEqual(["p", "r"]);
    expect(screen.getByRole("tab", { selected: true })).toHaveTextContent(
      "Upper",
    );
    for (const name of ["ท่อน้ำดี", "ดวงโคม"])
      expect(screen.getByRole("checkbox", { name })).toBeChecked();
    expect(request.mock.calls.map(([url]) => url)).toEqual(
      Array(2).fill("/projects/p/design-runs/r/bim/scene.json?view=plan"),
    );
    useAuthStore.getState().clearAuth();
  });

  it("stays on floor 2 when a whole layer group is switched", async () => {
    const data = planOf("r", 1, true);
    const ground = data.floors[0]!;
    vi.spyOn(api, "fetchCanvasData").mockResolvedValue({
      ...data,
      floors: [
        { ...ground, floor_id: "f1", rooms: [] },
        {
          ...ground,
          floor_id: "f2",
          floor_name: "Floor 2",
          floor_number: 2,
          rooms: [],
        },
      ],
    });
    vi.spyOn(api, "fetchLayoutDrafts").mockResolvedValue([]);
    vi.spyOn(api, "apiRequest").mockResolvedValue(samplePlan());
    render(<CanvasPage projectId="p" />, { wrapper: createWrapper() });

    await userEvent.click(await screen.findByRole("tab", { name: /Floor 2/ }));
    const viewport = () => screen.getByTestId("canvas-viewport");
    const onFloor2 = () => {
      const tab = screen.getByRole("tab", { selected: true });
      expect(tab).toHaveTextContent("Floor 2");
      expect(screen.getByRole("tabpanel")).toHaveAttribute(
        "aria-labelledby",
        tab.id,
      );
    };
    onFloor2();

    for (const id of ["electrical", "sanitary"]) {
      const group = LAYER_GROUPS.find((row) => row.id === id)!;
      const layers = group.layers.map((row) => row.id);
      const shown = () => {
        const visible = viewport().dataset.visible!.split(",");
        return layers.filter((layer) => visible.includes(layer));
      };
      const box = screen.getByRole("checkbox", {
        name: `${group.label} ทั้งกลุ่ม`,
      });

      await userEvent.click(box);
      expect(shown()).toEqual(layers);
      onFloor2();
      // The sample run has devices only on floor 1, so floor 2 loads an empty list.
      await waitFor(() =>
        expect(viewport()).toHaveAttribute("data-devices", ""),
      );
      onFloor2();

      await userEvent.click(box);
      expect(shown()).toEqual([]);
      onFloor2();
    }
  });

  it("swaps again from the opened run and keeps V1 and V2 read-only", async () => {
    const versions = ["run-v1"];
    const latest = () => versions[versions.length - 1]!;
    vi.spyOn(api, "fetchCanvasData").mockImplementation(
      async (_project, requested) => {
        const run = requested ?? latest();
        return planOf(run, versions.indexOf(run) + 1, run === latest());
      },
    );
    let reachable = true;
    vi.spyOn(history, "fetchRevisionPage").mockImplementation(
      async (_project, _signal, options) => {
        if (!reachable || !("run" in options)) throw new Error("offline");
        const version = versions.indexOf(options.run) + 1;
        return historyOf(options.run, version, options.run === latest());
      },
    );
    vi.spyOn(api, "fetchLayoutDrafts").mockResolvedValue([]);
    const promoted = (spec_id: string): api.LayoutPromotion => ({
      design_run_id: `run-v${spec_id.slice(5)}`,
      gate_status: "GATE_COMPLETE",
      gates: [],
      source_spec_id: "spec-1",
      spec_id,
      status: "promoted",
    });
    vi.spyOn(api, "fetchLayoutPromotion").mockImplementation(
      async (_project, spec_id) => promoted(spec_id),
    );
    vi.spyOn(api, "previewBoundedLayout").mockResolvedValue({
      draft_id: "draft",
      infeasibility_reasons: [],
      source_fingerprint: "f".repeat(64),
      status: "FEASIBLE",
      warnings: [],
    });
    const commit = vi
      .spyOn(api, "commitBoundedLayout")
      .mockImplementation(async (_project, source_spec_id) => {
        const version = versions.length + 1;
        versions.push(`run-v${version}`);
        return {
          design_run_id: `run-v${version}`,
          promotion: promoted(`spec-${version}`),
          run_status: "completed",
          source_spec_id,
          spec_id: `spec-${version}`,
          version,
        };
      });
    // As in the app, an answer stays fresh long enough to outlive a swap.
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false, staleTime: 20_000 } },
    });
    render(
      <MemoryRouter initialEntries={["/canvas"]}>
        <QueryClientProvider client={client}>
          <CanvasPage projectId="p" />
          <Link to="?run_id=run-v1">open V1</Link>
          <Link to="?run_id=run-v3">open V3</Link>
          <Link to="/canvas">open main</Link>
        </QueryClientProvider>
      </MemoryRouter>,
    );
    const swap = async () => {
      fireEvent.change(await screen.findByLabelText("ห้องแรก"), {
        target: { value: "LIV-01" },
      });
      fireEvent.change(screen.getByLabelText("ห้องที่สอง"), {
        target: { value: "DIN-01" },
      });
      fireEvent.click(screen.getByRole("button", { name: "ดูตัวอย่าง" }));
      fireEvent.click(
        await screen.findByRole("button", { name: "บันทึกและคำนวณทั้งหลัง" }),
      );
    };
    const readOnly = async (version: number) => {
      expect(await screen.findByText(`Plan V${version}`)).toBeInTheDocument();
      expect(await screen.findByText(/ไม่ใช่แบบหลัก/)).toBeInTheDocument();
      expect(screen.queryByLabelText("ห้องแรก")).not.toBeInTheDocument();
    };

    await swap();
    expect(await screen.findByText("Plan V2")).toBeInTheDocument();
    // V2 was opened by its own run ID and is still the current design.
    await swap();
    expect(await screen.findByText("Plan V3")).toBeInTheDocument();
    expect(commit.mock.calls.map((call) => call[2].source_run_id)).toEqual([
      "run-v1",
      "run-v2",
    ]);
    fireEvent.click(screen.getByRole("link", { name: "เปิดผังก่อนสลับ" }));
    await readOnly(2);
    fireEvent.click(screen.getByRole("link", { name: "open V1" }));
    await readOnly(1);
    // The plan of V1 cached before the first swap must not come back as the main design.
    fireEvent.click(screen.getByRole("link", { name: "open main" }));
    expect(await screen.findByText("Plan V3")).toBeInTheDocument();
    expect(await screen.findByLabelText("ห้องแรก")).toBeInTheDocument();

    // An unanswered check never unlocks the panel.
    fireEvent.click(screen.getByRole("link", { name: "open V1" }));
    await readOnly(1);
    reachable = false;
    fireEvent.click(screen.getByRole("link", { name: "open V3" }));
    expect(await screen.findByText("Plan V3")).toBeInTheDocument();
    const retry = await screen.findByRole("button", { name: "ตรวจอีกครั้ง" });
    expect(screen.queryByLabelText("ห้องแรก")).not.toBeInTheDocument();
    reachable = true;
    fireEvent.click(retry);
    expect(await screen.findByLabelText("ห้องแรก")).toBeInTheDocument();
  });

  it("loads the main design again after another tab replaced it", async () => {
    let served = 1; // The plan that the server returns for the main address.
    let current = 1; // The run that the history names as the main design.
    let reachable = true;
    vi.spyOn(api, "fetchCanvasData").mockImplementation(async () => {
      if (!reachable) throw new Error("offline");
      return planOf(`run-v${served}`, served, true);
    });
    vi.spyOn(history, "fetchRevisionPage").mockImplementation(
      async (_project, _signal, options) => {
        const run = "run" in options ? options.run : "";
        const version = Number(run.slice(5));
        return historyOf(run, version, version === current);
      },
    );
    vi.spyOn(api, "fetchLayoutDrafts").mockResolvedValue([]);
    vi.spyOn(api, "fetchLayoutPromotion").mockResolvedValue(null);
    // The same 20 seconds as the app. Nothing in this tab clears the cache.
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false, staleTime: 20_000 } },
    });
    const open = () =>
      render(
        <MemoryRouter initialEntries={["/projects/p/canvas"]}>
          <QueryClientProvider client={client}>
            <CanvasPage projectId="p" />
          </QueryClientProvider>
        </MemoryRouter>,
      );
    const writable = async (version: number) => {
      expect(await screen.findByText(`Plan V${version}`)).toBeInTheDocument();
      expect(await screen.findByLabelText("ห้องแรก")).toBeInTheDocument();
    };

    let view = open();
    await writable(1);
    view.unmount();
    served = current = 2;
    view = open();
    await writable(2);

    // The page stays open while another tab moves on. The refusal leads to the new design.
    served = current = 3;
    vi.spyOn(api, "previewBoundedLayout").mockRejectedValue(
      new api.ApiError("Not the latest", 409),
    );
    fireEvent.change(screen.getByLabelText("ห้องแรก"), {
      target: { value: "LIV-01" },
    });
    fireEvent.change(screen.getByLabelText("ห้องที่สอง"), {
      target: { value: "DIN-01" },
    });
    fireEvent.click(screen.getByRole("button", { name: "ดูตัวอย่าง" }));
    const newest = await screen.findByRole("link", {
      name: "เปิดแบบหลักล่าสุด",
    });
    fireEvent.click(newest);
    await writable(3);
    view.unmount();

    // The plan was read just before the change and the history just after it.
    current = 4;
    view = open();
    const link = await screen.findByRole("link", {
      name: "เปิดแบบหลักเพื่อสลับห้อง",
    });
    expect(screen.queryByLabelText("ห้องแรก")).not.toBeInTheDocument();
    served = 4;
    fireEvent.click(link);
    await writable(4);
    view.unmount();

    // A failed reload never falls back to the cached plan.
    reachable = false;
    open();
    const retry = await screen.findByRole("button", { name: "ลองอีกครั้ง" });
    expect(screen.getByRole("alert")).toHaveTextContent("โหลดแบบหลักล่าสุด");
    expect(screen.queryByText("Plan V4")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("ห้องแรก")).not.toBeInTheDocument();
    served = current = 5;
    reachable = true;
    fireEvent.click(retry);
    await writable(5);

    // Another run finished while the draft was checked. The dropped draft leads to it.
    vi.spyOn(api, "previewBoundedLayout").mockResolvedValue({
      draft_id: "draft",
      infeasibility_reasons: [],
      source_fingerprint: "f".repeat(64),
      status: "FEASIBLE",
      warnings: [],
    });
    vi.spyOn(api, "commitBoundedLayout").mockResolvedValue({
      design_run_id: "run-draft",
      promotion: {
        design_run_id: "run-draft",
        gate_status: null,
        gates: [],
        source_spec_id: "spec-1",
        spec_id: "spec-draft",
        status: "superseded",
      },
      run_status: "completed",
      source_spec_id: "spec-1",
      spec_id: "spec-draft",
      version: 6,
    });
    fireEvent.change(screen.getByLabelText("ห้องแรก"), {
      target: { value: "LIV-01" },
    });
    fireEvent.change(screen.getByLabelText("ห้องที่สอง"), {
      target: { value: "DIN-01" },
    });
    fireEvent.click(screen.getByRole("button", { name: "ดูตัวอย่าง" }));
    fireEvent.click(
      await screen.findByRole("button", { name: "บันทึกและคำนวณทั้งหลัง" }),
    );
    const replaced = await screen.findByRole("link", {
      name: "เปิดแบบหลักล่าสุด",
    });
    served = current = 6;
    fireEvent.click(replaced);
    await writable(6);
  });

  it("shows a draft's check result only on the run that was checked", async () => {
    vi.spyOn(api, "fetchCanvasData").mockImplementation(
      async (_project, requested) => planOf(requested!, 2, false),
    );
    vi.spyOn(history, "fetchRevisionPage").mockImplementation(
      async (_project, _signal, options) =>
        historyOf("run" in options ? options.run : "", 2, false),
    );
    // The same revision was calculated twice, and only the second run was checked.
    vi.spyOn(api, "fetchLayoutDrafts").mockResolvedValue([
      {
        spec_id: "spec-2",
        version: 2,
        source_spec_id: "spec-1",
        design_run_id: "run-r2",
        run_status: "completed",
        status: "held",
        gate_status: "GATE_FAILED",
        created_at: "2026-12-27T00:00:00Z",
      },
    ]);
    vi.spyOn(api, "fetchLayoutPromotion").mockResolvedValue({
      design_run_id: "run-r2",
      gate_status: "GATE_FAILED",
      gates: [{ code: "DRAWINGS", problems: ["Gap of R2"], status: "OPEN" }],
      source_spec_id: "spec-1",
      spec_id: "spec-2",
      status: "held",
    });
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false, staleTime: 20_000 } },
    });
    render(
      <MemoryRouter initialEntries={["/canvas?run_id=run-r1"]}>
        <QueryClientProvider client={client}>
          <CanvasPage projectId="p" />
          <Link to="?run_id=run-r1">open R1</Link>
          <Link to="?run_id=run-r2">open R2</Link>
        </QueryClientProvider>
      </MemoryRouter>,
    );
    const onFirstRun = async () => {
      expect(
        await screen.findByText(/ยังไม่มีผลตรวจของผลคำนวณที่เปิดอยู่/),
      ).toBeInTheDocument();
      const notice = screen.getByTestId("layout-gate-notice");
      expect(notice).toHaveTextContent("รุ่นนี้ยังเป็นร่าง");
      expect(screen.queryByText("Gap of R2")).toBeNull();
      expect(
        await screen.findByText(/ผลคำนวณอีกชุดของร่างรุ่น/),
      ).toBeInTheDocument();
    };
    await onFirstRun();
    fireEvent.click(screen.getByRole("link", { name: "open R2" }));
    expect(await screen.findByText("Gap of R2")).toBeInTheDocument();
    expect(screen.getAllByTestId("layout-gate-notice")).toHaveLength(1);
    fireEvent.click(screen.getByRole("link", { name: "open R1" }));
    await onFirstRun();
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
