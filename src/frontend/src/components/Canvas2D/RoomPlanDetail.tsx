import { Group, Line, Rect } from "react-konva";
import { detailPlacement, type Box } from "./planSymbolPlacement";

import { METERS_TO_PX } from "./ScaleBar";
import type { RoomLayoutDTO } from "./types";
import {
  canRenderRoomPlanDetail,
  getRoomPlanDetailKind,
  type RoomPlanDetailKind,
} from "./roomPlanDetailKind";

function FloorPattern({
  height,
  kind,
  width,
  x,
  y,
}: {
  height: number;
  kind: RoomPlanDetailKind;
  width: number;
  x: number;
  y: number;
}) {
  const lines = [];
  const spacing = kind === "parking" ? 20 : 16;

  if (kind === "bathroom" || kind === "kitchen") {
    for (let offset = spacing; offset < width; offset += spacing) {
      lines.push(
        <Line
          key={`vertical-${offset}`}
          points={[x + offset, y, x + offset, y + height]}
          stroke="#6EA7B0"
          strokeWidth={0.45}
          opacity={0.28}
        />,
      );
    }
    for (let offset = spacing; offset < height; offset += spacing) {
      lines.push(
        <Line
          key={`horizontal-${offset}`}
          points={[x, y + offset, x + width, y + offset]}
          stroke="#6EA7B0"
          strokeWidth={0.45}
          opacity={0.28}
        />,
      );
    }
  } else if (kind === "bedroom") {
    for (let offset = 12; offset < height; offset += 12) {
      lines.push(
        <Line
          key={`wood-${offset}`}
          points={[x, y + offset, x + width, y + offset]}
          stroke="#A97055"
          strokeWidth={0.45}
          opacity={0.18}
        />,
      );
    }
  } else if (kind === "parking") {
    for (let offset = -height; offset < width; offset += spacing) {
      lines.push(
        <Line
          key={`parking-${offset}`}
          points={[
            x + Math.max(offset, 0),
            y + Math.max(-offset, 0),
            x + Math.min(offset + height, width),
            y + Math.min(height, width - offset),
          ]}
          stroke="#77838C"
          strokeWidth={0.55}
          opacity={0.2}
        />,
      );
    }
  }

  return <>{lines}</>;
}

/**
 * Presentation-only plan symbols derived from the persisted room type.
 * They improve Canvas recognition but never become quantities or CAD sources.
 */
