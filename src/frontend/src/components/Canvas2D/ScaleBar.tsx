import { Group, Line, Rect, Text } from "react-konva";

/** Scale factor: 1 meter = N pixels on canvas. */
export const METERS_TO_PX = 40;

/** Format a meter value to display string. */
export function formatMeters(value: number): string {
  return `${value.toFixed(1)} m`;
}

/** Calibrated distance bar in Canvas model units. */
export default function ScaleBar({ x, y }: { x: number; y: number }) {
  const scaleLengthPx = 2.0 * METERS_TO_PX; // 2-meter bar
  const barY = y;

  return (
    <Group x={x} y={barY}>
      {/* White background */}
      <Rect
        x={-6}
        y={-9}
        width={scaleLengthPx + 12}
        height={38}
        fill="#FFFFFF"
        stroke="#9AA6AF"
        strokeWidth={1}
        cornerRadius={4}
      />
      {/* Bar line */}
      <Line
        points={[0, 0, scaleLengthPx, 0]}
        stroke="#26313A"
        strokeWidth={2}
      />
      {/* Tick marks */}
      <Line points={[0, -4, 0, 4]} stroke="#26313A" strokeWidth={2} />
      <Line
        points={[scaleLengthPx, -4, scaleLengthPx, 4]}
        stroke="#26313A"
        strokeWidth={2}
      />
      {/* Label */}
      <Text
        x={0}
        y={8}
        width={scaleLengthPx}
        align="center"
        text="2 m"
        fontSize={15}
        fill="#52616E"
        fontFamily="JetBrains Mono, monospace"
      />
    </Group>
  );
}
