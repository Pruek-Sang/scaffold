import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { createElement } from "react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import CanvasViewport from "./CanvasViewport";
import { deviceBoxes } from "./SystemLayers";
import { planRoomLabels } from "./roomLabelLayout";
import {
  clearCorner,
  freeLabelY,
  planProjection,
  swingBoxes,
} from "./planSymbolPlacement";
import {
  DEFAULT_LAYERS,
  LAYER_GROUPS,
  floorSystems,
  type LayerId,
  type PlanDevice,
} from "./planLayers";
import { samplePlan } from "./planLayers.fixture";
import type { FloorLayoutDTO } from "./types";

vi.mock("react-konva", () => {
  const shim = (name: string) =>
    function KonvaShim({
      children,
      text,
      x,
      y,
      width,
      height,
      fontSize,
      id,
      name: node,
      points,
    }: {
      children?: ReactNode;
      text?: string;
      x?: number;
      y?: number;
      width?: number;
      height?: number;
      fontSize?: number;
      id?: string;
      name?: string;
      points?: number[];
    }) {
      return createElement(
        "div",
        {
          "data-konva-node": name,
          "data-x": x,
          "data-y": y,
          "data-width": width,
          "data-height": height,
          "data-font-size": fontSize,
          "data-id": id,
          "data-name": node,
          "data-points": points?.join(" "),
        },
        text ?? children,
      );
    };

  return {
    Group: shim("Group"),
    Layer: shim("Layer"),
    Line: shim("Line"),
    Rect: shim("Rect"),
    Stage: shim("Stage"),
    Text: shim("Text"),
  };
});

const SPEC_ID = "spec-1";
const RUN_ID = "run-1";

function completeFloor(): FloorLayoutDTO {
  const wall = (
    id: string,
    start_x: number,
    start_y: number,
    end_x: number,
    end_y: number,
  ) => ({
    confidence: 0.82,
    design_run_id: RUN_ID,
    end_x,
    end_y,
    height_m: 2.8,
    is_exterior: true,
    is_structural: false,
    adjacent_wall_segment_id: null,
    room_id: "room-1",
    source: "ai",
    source_spec_id: SPEC_ID,
    start_x,
    start_y,
    status: "preliminary",
    thickness_m: 0.15,
    wall_segment_id: id,
    wall_type_code: null,
  });

  return {
    floor_id: "floor-1",
    floor_name: "Ground Floor",
    floor_number: 1,
    circulation_component_count: 1,
    circulation_connected_room_count: 1,
    circulation_room_count: 1,
    circulation_status: "complete",
    geometry_lineage_status: "run_scoped",
    layout_variant: "area_rows",
    layout_source_status: "persisted_geometry",
    openings: [
      {
        confidence: 0.8,
        connects_to_room_id: null,
        design_run_id: RUN_ID,
        height_m: 2.1,
        opening_id: "door-1",
        opening_subtype: "entry_single_swing",
        opening_type: "door",
        position_along_wall_m: 1,
        room_id: "room-1",
        sill_height_m: 0,
        source: "ai",
        source_spec_id: SPEC_ID,
        status: "preliminary",
        swing_direction: "inward",
        swing_side: "right",
        wall_segment_id: "wall-1",
        width_m: 0.9,
      },
    ],
    origin_x: -2,
    origin_y: -1,
    rooms: [
      {
        area_m2: 12,
        design_run_id: RUN_ID,
        dimension_source: "persisted_boundary",
        geometry_lineage_status: "run_scoped",
        length: 3,
        name: "Living Room",
        room_id: "room-1",
        room_type: "living_room",
        source_spec_id: SPEC_ID,
        source_status: "preliminary",
        width: 4,
        x: -2,
        y: -1,
      },
    ],
    total_length: 3,
    total_width: 4,
    wall_segments: [
      wall("wall-1", -2, -1, 2, -1),
      wall("wall-2", 2, -1, 2, 2),
      wall("wall-3", 2, 2, -2, 2),
      wall("wall-4", -2, 2, -2, -1),
    ],
  };
}

