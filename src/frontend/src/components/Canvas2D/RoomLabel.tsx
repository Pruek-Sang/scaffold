import { Group, Text } from "react-konva";
import type { RoomLayoutDTO } from "./types";
import { METERS_TO_PX } from "./ScaleBar";
import { canRenderRoomPlanDetail } from "./roomPlanDetailKind";

interface RoomLabelProps {
  room: RoomLayoutDTO;
  viewportScale?: number;
}

/**
 * RoomLabel component — centered room name + area label.
 * Rendered at the center of the room rectangle.
 */
export default function RoomLabel({ room, viewportScale = 1 }: RoomLabelProps) {
  const roomWidthPx = room.width * METERS_TO_PX;
  const roomLengthPx = room.length * METERS_TO_PX;
  const hasPlanDetail = canRenderRoomPlanDetail(
    room.room_type,
    roomWidthPx,
    roomLengthPx,
  );
  const narrow = roomWidthPx < 180;
  const centerX =
    room.x * METERS_TO_PX +
    roomWidthPx * (hasPlanDetail && !narrow ? 0.3 : 0.5);
  const centerY =
    room.y * METERS_TO_PX + roomLengthPx * (hasPlanDetail ? 0.62 : 0.5);
  const isSmallRoom = room.width * room.length < 6; // small room threshold
  const availableWidth =
    hasPlanDetail && !narrow ? roomWidthPx * 0.52 : roomWidthPx;
  const labelWidth = Math.max(
    Math.min(availableWidth - 12, 160),
    Math.min(availableWidth, 24),
  );
  const screenSafeFontSize = (baseSize: number, minimumScreenPx: number) =>
    Math.min(
      baseSize * 2.75,
      Math.max(baseSize, minimumScreenPx / Math.max(viewportScale, 0.1)),
    );
  const nameFontSize = Math.min(
    screenSafeFontSize(isSmallRoom ? 12 : 14, 10),
    roomLengthPx / 4,
    labelWidth / 5,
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
        y={nameFontSize * 0.7}
        width={labelWidth}
        align="center"
        text={`${room.area_m2.toFixed(1)} m²`}
        fontSize={areaFontSize}
        fontStyle="italic"
        fill="#52616E"
        fontFamily="JetBrains Mono, monospace"
      />
    </Group>
  );
}