export default function RoomPlanDetail({
  room,
  doorSweeps = [],
  runFixtures = false,
}: {
  room: RoomLayoutDTO;
  doorSweeps?: Box[];
  /** The run draws this room's fixtures. Keep only the floor pattern here. */
  runFixtures?: boolean;
}) {
  const kind = getRoomPlanDetailKind(room.room_type);
  const x = room.x * METERS_TO_PX;
  const y = room.y * METERS_TO_PX;
  const width = room.width * METERS_TO_PX;
  const height = room.length * METERS_TO_PX;
  if (!canRenderRoomPlanDetail(room.room_type, width, height)) {
    return null;
  }

  const { pad, detailWidth, detailHeight, corner } = detailPlacement(
    { x, y, width, height },
    doorSweeps,
  );
  if (kind === "parking" && room.net_area_m2 != null && room.width >= 5.5) {
    const carW = width * 0.22,
      carH = height * 0.38;
    const startY = y + height * 0.08;
    const safe = [startY, y + height * 0.54].find((top) =>
      [0.28, 0.72].every((fraction) => {
        const left = x + width * fraction - carW / 2;
        return doorSweeps.every(
          (d) =>
            d.x + d.width <= left ||
            d.x >= left + carW ||
            d.y + d.height <= top ||
            d.y >= top + carH,
        );
      }),
    );
    return (
      <Group
        listening={false}
        name="room-plan-detail intent-plan-detail:parking"
      >
        <FloorPattern height={height} kind={kind} width={width} x={x} y={y} />
        <Line
          points={[
            x + width / 2,
            y + height * 0.14,
            x + width / 2,
            y + height * 0.4,
          ]}
          stroke="#9ca9ae"
          strokeWidth={1}
          dash={[4, 4]}
        />
        {safe != null &&
          [0.28, 0.72].map((fraction) => (
            <Group key={fraction} x={x + width * fraction - carW / 2} y={safe}>
              <Rect
                width={carW}
                height={carH}
                stroke="#34434D"
                strokeWidth={1}
                fill="#F2F6F7"
                cornerRadius={6}
              />
              <Rect
                x={carW * 0.12}
                y={carH * 0.19}
                width={carW * 0.76}
                height={carH * 0.5}
                fill="#d7e4e8"
                stroke="#71808a"
                strokeWidth={0.7}
              />
            </Group>
          ))}
      </Group>
    );
  }
  const detailX = corner?.x ?? x;
  const detailY = corner?.y ?? y;
  const ink = "#34434D";
  const softInk = "#71808A";

  return (
    <Group
      listening={false}
      name={`room-plan-detail intent-plan-detail:${kind}`}
    >
      <FloorPattern height={height} kind={kind} width={width} x={x} y={y} />

      {corner && !runFixtures && (
        <Group>
          {kind === "bedroom" && (
            <Group>
              <Rect
                x={detailX}
                y={detailY}
                width={detailWidth}
                height={detailHeight}
                fill="#EEE3DC"
                stroke={ink}
                strokeWidth={1}
              />
              <Rect
                x={detailX + 3}
                y={detailY + 3}
                width={detailWidth - 6}
                height={Math.max(8, detailHeight * 0.24)}
                fill="#FFFFFF"
                stroke={softInk}
                strokeWidth={0.7}
              />
              <Line
                points={[
                  detailX + detailWidth * 0.5,
                  detailY + 3,
                  detailX + detailWidth * 0.5,
                  detailY + detailHeight * 0.28,
                ]}
                stroke={softInk}
                strokeWidth={0.7}
              />
            </Group>
          )}

          {kind === "bathroom" && (
            <Group>
              <Rect
                x={detailX}
                y={detailY}
                width={detailWidth * 0.44}
                height={detailHeight * 0.46}
                fill="#F8FCFC"
                stroke={ink}
                strokeWidth={1}
                cornerRadius={Math.min(10, detailWidth * 0.18)}
              />
              <Rect
                x={detailX + detailWidth * 0.54}
                y={detailY}
                width={detailWidth * 0.46}
                height={detailHeight * 0.34}
                fill="#FFFFFF"
                stroke={ink}
                strokeWidth={1}
              />
              <Line
                points={[
                  detailX + detailWidth * 0.58,
                  detailY + detailHeight * 0.29,
                  detailX + detailWidth * 0.96,
                  detailY + detailHeight * 0.04,
                ]}
                stroke="#2F9AA8"
                strokeWidth={0.8}
              />
              <Rect
                x={detailX + detailWidth * 0.54}
                y={detailY + detailHeight * 0.58}
                width={detailWidth * 0.46}
                height={detailHeight * 0.42}
                fill="#DDF4F5"
                stroke={ink}
                strokeWidth={1}
              />
            </Group>
          )}

          {kind === "kitchen" && (
            <Group>
              <Rect
                x={detailX}
                y={detailY}
                width={detailWidth}
                height={Math.max(12, detailHeight * 0.34)}
                fill="#E6E0D2"
                stroke={ink}
                strokeWidth={1}
              />
              <Rect
                x={detailX + detailWidth * 0.1}
                y={detailY + 3}
                width={detailWidth * 0.28}
                height={Math.max(6, detailHeight * 0.2)}
                fill="#D7EEF0"
                stroke={softInk}
                strokeWidth={0.7}
              />
              {[0.58, 0.78].map((ratio) => (
                <Rect
                  key={ratio}
                  x={detailX + detailWidth * ratio}
                  y={detailY + 4}
                  width={Math.max(5, detailWidth * 0.1)}
                  height={Math.max(5, detailHeight * 0.16)}
                  fill="#FFFFFF"
                  stroke={softInk}
                  strokeWidth={0.7}
                />
              ))}
            </Group>
          )}

          {kind === "living" && (
            <Group>
              <Rect
                x={detailX}
                y={detailY}
                width={detailWidth}
                height={Math.max(13, detailHeight * 0.38)}
                fill="#D9DED9"
                stroke={ink}
                strokeWidth={1}
                cornerRadius={3}
              />
              <Line
                points={[
                  detailX + detailWidth * 0.18,
                  detailY,
                  detailX + detailWidth * 0.18,
                  detailY + detailHeight * 0.38,
                  detailX + detailWidth * 0.82,
                  detailY + detailHeight * 0.38,
                  detailX + detailWidth * 0.82,
                  detailY,
                ]}
                stroke={softInk}
                strokeWidth={0.65}
              />
              <Rect
                x={detailX + detailWidth * 0.22}
                y={detailY + detailHeight * 0.58}
                width={detailWidth * 0.56}
                height={detailHeight * 0.28}
                fill="#F1ECE2"
                stroke={softInk}
                strokeWidth={0.8}
              />
            </Group>
          )}

          {kind === "dining" && (
            <Group>
              <Rect
                x={detailX + detailWidth * 0.16}
                y={detailY + detailHeight * 0.18}
                width={detailWidth * 0.68}
                height={detailHeight * 0.58}
                fill="#F2E5D4"
                stroke={ink}
                strokeWidth={1}
              />
              {[0.02, 0.86].flatMap((xRatio) =>
                [0.16, 0.56].map((yRatio) => (
                  <Rect
                    key={`${xRatio}-${yRatio}`}
                    x={detailX + detailWidth * xRatio}
                    y={detailY + detailHeight * yRatio}
                    width={detailWidth * 0.12}
                    height={detailHeight * 0.18}
                    fill="#D8DDE0"
                    stroke={softInk}
                    strokeWidth={0.6}
                  />
                )),
              )}
            </Group>
          )}

          {kind === "parking" && (
            <Group>
              <Rect
                x={detailX + detailWidth * 0.14}
                y={detailY}
                width={detailWidth * 0.72}
                height={detailHeight}
                fill="rgba(255,255,255,0.34)"
                stroke={ink}
                strokeWidth={1}
                cornerRadius={Math.min(8, detailWidth * 0.12)}
              />
              <Rect
                x={detailX + detailWidth * 0.25}
                y={detailY + detailHeight * 0.18}
                width={detailWidth * 0.5}
                height={detailHeight * 0.42}
                fill="#D7E4E8"
                stroke={softInk}
                strokeWidth={0.7}
              />
            </Group>
          )}

          {kind === "utility" && (
            <Group>
              <Rect
                x={detailX}
                y={detailY}
                width={detailWidth * 0.46}
                height={detailHeight}
                fill="#E4E8E5"
                stroke={ink}
                strokeWidth={1}
              />
              <Rect
                x={detailX + detailWidth * 0.54}
                y={detailY}
                width={detailWidth * 0.46}
                height={detailHeight}
                fill="#FFFFFF"
                stroke={ink}
                strokeWidth={1}
                cornerRadius={Math.min(10, detailWidth * 0.2)}
              />
              <Rect
                x={detailX + detailWidth * 0.63}
                y={detailY + detailHeight * 0.28}
                width={detailWidth * 0.28}
                height={detailHeight * 0.36}
                fill="#D7EDEF"
                stroke={softInk}
                strokeWidth={0.7}
                cornerRadius={Math.min(8, detailWidth * 0.13)}
              />
            </Group>
          )}

          {kind === "circulation" && (
            <Rect
              x={x + pad}
              y={y + height * 0.42}
              width={Math.max(8, width - pad * 2)}
              height={Math.max(8, height * 0.16)}
              fill="rgba(255,255,255,0.36)"
              stroke="#A6ADB2"
              strokeWidth={0.55}
              dash={[4, 4]}
            />
          )}
        </Group>
      )}
    </Group>
  );
}