describe("CanvasViewport architectural contract", () => {
  it.each([true, false])(
    "binds the frozen stair to the active floor (rising=%s)",
    (rising) => {
      const floor = completeFloor();
      floor.stair = {
        shaft_id: "sample-shaft",
        rising,
        treads_m: [
          [
            [1, 1],
            [2, 1],
            [2, 1.26],
            [1, 1.26],
          ],
        ],
        landings_m: [],
        path_m: [
          [1.5, 1.1],
          [1.5, 2],
        ],
        void_m: [],
      };
      render(
        <CanvasViewport
          floor={floor}
          selectedRoomId={null}
          onSelectRoom={vi.fn()}
        />,
      );
      const view = screen.getByTestId("canvas-viewport-fill");
      expect(view).toHaveAttribute("data-stair-treads", "1");
      expect(view).toHaveAttribute("data-stair-id", "sample-shaft");
      expect(view).toHaveAttribute(
        "data-stair-direction",
        rising ? "up" : "down",
      );
    },
  );
  afterEach(cleanup);

  it("separates persisted bounds, preliminary status, north arrow and calibrated bar", () => {
    const floor = completeFloor();
    floor.total_length = 10.35;
    floor.total_width = 10.35;
    const source = structuredClone(floor);
    render(
      <CanvasViewport
        floor={floor}
        selectedRoomId={null}
        onSelectRoom={vi.fn()}
      />,
    );
    const dimensions = screen.getByText("Room bounds · 10.35 × 10.35 m");
    const status = screen.getByText(/PRELIMINARY BIM\s+derived_preliminary/);
    const north = screen.getByText("N");
    const right = (node: HTMLElement) =>
      Number(node.dataset.x) + Number(node.dataset.width);
    expect(right(dimensions)).toBeLessThan(Number(status.dataset.x));
    expect(right(status) + 10).toBeLessThan(
      Number(north.parentElement!.dataset.x) - 18,
    );
    expect(
      Number(north.dataset.y) + Number(north.dataset.fontSize),
    ).toBeLessThan(-18);
    const bar = screen.getByText("2 m");
    const frame = bar.parentElement!.querySelector<HTMLElement>(
      '[data-konva-node="Rect"]',
    )!;
    expect(Number(bar.dataset.width)).toBe(2 * 40);
    expect(right(bar)).toBeLessThan(right(frame));
    expect(Number(bar.dataset.y) + Number(bar.dataset.fontSize)).toBeLessThan(
      Number(frame.dataset.y) + Number(frame.dataset.height),
    );
    expect(floor).toEqual(source);
  });

  it("moves the room label only while its lamp is visible", () => {
    const room = {
      ...completeFloor().rooms[0]!,
      room_type: "other",
      name: "Hall",
      x: 0,
      y: 0,
      width: 5,
      length: 4,
      net_area_m2: 19,
    };
    const lamp: PlanDevice = {
      id: "L1",
      layer: "lights",
      type: "light",
      label: "L1",
      x: 2.5,
      y: 2,
    };
    const layout = (layers: LayerId[]) => {
      const boxes = deviceBoxes([lamp], new Set(layers), ([x, y]) => [
        x * 40,
        160 - y * 40,
      ]);
      return planRoomLabels([room], [], null, 1, null, [], boxes)[0]!.label!;
    };
    const original = layout([]);
    const moved = layout(["lights"]);
    expect(moved.mode).toBe("full");
    expect(moved.size).toBe(original.size);
    const { x, y, width, height } = moved.box;
    // A 12 px lamp with 1 px of stroke on either side, centred at (100, 80).
    const beside = x + width <= 93 || x >= 107;
    const aboveOrBelow = y + height <= 73 || y >= 87;
    expect(beside || aboveOrBelow).toBe(true);
    expect(moved.box).not.toEqual(original.box);
    expect(layout(["outlets"])).toEqual(original);
  });

  it.each([false, true])(
    "keeps full net labels clear of corridor doors and narrow utility walls (mirrored=%s)",
    (mirrored) => {
      const sample = completeFloor().rooms[0]!;
      const hall = {
        ...sample,
        room_id: "hall",
        name: "Hallway Floor 1",
        room_type: "hallway",
        x: mirrored ? 0 : 3.3,
        y: 2.15,
        width: 7.05,
        length: 1.2,
        net_area_m2: 7.26,
      };
      const utility = {
        ...sample,
        room_id: "utility",
        name: "Utility Room",
        room_type: "utility",
        x: mirrored ? 3.6 : 5.5,
        y: 0,
        width: 1.25,
        length: 2.15,
        net_area_m2: 2.2,
      };
      const doors = [30, 100, 165, 224].map((offset) => ({
        x: hall.x * 40 + offset,
        y: hall.y * 40,
        width: 36,
        height: 36,
      }));
      const plan = { x: 0, y: 0, width: 414, height: 414 };
      const scale = 0.7;
      const rooms = [hall, utility];
      const result = planRoomLabels(rooms, doors, plan, scale, null);
      for (const [i, room] of rooms.entries()) {
        const placement = result[i]!;
        const { box, size, mode } = placement.label!;
        expect(mode).toBe("key");
        expect(size * scale).toBeGreaterThanOrEqual(10);
        expect(box.x).toBeGreaterThanOrEqual(room.x * 40 + 6);
        expect(box.y).toBeGreaterThanOrEqual(room.y * 40 + 6);
        expect(box.x + box.width).toBeLessThanOrEqual(
          (room.x + room.width) * 40 - 6,
        );
        expect(box.y + box.height).toBeLessThanOrEqual(
          (room.y + room.length) * 40 - 6,
        );
        for (const door of doors) {
          expect(
            box.x + box.width <= door.x ||
              box.x >= door.x + door.width ||
              box.y + box.height <= door.y ||
              box.y >= door.y + door.height,
          ).toBe(true);
        }
        const legend = placement.legend!;
        expect(legend.rows.join(" ")).toBe(`${i + 1} · ${room.name}`);
        expect(legend.showArea).toBe(true);
        expect(legend.areaSize * scale).toBeGreaterThanOrEqual(9);
      }
    },
  );

  it("keeps exact net area in the navigator when a second-floor stair leaves no legend space", () => {
    const floor = completeFloor();
    floor.floor_number = 2;
    floor.floor_name = "Upper Floor";
    floor.layout_variant = "SC-2F-HIP:original";
    floor.stair = {
      rising: false,
      shaft_id: "stair",
      path_m: [],
      landings_m: [],
      treads_m: [],
      void_m: [],
    };
    const room = floor.rooms[0]!;
    room.width = 1.25;
    room.name = "Utility Room";
    room.net_area_m2 = 2.2;
    floor.openings = [];
    const select = vi.fn();
    render(
      <CanvasViewport
        floor={floor}
        selectedRoomId={null}
        onSelectRoom={select}
      />,
    );
    const button = screen.getByRole("button", { name: /Select Utility Room/ });
    expect(button).toHaveTextContent("1 · Utility Room · 2.20 m² net");
    fireEvent.click(button);
    expect(select).toHaveBeenCalledWith(room.room_id);
  });

  it("projects south frontage to the bottom without reversing doors or changing world geometry", () => {
    const floor = completeFloor();
    const room = floor.rooms[0]!;
    room.length = 1;
    room.net_area_m2 = 3.8;
    expect(planProjection(floor, -1, 3).geometry.scaleY).toBe(1);
    for (const hand of ["original", "mirror_x"]) {
      floor.layout_variant = `SC-1F-MUJI:${hand}`;
      const source = structuredClone(floor);
      const view = planProjection(floor, -1, 3);
      expect(view.geometry).toEqual({ y: 40, scaleY: -1 });
      expect(view.rooms[0]?.y).toBe(1);
      const sweep = swingBoxes(floor)[0]!;
      expect(view.doorSweeps[0]?.y).toBeCloseTo(40 - sweep.y - sweep.height);
      expect(view.doorSweeps[0]?.x).toBe(sweep.x);
      expect(floor).toEqual(source);
    }
  });

  it("places text between door leaves and the schematic symbol regardless of source order", () => {
    const col = { x: 10, y: 20, width: 100, height: 130 };
    const door = { x: 35, y: 20, width: 40, height: 36 };
    const symbol = { x: 84, y: 104, width: 51, height: 43 };
    expect(freeLabelY(col, [symbol, door])).toBe(80);
    expect(freeLabelY(col, [door, symbol])).toBe(80);
  });

  it("keeps net room labels and schematic objects separate from door swings", () => {
    const floor = completeFloor();
    expect(swingBoxes(floor)).toEqual([]);
    floor.rooms[0]!.net_area_m2 = 10.74;
    const boxes = swingBoxes(floor);
    expect(boxes).toHaveLength(1);
    const room = { x: 0, y: 0, width: 100, height: 120 };
    const door = { x: 56, y: 0, width: 44, height: 49 };
    expect(clearCorner(room, 30, 34, 8, [door])).toEqual({ x: 8, y: 8 });
    expect(clearCorner(room, 30, 34, 8, [room])).toBeNull();
    expect(clearCorner(room, 96, 40, 8, [])).toBeNull();
    render(
      <CanvasViewport
        floor={floor}
        selectedRoomId={null}
        onSelectRoom={vi.fn()}
      />,
    );
    expect(screen.getByText("10.74 m² net")).toBeInTheDocument();
    expect(floor.rooms[0]!.area_m2).toBe(12);
  });

  it.each([
    ["original", 1],
    ["mirror_x", 5],
  ] as const)(
    "draws the run fixtures of a narrow bathroom at their real place (%s)",
    (hand, x) => {
      const floor = completeFloor();
      const room = floor.rooms[0]!;
      // Narrower than the 2.10 m that the schematic symbols need.
      Object.assign(room, {
        room_type: "bathroom",
        name: "Bathroom 3",
        x,
        y: 0,
        width: 1.54,
        length: 3,
        net_area_m2: 4.1,
      });
      Object.assign(floor, { origin_x: x, origin_y: 0, total_width: 1.54 });
      floor.layout_variant = `SC-2F-HIP:${hand}`;
      const base = {
        room_id: room.room_id,
        shape_status: "PRODUCT_SIZE",
      };
      floor.fixtures = [
        {
          ...base,
          fixture_id: "fd",
          tag: "L02-FD-02",
          kind: "floor_drain",
          parts_m: { body: [x + 0.4, 0.4, x + 0.5, 0.5] },
        },
        {
          ...base,
          fixture_id: "shr",
          tag: "L02-SHR-02",
          kind: "shower",
          parts_m: { body: [x + 0.1, 0.1, x + 1, 1] },
        },
        {
          ...base,
          fixture_id: "wc",
          tag: "L02-WC-02",
          kind: "water_closet",
          parts_m: {
            bowl: [x + 0.1, 2, x + 0.5, 2.5],
            tank: [x + 0.1, 2.5, x + 0.5, 2.7],
          },
        },
      ];
      const source = structuredClone(floor);
      const marks = planProjection(floor, 0, 3).fixtures!;
      // North is up: the tank at high world Y is above the bowl on the sheet.
      const { bowl, tank } = marks[2]!.parts;
      expect(tank!.x).toBeCloseTo((x + 0.1) * 40);
      expect(tank!.y).toBeCloseTo(0.3 * 40);
      expect(bowl!.y).toBeCloseTo(0.5 * 40);
      const { container } = render(
        <CanvasViewport
          floor={floor}
          selectedRoomId={null}
          onSelectRoom={vi.fn()}
          visible={new Set([...DEFAULT_LAYERS, "supply"])}
        />,
      );
      const view = screen.getByTestId("canvas-viewport-fill");
      expect(view).toHaveAttribute("data-rendered-fixture-count", "3");
      expect(view).toHaveAttribute(
        "data-fixture-tags",
        "L02-FD-02 L02-SHR-02 L02-WC-02",
      );
      const rects = [
        ...container.querySelectorAll<HTMLElement>('[data-konva-node="Rect"]'),
      ];
      const index = (box: { x: number; y: number }) =>
        rects.findIndex(
          (node) =>
            Math.abs(Number(node.dataset.x) - box.x) < 0.01 &&
            Math.abs(Number(node.dataset.y) - box.y) < 0.01,
        );
      const drain = index(marks[0]!.parts.body!);
      const shower = index(marks[1]!.parts.body!);
      expect(index(bowl!)).toBeGreaterThan(-1);
      expect(index(tank!)).toBeGreaterThan(-1);
      // The drain stays visible on top of the shower floor.
      expect(shower).toBeGreaterThan(-1);
      expect(drain).toBeGreaterThan(shower);
      expect(floor).toEqual(source);
    },
  );

  it("never adds example fixtures to a room whose fixtures the run knows", () => {
    const count = (fixtures?: FloorLayoutDTO["fixtures"]) => {
      const floor = completeFloor();
      floor.rooms[0]!.room_type = "bathroom";
      floor.fixtures = fixtures;
      const { container, unmount } = render(
        <CanvasViewport
          floor={floor}
          selectedRoomId={null}
          onSelectRoom={vi.fn()}
        />,
      );
      const view = screen.getByTestId("canvas-viewport-fill");
      const result = {
        source: view.getAttribute("data-fixture-source"),
        rects: container.querySelectorAll('[data-konva-node="Rect"]').length,
      };
      unmount();
      return result;
    };
    const older = count();
    const empty = count([]);
    expect(older.source).toBe("none");
    expect(empty.source).toBe("run_sanitary_layout");
    // The schematic toilet, basin and shower are three rectangles.
    expect(older.rects - empty.rects).toBe(3);
  });

  it("switches off each layer of the plan without changing the plan data", () => {
    const count = (hidden?: LayerId) => {
      const visible = new Set(DEFAULT_LAYERS);
      if (hidden) visible.delete(hidden);
      const { container, unmount } = render(
        <CanvasViewport
          floor={completeFloor()}
          selectedRoomId={null}
          onSelectRoom={vi.fn()}
          visible={visible}
        />,
      );
      const nodes = container.querySelectorAll("[data-konva-node]").length;
      const rooms = screen
        .getByTestId("canvas-viewport-fill")
        .getAttribute("data-complete-room-count");
      unmount();
      return { nodes, rooms };
    };
    const all = count();
    for (const detail of [
      "rooms",
      "walls",
      "openings",
      "grid",
      "labels",
      "furniture",
    ] as const) {
      const part = count(detail);
      expect(part.nodes, detail).toBeLessThan(all.nodes);
      expect(part.rooms).toBe(all.rooms);
    }
  });

  it("draws each system of the run once, at its own position, on its own switch", () => {
    const floor = { ...completeFloor(), floor_id: "f1" };
    const systems = floorSystems(samplePlan(), "f1")!;
    const systemIds = LAYER_GROUPS.slice(1, 5)
      .flatMap((group) => group.layers.map((row) => row.id))
      .filter((id) => id !== "fixtures");
    const draw = (layers: LayerId[]) => {
      const { container, unmount } = render(
        <CanvasViewport
          floor={floor}
          selectedRoomId={null}
          onSelectRoom={vi.fn()}
          visible={new Set([...DEFAULT_LAYERS, ...layers])}
          systems={systems}
        />,
      );
      const items = [
        ...container.querySelectorAll<HTMLElement>('[data-name="system-item"]'),
      ].map((node) => ({
        id: node.dataset.id!,
        x: node.dataset.x,
        y: node.dataset.y,
        path: node.querySelector<HTMLElement>('[data-name="system-path"]')
          ?.dataset.points,
      }));
      unmount();
      return items;
    };
    expect(draw([])).toEqual([]);
    const all = draw(systemIds);
    expect(all.map((item) => item.id).sort()).toEqual(
      [
        "axes:a",
        "columns:c1",
        "communication:DT-01",
        "communication:DT-01:CD",
        "communication:RK-01",
        "conduits:C-01:1",
        "cooling:CU-01",
        "cooling:CU-01:RF",
        "drain:flat",
        "equipment:db",
        "equipment:p1",
        "footings:pad",
        "lights:l1",
        "outlets:o1",
        "soil:soil",
        "supply:cold",
        "switches:s1",
      ].sort(),
    );
    const byId = new Map(all.map((item) => [item.id, item]));
    expect(byId.get("lights:l1")).toMatchObject({ x: "40", y: "80" });
    expect(byId.get("supply:cold")!.path).toBe("40 40 80 40");
    for (const id of systemIds) {
      const rest = draw(systemIds.filter((other) => other !== id));
      expect(
        rest.map((item) => item.id),
        id,
      ).toEqual(
        all.map((item) => item.id).filter((item) => !item.startsWith(id + ":")),
      );
    }
  });

  it("turns system positions with a north-up plan and keeps the source", () => {
    const floor = {
      ...completeFloor(),
      floor_id: "f1",
      layout_variant: "SC-1F-MUJI",
    };
    floor.rooms[0]!.net_area_m2 = 10;
    const systems = floorSystems(samplePlan(), "f1")!;
    const source = structuredClone(systems);
    const { container } = render(
      <CanvasViewport
        floor={floor}
        selectedRoomId={null}
        onSelectRoom={vi.fn()}
        visible={new Set(["lights"])}
        systems={systems}
      />,
    );
    // The floor runs from y -1 to 2, so y 2 is the north edge of the sheet.
    const light = container.querySelector<HTMLElement>(
      '[data-id="lights:l1"]',
    )!;
    expect(light.dataset).toMatchObject({ x: "40", y: "-40" });
    expect(systems).toEqual(source);
  });

  it("marks complete source-driven geometry rendered and exposes zoom controls", () => {
    const onSelectRoom = vi.fn();
    render(
      <CanvasViewport
        floor={completeFloor()}
        selectedRoomId={null}
        onSelectRoom={onSelectRoom}
      />,
    );

    const viewport = screen.getByTestId("canvas-viewport-fill");
    expect(viewport).toHaveAttribute("data-architectural-detail", "rendered");
    expect(viewport).toHaveAttribute("data-meters-to-px", "40");
    expect(viewport).toHaveAttribute("data-plan-offset-x", "50");
    expect(viewport).toHaveAttribute("data-plan-offset-y", "70");
    expect(viewport).toHaveAttribute("data-complete-room-count", "1");
    expect(viewport).toHaveAttribute("data-invalid-opening-count", "0");
    expect(viewport).toHaveAttribute("data-rendered-plan-detail-count", "1");
    expect(viewport).toHaveAttribute(
      "data-geometry-lineage-status",
      "run_scoped",
    );
    expect(viewport).toHaveAttribute("data-layout-variant", "area_rows");
    expect(viewport).toHaveAttribute("data-circulation-status", "complete");
    expect(viewport).toHaveAttribute("data-circulation-room-count", "1");
    expect(viewport).toHaveAttribute(
      "data-circulation-connected-room-count",
      "1",
    );
    expect(viewport).toHaveAttribute("data-circulation-component-count", "1");

    const initialScale = Number(viewport.getAttribute("data-stage-scale"));
    fireEvent.click(screen.getByRole("button", { name: "Zoom in" }));
    expect(Number(viewport.getAttribute("data-stage-scale"))).toBeGreaterThan(
      initialScale,
    );
    fireEvent.click(screen.getByRole("button", { name: "Fit drawing" }));
    expect(Number(viewport.getAttribute("data-stage-scale"))).toBeCloseTo(
      initialScale,
      4,
    );
  });

  it("refits when the selected floor changes even if its dimensions match", () => {
    const firstFloor = completeFloor();
    const { rerender } = render(
      <CanvasViewport
        floor={firstFloor}
        selectedRoomId={null}
        onSelectRoom={vi.fn()}
      />,
    );
    const viewport = screen.getByTestId("canvas-viewport-fill");
    const fittedScale = Number(viewport.getAttribute("data-stage-scale"));
    fireEvent.click(screen.getByRole("button", { name: "Zoom in" }));
    expect(Number(viewport.getAttribute("data-stage-scale"))).toBeGreaterThan(
      fittedScale,
    );

    rerender(
      <CanvasViewport
        floor={{
          ...completeFloor(),
          floor_id: "floor-2",
          floor_name: "Floor 2",
          floor_number: 2,
        }}
        selectedRoomId={null}
        onSelectRoom={vi.fn()}
      />,
    );

    expect(viewport).toHaveAttribute("data-floor-id", "floor-2");
    expect(Number(viewport.getAttribute("data-stage-scale"))).toBeCloseTo(
      fittedScale,
      4,
    );
  });

  it.each(["baseline_room_units", "mixed_atomic_room_units"] as const)(
    "accepts the backend complete lineage contract %s",
    (geometryLineageStatus) => {
      const floor = completeFloor();
      floor.geometry_lineage_status = geometryLineageStatus;

      render(
        <CanvasViewport
          floor={floor}
          selectedRoomId={null}
          onSelectRoom={vi.fn()}
        />,
      );

      expect(screen.getByTestId("canvas-viewport-fill")).toHaveAttribute(
        "data-architectural-detail",
        "rendered",
      );
    },
  );

  it("rejects a partial wall loop instead of reporting a fake rendered state", () => {
    const floor = completeFloor();
    floor.wall_segments = floor.wall_segments.slice(0, 3);

    render(
      <CanvasViewport
        floor={floor}
        selectedRoomId={null}
        onSelectRoom={vi.fn()}
      />,
    );

    const viewport = screen.getByTestId("canvas-viewport-fill");
    expect(viewport).toHaveAttribute("data-architectural-detail", "incomplete");
    expect(viewport).toHaveAttribute("data-complete-room-count", "0");
  });

  it("rejects disconnected closed wall cycles for the same room", () => {
    const floor = completeFloor();
    const template = floor.wall_segments[0]!;
    const disconnected = [
      ["wall-5", 10, 0, 12, 0],
      ["wall-6", 12, 0, 12, 2],
      ["wall-7", 12, 2, 10, 2],
      ["wall-8", 10, 2, 10, 0],
    ] as const;
    floor.wall_segments.push(
      ...disconnected.map(
        ([wall_segment_id, start_x, start_y, end_x, end_y]) => ({
          ...template,
          end_x,
          end_y,
          start_x,
          start_y,
          wall_segment_id,
        }),
      ),
    );

    render(
      <CanvasViewport
        floor={floor}
        selectedRoomId={null}
        onSelectRoom={vi.fn()}
      />,
    );

    const viewport = screen.getByTestId("canvas-viewport-fill");
    expect(viewport).toHaveAttribute("data-architectural-detail", "incomplete");
    expect(viewport).toHaveAttribute("data-complete-room-count", "0");
  });

  it("keeps a closed room loop rendered when an auxiliary stairwell exterior enclosure wall is attached", () => {
    const floor = completeFloor();
    const template = floor.wall_segments[0]!;
    floor.wall_segments.push({
      ...template,
      wall_segment_id: "wall-stair-enclosure",
      wall_type_code: "stairwell_exterior_enclosure",
      is_exterior: true,
      start_x: 7.9,
      start_y: 0,
      end_x: 7.9,
      end_y: 4,
    });

    render(
      <CanvasViewport
        floor={floor}
        selectedRoomId={null}
        onSelectRoom={vi.fn()}
      />,
    );

    const viewport = screen.getByTestId("canvas-viewport-fill");
    expect(viewport).toHaveAttribute("data-architectural-detail", "rendered");
    expect(viewport).toHaveAttribute("data-complete-room-count", "1");
    expect(viewport).toHaveAttribute("data-wall-count", "5");
  });

  it("still rejects a partial room loop even when an auxiliary stairwell exterior enclosure wall is attached", () => {
    const floor = completeFloor();
    const template = floor.wall_segments[0]!;
    floor.wall_segments = [
      ...floor.wall_segments.slice(0, 3),
      {
        ...template,
        wall_segment_id: "wall-stair-enclosure",
        wall_type_code: "stairwell_exterior_enclosure",
        is_exterior: true,
        start_x: 7.9,
        start_y: 0,
        end_x: 7.9,
        end_y: 4,
      },
    ];

    render(
      <CanvasViewport
        floor={floor}
        selectedRoomId={null}
        onSelectRoom={vi.fn()}
      />,
    );

    const viewport = screen.getByTestId("canvas-viewport-fill");
    expect(viewport).toHaveAttribute("data-architectural-detail", "incomplete");
    expect(viewport).toHaveAttribute("data-complete-room-count", "0");
  });
});
