import { Group, Line, Text } from "react-konva";
import type { RoomLayoutDTO } from "./types";
import { METERS_TO_PX, formatMeters } from "./ScaleBar";

interface DimensionLineProps {
  room: RoomLayoutDTO;
}

/**
 * DimensionLine component — draws width (top) and length (right) dimension
 * lines outside the room rectangle.
 */
export default function DimensionLine({ room }: DimensionLineProps) {
  const xPx = room.x * METERS_TO_PX;
  const yPx = room.y * METERS_TO_PX;
  const wPx = room.width * METERS_TO_PX;
  const lPx = room.length * METERS_TO_PX;
  const offset = 14;
  const tickLen = 5;

  return (
    <Group>
      {/* Width dimension (top) */}
      <Group x={xPx} y={yPx - offset}>
        {/* Dimension line */}
        <Line
          points={[0, 0, wPx, 0]}
          stroke="#444c59"
          strokeWidth={1}
        />
        {/* Left tick */}
        <Line
          points={[0, -tickLen, 0, tickLen]}
          stroke="#444c59"
          strokeWidth={1}
        />
        {/* Right tick */}
        <Line
          points={[wPx, -tickLen, wPx, tickLen]}
          stroke="#444c59"
          strokeWidth={1}
        />
        {/* Label */}
        <Text
          x={wPx / 2 - 30}
          y={-14}
          width={60}
          align="center"
          text={formatMeters(room.width)}
          fontSize={9}
          fill="#8b95a3"
          fontFamily="JetBrains Mono, monospace"
        />
      </Group>

      {/* Length dimension (right) */}
      <Group x={xPx + wPx + offset} y={yPx}>
        {/* Dimension line */}
        <Line
          points={[0, 0, 0, lPx]}
          stroke="#444c59"
          strokeWidth={1}
        />
        {/* Top tick */}
        <Line
          points={[-tickLen, 0, tickLen, 0]}
          stroke="#444c59"
          strokeWidth={1}
        />
        {/* Bottom tick */}
        <Line
          points={[-tickLen, lPx, tickLen, lPx]}
          stroke="#444c59"
          strokeWidth={1}
        />
        {/* Label */}
        <Text
          x={4}
          y={lPx / 2 - 8}
          text={formatMeters(room.length)}
          fontSize={9}
          fill="#8b95a3"
          fontFamily="JetBrains Mono, monospace"
        />
      </Group>
    </Group>
  );
}
