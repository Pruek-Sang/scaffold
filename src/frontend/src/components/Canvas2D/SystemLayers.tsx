import { Group, Line, Rect, Text } from "react-konva";
import {
  LAYER_DASH,
  LAYER_INK,
  type FloorSystems,
  type LayerId,
  type PlanDevice,
  type PlanRoute,
} from "./planLayers";
import { METERS_TO_PX } from "./ScaleBar";

type XY = readonly [number, number];
/** Turns run metres into sheet pixels. Text stays upright on a north-up plan. */
export type Place = (point: XY) => [number, number];

const DEVICE = 12;
const deviceLetters: Record<string, string> = {
  switch: "S",
  distribution_panel: "DB",
  air_conditioner: "AC",
  water_heater: "WH",
  pump: "P",
  ventilation_fan: "EF",
};

function deviceWidth(device: PlanDevice) {
  return (deviceLetters[device.type]?.length ?? 0) > 1 ? DEVICE + 6 : DEVICE;
}

/** Reserve the same symbols drawn below, including the outer stroke. */
export function deviceBoxes(
  devices: PlanDevice[],
  visible: ReadonlySet<LayerId>,
  place: Place,
) {
  return devices
    .filter((device) => visible.has(device.layer))
    .map((device) => {
      const [cx, cy] = place([device.x, device.y]);
      const width = deviceWidth(device) + 2;
      const height = DEVICE + 2;
      return { x: cx - width / 2, y: cy - height / 2, width, height };
    });
}

function Tag({
  x,
  y,
  text,
  ink,
  size = 9,
}: {
  x: number;
  y: number;
  text: string;
  ink?: string;
  size?: number;
}) {
  return (
    <Text
      x={x}
      y={y}
      text={text}
      fontSize={size}
      fontStyle="bold"
      fontFamily="IBM Plex Sans Thai, Sarabun, sans-serif"
      fill={ink}
      stroke="#FFFFFF"
      strokeWidth={3}
      fillAfterStrokeEnabled
      lineJoin="round"
    />
  );
}

/** A lamp is a circle with a cross, an outlet a circle with pins, the rest a named box. */
function DeviceMark({ device }: { device: PlanDevice }) {
  const ink = LAYER_INK[device.layer];
  const half = DEVICE / 2;
  const cross = half * 0.7;
  const letters = deviceLetters[device.type];
  const round = device.layer === "lights" || device.layer === "outlets";
  const width = deviceWidth(device);
  return (
    <>
      <Rect
        x={-width / 2}
        y={-half}
        width={width}
        height={DEVICE}
        cornerRadius={round ? half : 2}
        fill="#FFFFFF"
        stroke={ink}
        strokeWidth={1.6}
      />
      {device.layer === "lights" && (
        <>
          <Line
            points={[-cross, -cross, cross, cross]}
            stroke={ink}
            strokeWidth={1.4}
          />
          <Line
            points={[-cross, cross, cross, -cross]}
            stroke={ink}
            strokeWidth={1.4}
          />
        </>
      )}
      {device.layer === "outlets" && (
        <>
          <Line points={[-2, -3, -2, 3]} stroke={ink} strokeWidth={1.6} />
          <Line points={[2, -3, 2, 3]} stroke={ink} strokeWidth={1.6} />
        </>
      )}
      {!round && (
        <Text
          x={-width / 2}
          y={-4}
          width={width}
          align="center"
          text={letters ?? "?"}
          fontSize={9}
          fontStyle="bold"
          fill={ink}
        />
      )}
    </>
  );
}

function middle(path: [number, number][]): [number, number] {
  let best = 0;
  let at: [number, number] = path[0] ?? [0, 0];
  path.forEach((point, index) => {
    const previous = path[index - 1];
    if (!previous) return;
    const length = Math.hypot(point[0] - previous[0], point[1] - previous[1]);
    if (length <= best) return;
    best = length;
    at = [(point[0] + previous[0]) / 2, (point[1] + previous[1]) / 2];
  });
  return at;
}

function Route({
  route,
  place,
  mark,
}: {
  route: PlanRoute;
  place: Place;
  mark: boolean;
}) {
  const ink = LAYER_INK[route.layer];
  const path = route.path.map(place);
  const risers = route.risers.map(place);
  const [x, y] = path.length ? middle(path) : (risers[0] ?? [0, 0]);
  return (
    <Group name="system-item" id={`${route.layer}:${route.id}`}>
      {path.length > 1 && (
        <Line
          name="system-path"
          points={path.flat()}
          stroke={ink}
          strokeWidth={route.layer === "conduits" ? 1.6 : 2.6}
          dash={LAYER_DASH[route.layer]}
          lineJoin="round"
        />
      )}
      {risers.map(([cx, cy], index) => (
        <Group key={index} name="system-riser" x={cx} y={cy}>
          {/* A conduit drops to every device, so its vertical legs stay small. */}
          {route.layer !== "conduits" && (
            <Rect
              x={-5}
              y={-5}
              width={10}
              height={10}
              cornerRadius={5}
              fill="#FFFFFF"
              stroke={ink}
              strokeWidth={1.8}
            />
          )}
          <Rect
            x={-2}
            y={-2}
            width={4}
            height={4}
            cornerRadius={2}
            fill={ink}
          />
        </Group>
      ))}
      {mark && route.mark && (
        <Tag x={x + 4} y={y + 3} text={route.mark} ink={ink} />
      )}
    </Group>
  );
}

