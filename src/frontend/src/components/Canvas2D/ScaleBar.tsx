import { Group, Line, Rect, Text } from "react-konva";

/** Scale factor: 1 meter = N pixels on canvas. */
export const METERS_TO_PX = 40;

/** Format a meter value to display string. */
export function formatMeters(value: number): string {
  return `${value.toFixed(1)} m`;
}

/**
 * ScaleBar component — displays a 1:50 scale indicator.
 */
export default function ScaleBar({ x, y }: { x: number; y: number }) {
  const scaleLengthPx = 2.0 * METERS_TO_PX; // 2-meter bar
  const barY = y;

  return (
    <Group x={x} y={barY}>
      {/* White background */}
      <Rect
        x={-6}
        y={-6}
        width={scaleLengthPx + 12}
        height={22}
        fill="#0a0d14"
        stroke="#444c59"
        strokeWidth={1}
        cornerRadius={4}
      />
      {/* Bar line */}
      <Line
        points={[0, 0, scaleLengthPx, 0]}
        stroke="#94A3B8"
        strokeWidth={2}
      />
      {/* Tick marks */}
      <Line
        points={[0, -4, 0, 4]}
        stroke="#94A3B8"
        strokeWidth={2}
      />
      <Line
        points={[scaleLengthPx, -4, scaleLengthPx, 4]}
        stroke="#94A3B8"
        strokeWidth={2}
      />
      {/* Label */}
      <Text
        x={0}
        y={6}
        text="2 m  (1:50)"
        fontSize={10}
        fill="#8b95a3"
        fontFamily="JetBrains Mono, monospace"
      />
    </Group>
  );
}
