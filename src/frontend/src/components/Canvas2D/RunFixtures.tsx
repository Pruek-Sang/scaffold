import { Group, Line, Rect } from "react-konva";
import type { Box, FixtureMark } from "./planSymbolPlacement";

const area = ({ parts }: FixtureMark) =>
  Object.values(parts).reduce((sum, box) => sum + box.width * box.height, 0);

function inset({ x, y, width, height }: Box, ratio: number): Box {
  return {
    x: x + width * ratio,
    y: y + height * ratio,
    width: width * (1 - 2 * ratio),
    height: height * (1 - 2 * ratio),
  };
}

function Mark({
  box,
  kind,
  part,
  ink,
  weight,
}: {
  box: Box;
  kind: string;
  part: string;
  ink: string;
  weight: number;
}) {
  const round = Math.min(box.width, box.height) / 2;
  const line = { stroke: ink, strokeWidth: weight };
  const right = box.x + box.width;
  const bottom = box.y + box.height;
  if (kind === "water_closet")
    return (
      <Rect
        {...box}
        {...line}
        fill="#FFFFFF"
        cornerRadius={part === "bowl" ? round : 1}
      />
    );
  if (kind === "lavatory" || kind === "kitchen_sink")
    return (
      <>
        <Rect {...box} {...line} fill="#FFFFFF" cornerRadius={1.5} />
        <Rect
          {...inset(box, 0.16)}
          stroke={ink}
          strokeWidth={weight * 0.7}
          fill="#DDF4F5"
          cornerRadius={kind === "lavatory" ? round * 0.68 : 1.5}
        />
      </>
    );
  if (kind === "shower")
    return (
      <>
        <Rect {...box} {...line} fill="#DDF4F5" dash={[4, 2.5]} />
        <Line
          points={[box.x, box.y, right, bottom]}
          stroke={ink}
          strokeWidth={weight * 0.45}
        />
        <Line
          points={[box.x, bottom, right, box.y]}
          stroke={ink}
          strokeWidth={weight * 0.45}
        />
      </>
    );
  return (
    <>
      <Rect {...box} {...line} fill="#FFFFFF" />
      {kind === "floor_drain" && (
        <Rect {...inset(box, 0.25)} fill={ink} cornerRadius={round / 2} />
      )}
    </>
  );
}

/** Every fixture that the run placed, at its real position and size. */
export default function RunFixtures({
  fixtures,
  strong = false,
}: {
  fixtures: FixtureMark[];
  strong?: boolean;
}) {
  const ink = strong ? "#0B5C8F" : "#34434D";
  const weight = strong ? 1.8 : 1;
  return (
    <Group listening={false}>
      {/* A drain can stand inside a shower. Draw the smaller fixture last. */}
      {[...fixtures]
        .sort((a, b) => area(b) - area(a))
        .map((fixture) => (
          <Group key={fixture.fixture_id} name="run-fixture">
            {Object.entries(fixture.parts).map(([part, box]) => (
              <Mark
                key={part}
                box={box}
                kind={fixture.kind}
                part={part}
                ink={ink}
                weight={weight}
              />
            ))}
          </Group>
        ))}
    </Group>
  );
}
