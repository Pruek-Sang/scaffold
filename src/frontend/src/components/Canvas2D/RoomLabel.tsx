import { Group, Text } from "react-konva";
import { freeLabelY, detailPlacement, type Box } from "./planSymbolPlacement";
import type { RoomLayoutDTO } from "./types";
import { METERS_TO_PX } from "./ScaleBar";
import { canRenderRoomPlanDetail } from "./roomPlanDetailKind";

interface RoomLabelProps {
  room: RoomLayoutDTO;
  viewportScale?: number;
  doorSweeps?: Box[];
}

/**
 * RoomLabel component — centered room name + area label.
 * Rendered at the center of the room rectangle.
 */
export default function RoomLabel({
  room,
  viewportScale = 1,
  doorSweeps = [],
}: RoomLabelProps) {
  const roomWidthPx = room.width * METERS_TO_PX;
  const roomLengthPx = room.length * METERS_TO_PX;
  const hasPlanDetail = canRenderRoomPlanDetail(
    room.room_type,
    roomWidthPx,
    roomLengthPx,
  );
  const net = room.net_area_m2;
  if (net != null && roomLengthPx <= 52) {
    const labelMid = freeLabelY(
      {
        x: room.x * METERS_TO_PX,
        y: room.y * METERS_TO_PX,
        width: roomWidthPx,
        height: roomLengthPx,
      },
      doorSweeps,
    );

    return (
      <Text
        x={room.x * METERS_TO_PX + 6}
        y={labelMid - 4.5}
        text={`${room.name} · ${net.toFixed(2)} m² net`}
        align="center"
        fontSize={9}
        fontStyle="bold"
        width={roomWidthPx - 12}
        listening={false}
        fill="#17212B"
      />
    );
  }
  const narrow = roomWidthPx < 180;
  const x = room.x * METERS_TO_PX;
  const y = room.y * METERS_TO_PX;
  let centerX = x + roomWidthPx * (hasPlanDetail && !narrow ? 0.3 : 0.5);
  let centerY =
    y +
    roomLengthPx *
      (net != null && hasPlanDetail ? 0.56 : hasPlanDetail ? 0.62 : 0.5);
  if (net != null) {
    // Centre the label in the free part of the middle band, including
    // incoming doors whose source belongs to the neighbouring room.
    let left = x;
    let right = x + roomWidthPx;
    for (const door of doorSweeps) {
      const end = door.x + door.width;
      const bottom = door.y + door.height;
      if (
        end <= x ||
        door.x >= right ||
        bottom <= y ||
        door.y >= y + roomLengthPx
      )
        continue;
      if (door.y >= centerY && door.x < centerX + 36 && end > centerX - 36) {
        centerY = Math.min(centerY, door.y - 23);
      }
      if (door.y < centerY + 15 && bottom > centerY - 15) {
        if (door.x <= x + 1 && end < centerX) left = Math.max(left, end);
        if (end >= x + roomWidthPx - 1 && door.x > centerX)
          right = Math.min(right, door.x);
      }
    }
    centerX = (left + right) / 2;
  }
  if (net != null && hasPlanDetail) {
    const { corner, detailWidth, detailHeight } = detailPlacement(
      { x, y, width: roomWidthPx, height: roomLengthPx },
      doorSweeps,
    );
    if (corner) {
      const width = Math.min(roomWidthPx - 10, 86);
      centerY = freeLabelY(
        { x: centerX - width / 2, y, width, height: roomLengthPx },
        [
          ...doorSweeps,
          { ...corner, width: detailWidth, height: detailHeight },
        ],
      );
    }
  }
  const isSmallRoom = room.width * room.length < 6; // small room threshold
  const availableWidth =
    hasPlanDetail && !narrow ? roomWidthPx * 0.52 : roomWidthPx;
  const labelWidth = Math.max(
    Math.min(availableWidth - 12, 160),
    Math.min(availableWidth, 24),
  );
  if (net != null) {
    // A side door can leave a narrow strip that cannot contain the text.
    const half = labelWidth / 2 + 5;
    centerX = Math.max(x + half, Math.min(x + roomWidthPx - half, centerX));
    if (roomWidthPx < 95) {
      centerY = freeLabelY(
        { x, y, width: roomWidthPx, height: roomLengthPx },
        doorSweeps,
      );
      centerY = Math.max(y + 20, Math.min(y + roomLengthPx - 20, centerY));
    }
  }
  const screenSafeFontSize = (baseSize: number, minimumScreenPx: number) =>
    Math.min(
      baseSize * 2.75,
      Math.max(baseSize, minimumScreenPx / Math.max(viewportScale, 0.1)),
    );
  const nameFontSize = Math.min(
    screenSafeFontSize(isSmallRoom ? 12 : 14, 10),
    roomLengthPx / 4,
    labelWidth / (net != null ? 6.4 : 5),
  );
  const areaFontSize = Math.min(
    screenSafeFontSize(isSmallRoom ? 10 : 12, 9),
    roomLengthPx / 5,
    labelWidth / 5,
  );

  return (
    <Group x={centerX} y={centerY}>
      {/* Room name */}
      <Text
        x={-labelWidth / 2}
        y={-nameFontSize * 1.5}
        height={nameFontSize * 2.05}
        verticalAlign="middle"
        ellipsis
        width={labelWidth}
        align="center"
        text={room.name}
        fontSize={nameFontSize}
        fontStyle="bold"
        fill="#17212B"
        fontFamily="IBM Plex Sans Thai, Sarabun, sans-serif"
        wrap="word"
      />
      {/* Room area */}
      <Text
        x={-labelWidth / 2}
        y={nameFontSize * (net != null ? 0.5 : 0.7)}
        width={labelWidth}
        align="center"
        text={
          net == null
            ? `${room.area_m2.toFixed(1)} m²`
            : `${net.toFixed(2)} m² net`
        }
        fontSize={
          net == null ? areaFontSize : Math.min(areaFontSize, labelWidth / 7.7)
        }
        fontStyle="italic"
        fill="#52616E"
        fontFamily="JetBrains Mono, monospace"
      />
    </Group>
  );
}
