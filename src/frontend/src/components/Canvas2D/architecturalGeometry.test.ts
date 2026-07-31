import { describe, expect, it } from "vitest";

import {
  getDoorSwingGeometry,
  getOpeningSpan,
  projectOpeningSpanToAdjacentWall,
} from "./architecturalGeometry";
import type { OpeningLayoutDTO, WallLayoutDTO } from "./types";

const wall: WallLayoutDTO = {
  wall_segment_id: "wall-1",
  room_id: "room-1",
  start_x: 0,
  start_y: 0,
  end_x: 5,
  end_y: 0,
  thickness_m: 0.15,
  height_m: 2.8,
  wall_type_code: null,
  is_exterior: true,
  is_structural: false,
  adjacent_wall_segment_id: null,
  source: "ai",
  status: "preliminary",
  confidence: null,
  source_spec_id: "spec-1",
  design_run_id: null,
};

const opening: OpeningLayoutDTO = {
  opening_id: "opening-1",
  wall_segment_id: "wall-1",
  room_id: "room-1",
  opening_type: "door",
  opening_subtype: "single_swing",
  width_m: 0.9,
  height_m: 2,
  sill_height_m: 0,
  position_along_wall_m: 1.1,
  swing_direction: null,
  swing_side: null,
  connects_to_room_id: null,
  source: "ai",
  status: "preliminary",
  confidence: null,
  source_spec_id: "spec-1",
  design_run_id: null,
};

describe("architectural opening geometry", () => {
  it("projects an opening along a horizontal host wall", () => {
    const span = getOpeningSpan(wall, opening);

    expect(span).not.toBeNull();
    expect(span?.start).toEqual({ x: 1.1, y: 0 });
    expect(span?.end.x).toBeCloseTo(2);
    expect(span?.end.y).toBe(0);
    expect(span?.normal).toEqual({ x: -0, y: 1 });
  });

  it("rejects an opening outside its vertical host wall", () => {
    const verticalWall = {
      ...wall,
      end_x: 2,
      end_y: 4,
      start_x: 2,
      start_y: 0,
    };
    const span = getOpeningSpan(verticalWall, {
      ...opening,
      position_along_wall_m: 9,
      width_m: 1.2,
    });

    expect(span).toBeNull();
  });

  it("rejects an opening wider than its host wall", () => {
    expect(getOpeningSpan(wall, { ...opening, width_m: 6 })).toBeNull();
  });

  it("rejects degenerate walls instead of inventing a span", () => {
    expect(
      getOpeningSpan(
        { ...wall, end_x: wall.start_x, end_y: wall.start_y },
        opening,
      ),
    ).toBeNull();
  });

  it("builds a quarter-turn door swing from the wall tangent into the room", () => {
    const span = getOpeningSpan(wall, opening);
    expect(span).not.toBeNull();
    if (!span) {
      return;
    }

    const swing = getDoorSwingGeometry(span, "left", "inward", 4);
    const first = swing.arc[0];
    expect(first).toBeDefined();
    if (!first) {
      return;
    }
    expect(swing.arc).toHaveLength(5);
    expect(first.x).toBeCloseTo(span.end.x);
    expect(first.y).toBeCloseTo(span.end.y);
    expect(swing.arc.at(-1)?.x).toBeCloseTo(span.start.x);
    expect(swing.arc.at(-1)?.y).toBeCloseTo(span.start.y + span.length);
  });

  it("uses right-hinge and outward semantics from the persisted opening", () => {
    const span = getOpeningSpan(wall, opening);
    expect(span).not.toBeNull();
    if (!span) {
      return;
    }

    const swing = getDoorSwingGeometry(span, "right", "outward", 4);

    expect(swing.hinge).toEqual(span.end);
    expect(swing.leafEnd.x).toBeCloseTo(span.end.x);
    expect(swing.leafEnd.y).toBeCloseTo(span.end.y - span.length);
  });

  it("projects an internal door gap onto the reversed adjacent wall", () => {
    const span = getOpeningSpan(wall, opening);
    expect(span).not.toBeNull();
    if (!span) {
      return;
    }
    const adjacentSpan = projectOpeningSpanToAdjacentWall(span, {
      ...wall,
      end_x: 0,
      end_y: 0.2,
      room_id: "room-2",
      start_x: 5,
      start_y: 0.2,
      wall_segment_id: "wall-2",
    });

    expect(adjacentSpan).not.toBeNull();
    expect(
      Math.min(adjacentSpan?.start.x ?? 0, adjacentSpan?.end.x ?? 0),
    ).toBeCloseTo(span.start.x);
    expect(
      Math.max(adjacentSpan?.start.x ?? 0, adjacentSpan?.end.x ?? 0),
    ).toBeCloseTo(span.end.x);
    expect(adjacentSpan?.start.y).toBeCloseTo(0.2);
    expect(adjacentSpan?.end.y).toBeCloseTo(0.2);
  });
});
