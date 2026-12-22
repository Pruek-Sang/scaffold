import { Group, Line, Text } from "react-konva";

/**
 * NorthArrow component — North direction indicator (arrow pointing up).
 */
export default function NorthArrow({ x, y }: { x: number; y: number }) {
  const size = 12;

  return (
    <Group x={x} y={y}>
      {/* Arrow stem */}
      <Line points={[0, size, 0, -size]} stroke="#26313A" strokeWidth={2} />
      {/* Arrow head */}
      <Line
        points={[0, -size, -size * 0.6, -size * 0.3]}
        stroke="#26313A"
        strokeWidth={2}
      />
      <Line
        points={[0, -size, size * 0.6, -size * 0.3]}
        stroke="#26313A"
        strokeWidth={2}
      />
      {/* N label */}
      <Text
        x={-10}
        y={-38}
        width={20}
        align="center"
        text="N"
        fontSize={15}
        fill="#B45309"
        fontFamily="JetBrains Mono, monospace"
        fontStyle="bold"
      />
      {/* Circle around */}
      <Line
        points={circlePoints(0, 0, size + 6, 32)}
        stroke="#7B8790"
        strokeWidth={1}
        closed
      />
    </Group>
  );
}

/** Generate points for a circle approximation (polygon). */
function circlePoints(
  cx: number,
  cy: number,
  radius: number,
  segments: number,
): number[] {
  const points: number[] = [];
  for (let i = 0; i <= segments; i++) {
    const angle = (i / segments) * Math.PI * 2;
    points.push(cx + radius * Math.cos(angle));
    points.push(cy + radius * Math.sin(angle));
  }
  return points;
}
