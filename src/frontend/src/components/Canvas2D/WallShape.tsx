import { Line } from "react-konva";

import { METERS_TO_PX } from "./ScaleBar";
import type { WallLayoutDTO } from "./types";

export default function WallShape({ wall }: { wall: WallLayoutDTO }) {
  const sourceThickness = wall.thickness_m * METERS_TO_PX;
  const strokeWidth = Math.max(sourceThickness, wall.is_exterior ? 7 : 5);

  return (
    <Line
      points={[
        wall.start_x * METERS_TO_PX,
        wall.start_y * METERS_TO_PX,
        wall.end_x * METERS_TO_PX,
        wall.end_y * METERS_TO_PX,
      ]}
      stroke={wall.is_structural ? "#111827" : "#26313A"}
      strokeWidth={strokeWidth}
      lineCap="square"
      lineJoin="miter"
      listening={false}
    />
  );
}
