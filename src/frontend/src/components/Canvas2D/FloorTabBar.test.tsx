import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import FloorTabBar from "./FloorTabBar";
import type { FloorLayoutDTO } from "./types";

function floor(index: number): FloorLayoutDTO {
  return {
    floor_id: `floor-${index}`,
    floor_name: `Floor ${index}`,
    floor_number: index,
    circulation_component_count: 0,
    circulation_connected_room_count: 0,
    circulation_room_count: 0,
    circulation_status: "empty",
    geometry_lineage_status: "run_scoped",
    layout_variant: "area_rows",
    layout_source_status: "persisted_geometry",
    openings: [],
    origin_x: 0,
    origin_y: 0,
    rooms: [],
    total_length: 8,
    total_width: 10,
    wall_segments: [],
  };
}

describe("FloorTabBar", () => {
  it("supports arrow, Home, and End navigation without trapping focus", () => {
    const onSelectFloor = vi.fn();
    render(
      <FloorTabBar
        floors={[floor(1), floor(2), floor(3)]}
        activeFloorIndex={0}
        onSelectFloor={onSelectFloor}
      />,
    );

    const first = screen.getByRole("tab", { name: /Floor 1/ });
    const second = screen.getByRole("tab", { name: /Floor 2/ });
    const third = screen.getByRole("tab", { name: /Floor 3/ });

    first.focus();
    fireEvent.keyDown(first, { key: "ArrowRight" });
    expect(onSelectFloor).toHaveBeenLastCalledWith(1);
    expect(second).toHaveFocus();

    fireEvent.keyDown(second, { key: "End" });
    expect(onSelectFloor).toHaveBeenLastCalledWith(2);
    expect(third).toHaveFocus();

    fireEvent.keyDown(third, { key: "Home" });
    expect(onSelectFloor).toHaveBeenLastCalledWith(0);
    expect(first).toHaveFocus();
  });
});
