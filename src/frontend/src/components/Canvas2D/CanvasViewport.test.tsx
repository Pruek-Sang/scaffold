import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { createElement } from "react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import CanvasViewport from "./CanvasViewport";
import {
  clearCorner,
  freeLabelY,
  planProjection,
  swingBoxes,
} from "./planSymbolPlacement";
import type { FloorLayoutDTO } from "./types";

vi.mock("react-konva", () => {
  const shim = (name: string) =>
    function KonvaShim({
      children,
      text,
    }: {
      children?: ReactNode;
      text?: string;
    }) {
      return createElement(
        "div",
        { "data-konva-node": name },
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