function Axis({
  label,
  line,
  bubble,
}: {
  label: string;
  line: number[];
  bubble: [number, number];
}) {
  const ink = LAYER_INK.axes;
  return (
    <>
      <Line
        name="system-path"
        points={line}
        stroke={ink}
        strokeWidth={1.1}
        dash={LAYER_DASH.axes}
      />
      <Rect
        x={bubble[0] - 9}
        y={bubble[1] - 9}
        width={18}
        height={18}
        cornerRadius={9}
        fill="#FFFFFF"
        stroke={ink}
        strokeWidth={1.4}
      />
      <Text
        x={bubble[0] - 9}
        y={bubble[1] - 5}
        width={18}
        align="center"
        text={label}
        fontSize={10}
        fontStyle="bold"
        fill={ink}
      />
    </>
  );
}

/** The real systems and structure of the run on one floor. Each layer draws on its own. */
export default function SystemLayers({
  systems,
  visible,
  place,
  frame,
}: {
  systems: FloorSystems;
  visible: ReadonlySet<LayerId>;
  place: Place;
  /** The drawn plan area in sheet pixels. */
  frame: { x: number; y: number; width: number; height: number };
}) {
  const devices = systems.devices.filter((row) => visible.has(row.layer));
  const routes = systems.routes.filter((row) => visible.has(row.layer));
  const box = (
    x: number,
    y: number,
    width: number,
    depth: number,
  ): { x: number; y: number; width: number; height: number } => {
    const [cx, cy] = place([x, y]);
    return {
      x: cx - (width * METERS_TO_PX) / 2,
      y: cy - (depth * METERS_TO_PX) / 2,
      width: width * METERS_TO_PX,
      height: depth * METERS_TO_PX,
    };
  };
  return (
    <Group listening={false}>
      {visible.has("footings") &&
        systems.footings.map((row) => {
          const [x, y] = row.center_m;
          const pad = box(x, y, row.width_m, row.length_m);
          return (
            <Group key={row.id} name="system-item" id={`footings:${row.id}`}>
              <Rect
                {...pad}
                stroke={LAYER_INK.footings}
                strokeWidth={1.6}
                dash={LAYER_DASH.footings}
              />
              {row.code && (
                <Tag
                  x={pad.x + 3}
                  y={pad.y + pad.height - 12}
                  text={row.code}
                  ink={LAYER_INK.footings}
                />
              )}
            </Group>
          );
        })}
      {visible.has("axes") &&
        systems.axes.map((axis) => {
          // An X axis stands at one X position and runs along Y.
          const [x, y] = place([axis.position_m, axis.position_m]);
          const { x: left, y: top } = frame;
          return (
            <Group key={axis.id} name="system-item" id={`axes:${axis.id}`}>
              {axis.axis_direction === "X" ? (
                <Axis
                  label={axis.axis_label}
                  line={[x, top - 5, x, top + frame.height]}
                  bubble={[x, top - 14]}
                />
              ) : (
                <Axis
                  label={axis.axis_label}
                  line={[left - 5, y, left + frame.width, y]}
                  bubble={[left - 14, y]}
                />
              )}
            </Group>
          );
        })}
      {visible.has("beams") &&
        systems.beams.map((beam) => {
          const [x0, y0] = place(beam.start_m);
          const [x1, y1] = place(beam.end_m);
          const length = Math.hypot(x1 - x0, y1 - y0) || 1;
          const half = (beam.width_m * METERS_TO_PX) / 2;
          const dx = (-(y1 - y0) / length) * half;
          const dy = ((x1 - x0) / length) * half;
          return (
            <Group key={beam.id} name="system-item" id={`beams:${beam.id}`}>
              <Line
                name="system-path"
                points={[
                  x0 + dx,
                  y0 + dy,
                  x1 + dx,
                  y1 + dy,
                  x1 - dx,
                  y1 - dy,
                  x0 - dx,
                  y0 - dy,
                ]}
                closed
                stroke={LAYER_INK.beams}
                strokeWidth={1.4}
                dash={LAYER_DASH.beams}
              />
              <Tag
                x={(x0 + x1) / 2 + 4}
                y={(y0 + y1) / 2 - 12}
                text={beam.code}
                ink={LAYER_INK.beams}
              />
            </Group>
          );
        })}
      {visible.has("columns") &&
        systems.columns.map((row) => {
          const rect = box(row.x_m, row.y_m, row.width_m, row.depth_m);
          return (
            <Group key={row.id} name="system-item" id={`columns:${row.id}`}>
              <Rect {...rect} fill={LAYER_INK.columns} />
              <Tag
                x={rect.x + rect.width + 2}
                y={rect.y - 9}
                text={row.label}
                ink={LAYER_INK.columns}
              />
            </Group>
          );
        })}
      {routes.map((route) => (
        <Route
          key={`${route.layer}:${route.id}`}
          route={route}
          place={place}
          mark={visible.has("pipeMarks")}
        />
      ))}
      {devices.map((device) => {
        const [x, y] = place([device.x, device.y]);
        return (
          <Group
            key={device.id}
            name="system-item"
            id={`${device.layer}:${device.id}`}
            x={x}
            y={y}
          >
            <DeviceMark device={device} />
            {visible.has("circuits") && device.circuit && (
              <Tag
                x={8}
                y={3}
                text={device.circuit}
                ink={LAYER_INK[device.layer]}
              />
            )}
          </Group>
        );
      })}
    </Group>
  );
}
