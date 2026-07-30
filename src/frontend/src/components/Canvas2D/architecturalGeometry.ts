import type { OpeningLayoutDTO, WallLayoutDTO } from "./types";

export interface Point2D {
  x: number;
  y: number;
}

export interface OpeningSpanGeometry {
  end: Point2D;
  length: number;
  normal: Point2D;
  start: Point2D;
  tangent: Point2D;
}

export interface DoorSwingGeometry {
  arc: Point2D[];
  hinge: Point2D;
  leafEnd: Point2D;
}

const EPSILON = 1e-6;

export function getOpeningSpan(
  wall: WallLayoutDTO,
  opening: OpeningLayoutDTO,
): OpeningSpanGeometry | null {
  const dx = wall.end_x - wall.start_x;
  const dy = wall.end_y - wall.start_y;
  const wallLength = Math.hypot(dx, dy);
  if (wallLength <= EPSILON || opening.width_m <= EPSILON) {
    return null;
  }
  if (
    opening.position_along_wall_m < 0 ||
    opening.width_m > wallLength + EPSILON ||
    opening.position_along_wall_m + opening.width_m >
      wallLength + EPSILON
  ) {
    return null;
  }

  const tangent = { x: dx / wallLength, y: dy / wallLength };
  // Brief materialization stores room walls clockwise, so the left-hand
  // normal points into the room and gives a stable preliminary door swing.
  const normal = { x: -tangent.y, y: tangent.x };
  const length = opening.width_m;
  const offset = opening.position_along_wall_m;
  const start = {
    x: wall.start_x + tangent.x * offset,
    y: wall.start_y + tangent.y * offset,
  };

  return {
    end: {
      x: start.x + tangent.x * length,
      y: start.y + tangent.y * length,
    },
    length,
    normal,
    start,
    tangent,
  };
}

export function getDoorSwingGeometry(
  span: OpeningSpanGeometry,
  swingSide: string | null,
  swingDirection: string | null,
  segments = 10,
): DoorSwingGeometry {
  const hingeOnRight = swingSide?.toLowerCase() === "right";
  const opensOutward = swingDirection?.toLowerCase() === "outward";
  const hinge = hingeOnRight ? span.end : span.start;
  const tangent = hingeOnRight
    ? { x: -span.tangent.x, y: -span.tangent.y }
    : span.tangent;
  const normal = opensOutward
    ? { x: -span.normal.x, y: -span.normal.y }
    : span.normal;
  const arc: Point2D[] = [];
  for (let index = 0; index <= segments; index += 1) {
    const angle = (index / segments) * (Math.PI / 2);
    arc.push({
      x:
        hinge.x +
        tangent.x * span.length * Math.cos(angle) +
        normal.x * span.length * Math.sin(angle),
      y:
        hinge.y +
        tangent.y * span.length * Math.cos(angle) +
        normal.y * span.length * Math.sin(angle),
    });
  }
  return {
    arc,
    hinge,
    leafEnd: {
      x: hinge.x + normal.x * span.length,
      y: hinge.y + normal.y * span.length,
    },
  };
}

export function projectOpeningSpanToAdjacentWall(
  sourceSpan: OpeningSpanGeometry,
  adjacentWall: WallLayoutDTO,
): OpeningSpanGeometry | null {
  const dx = adjacentWall.end_x - adjacentWall.start_x;
  const dy = adjacentWall.end_y - adjacentWall.start_y;
  const wallLength = Math.hypot(dx, dy);
  if (wallLength <= EPSILON) {
    return null;
  }
  const tangent = { x: dx / wallLength, y: dy / wallLength };
  const sourceCenter = {
    x: (sourceSpan.start.x + sourceSpan.end.x) / 2,
    y: (sourceSpan.start.y + sourceSpan.end.y) / 2,
  };
  const projectedCenter =
    (sourceCenter.x - adjacentWall.start_x) * tangent.x +
    (sourceCenter.y - adjacentWall.start_y) * tangent.y;
  if (sourceSpan.length > wallLength + EPSILON) {
    return null;
  }
  const length = sourceSpan.length;
  const offset = projectedCenter - length / 2;
  if (offset < -EPSILON || offset + length > wallLength + EPSILON) {
    return null;
  }
  const start = {
    x: adjacentWall.start_x + tangent.x * offset,
    y: adjacentWall.start_y + tangent.y * offset,
  };
  return {
    end: {
      x: start.x + tangent.x * length,
      y: start.y + tangent.y * length,
    },
    length,
    normal: { x: -tangent.y, y: tangent.x },
    start,
    tangent,
  };
}
