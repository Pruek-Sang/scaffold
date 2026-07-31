import { Group, Line, Text } from "react-konva";
import type { RoomLayoutDTO } from "./types";
import { METERS_TO_PX, formatMeters } from "./ScaleBar";

interface DimensionLineProps {
  room: RoomLayoutDTO;
}

/**
 * Selected-room dimensions are intentionally clipped inside the room. The DXF
 * owns sheet-grade external dimensions; Canvas must not cover adjacent rooms.
 */
export default function DimensionLine({ room }: DimensionLineProps) {
  const xPx = room.x * METERS_TO_PX;
  const yPx = room.y * METERS_TO_PX;
  const wPx = room.width * METERS_TO_PX;
  const lPx = room.length * METERS_TO_PX;
  const offset = Math.min(12, Math.max(7, Math.min(wPx, lPx) * 0.08));
  const tickLen = 5;

  return (
    <Group
      clipX={xPx}
      clipY={yPx}
      clipWidth={wPx}
      clipHeight={lPx}
      listening={false}
      name="selected-room-dimensions"
    >
      {/* Width dimension (bottom, inside the selected room) */}
      <Group x={xPx} y={yPx + lPx - offset}>
        {/* Dimension line */}
        <Line points={[0, 0, wPx, 0]} stroke="#2782A4" strokeWidth={1} />
        {/* Left tick */}
        <Line
          points={[0, -tickLen, 0, tickLen]}
          stroke="#2782A4"
          strokeWidth={1}
        />
        {/* Right tick */}
        <Line
          points={[wPx, -tickLen, wPx, tickLen]}
          stroke="#2782A4"
          strokeWidth={1}
        />
        {/* Label */}
        <Text
          x={wPx / 2 - 30}
          y={-13}
          width={60}
          align="center"
          text={formatMeters(room.width)}
          fontSize={9}
          fill="#176785"
          fontFamily="JetBrains Mono, monospace"
        />
      </Group>

      {/* Length dimension (left, inside the selected room) */}
      <Group x={xPx + offset} y={yPx}>
        {/* Dimension line */}
        <Line points={[0, 0, 0, lPx]} stroke="#2782A4" strokeWidth={1} />
        {/* Top tick */}
        <Line
          points={[-tickLen, 0, tickLen, 0]}
          stroke="#2782A4"
          strokeWidth={1}
        />
        {/* Bottom tick */}
        <Line
          points={[-tickLen, lPx, tickLen, lPx]}
          stroke="#2782A4"
          strokeWidth={1}
        />
        {/* Label */}
        <Text
          x={4}
          y={lPx / 2 - 8}
          text={formatMeters(room.length)}
          fontSize={9}
          fill="#176785"
          fontFamily="JetBrains Mono, monospace"
        />
      </Group>
    </Group>
  );
}
