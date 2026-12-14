import { Group, Line } from "react-konva";

import {
  getDoorSwingGeometry,
  getOpeningSpan,
  projectOpeningSpanToAdjacentWall,
} from "./architecturalGeometry";
import { METERS_TO_PX } from "./ScaleBar";
import type { OpeningLayoutDTO, WallLayoutDTO } from "./types";

interface OpeningShapeProps {
  adjacentWall?: WallLayoutDTO;
  opening: OpeningLayoutDTO;
  wall: WallLayoutDTO;
}

function toCanvasPoints(points: { x: number; y: number }[]): number[] {
  return points.flatMap((point) => [
    point.x * METERS_TO_PX,
    point.y * METERS_TO_PX,
  ]);
}

export default function OpeningShape({
  adjacentWall,
  opening,
  wall,
}: OpeningShapeProps) {
  const span = getOpeningSpan(wall, opening);
  if (!span) {
    return null;
  }

  const gapWidth = Math.max(wall.thickness_m * METERS_TO_PX + 3, 8);
  const spanPoints = toCanvasPoints([span.start, span.end]);
  const adjacentSpan =
    opening.connects_to_room_id && adjacentWall
      ? projectOpeningSpanToAdjacentWall(span, adjacentWall)
      : null;
  const adjacentGap = adjacentSpan ? (
    <Line
      points={toCanvasPoints([adjacentSpan.start, adjacentSpan.end])}
      stroke="#FFFFFF"
      strokeWidth={Math.max(adjacentWall!.thickness_m * METERS_TO_PX + 3, 8)}
    />
  ) : null;

  if (opening.opening_type === "window") {
    const offset = Math.max(wall.thickness_m * 0.22, 0.035);
    const first = [span.start, span.end].map((point) => ({
      x: point.x + span.normal.x * offset,
      y: point.y + span.normal.y * offset,
    }));
    const second = [span.start, span.end].map((point) => ({
      x: point.x - span.normal.x * offset,
      y: point.y - span.normal.y * offset,
    }));
    return (
      <Group listening={false}>
        <Line points={spanPoints} stroke="#FFFFFF" strokeWidth={gapWidth} />
        {adjacentGap}
        <Line
          points={toCanvasPoints(first)}
          stroke="#0E7490"
          strokeWidth={1.5}
        />
        <Line
          points={toCanvasPoints(second)}
          stroke="#0E7490"
          strokeWidth={1.5}
        />
      </Group>
    );
  }

  if (opening.opening_type === "door") {
    const swing = getDoorSwingGeometry(
      span,
      opening.swing_side,
      opening.swing_direction,
    );
    return (
      <Group listening={false}>
        <Line points={spanPoints} stroke="#FFFFFF" strokeWidth={gapWidth} />
        {adjacentGap}
        <Line
          points={toCanvasPoints([swing.hinge, swing.leafEnd])}
          stroke="#9A5B24"
          strokeWidth={2}
        />
        <Line
          points={toCanvasPoints(swing.arc)}
          stroke="#B7791F"
          strokeWidth={1}
          dash={[3, 2]}
          tension={0.25}
        />
      </Group>
    );
  }

  return (
    <Group listening={false}>
      <Line points={spanPoints} stroke="#FFFFFF" strokeWidth={gapWidth} />
      {adjacentGap}
      <Line
        points={spanPoints}
        stroke="#475569"
        strokeWidth={2}
        dash={[6, 3]}
      />
    </Group>
  );
}
