import { Group, Rect, Text } from "react-konva";
import {
  AREA_FONT,
  LABEL_FONT,
  roomArea,
  type LabelLayout,
} from "./roomLabelLayout";
import type { RoomLayoutDTO } from "./types";
import { METERS_TO_PX } from "./ScaleBar";
import { canRenderRoomPlanDetail } from "./roomPlanDetailKind";

interface RoomLabelProps {
  room: RoomLayoutDTO;
  viewportScale?: number;
  label?: LabelLayout;
}

export function FittedLabel({
  label,
  area,
  legend = false,
}: {
  label: NonNullable<LabelLayout>;
  area: string;
  legend?: boolean;
}) {
  const { box, rows, size, nameHeight, areaSize, showArea } = label;
  return (
    <Group x={box.x} y={box.y} listening={false}>
      {legend && (
        <Rect
          width={box.width}
          height={box.height}
          fill="#FFFFFF"
          stroke="#CBD5DC"
          cornerRadius={3}
        />
      )}
      <Text
        width={box.width}
        height={nameHeight}
        text={rows.join("\n")}
        fontSize={size}
        fontFamily={LABEL_FONT}
        fontStyle="bold"
        fill={legend || !showArea ? "#175589" : "#17212B"}
        wrap="none"
        align="center"
        verticalAlign="middle"
        lineHeight={1.2}
      />
      {showArea && (
        <Text
          y={nameHeight}
          width={box.width}
          height={box.height - nameHeight}
          text={area}
          fontSize={areaSize}
          fontFamily={AREA_FONT}
          fill="#425260"
          align="center"
          verticalAlign="middle"
          wrap="none"
        />
      )}
    </Group>
  );
}

export default function RoomLabel({
  room,
  viewportScale = 1,
  label,
}: RoomLabelProps) {
  if (room.net_area_m2 != null) {
    return label ? <FittedLabel label={label} area={roomArea(room)} /> : null;
  }

  // Legacy layouts retain a room-name and gross-area pair for every room.
  const width = room.width * METERS_TO_PX;
  const height = room.length * METERS_TO_PX;
  const hasDetail = canRenderRoomPlanDetail(room.room_type, width, height);
  const wide = hasDetail && width >= 180;
  const labelWidth = Math.max(
    1,
    Math.min((wide ? width * 0.52 : width) - 12, 160),
  );
  const small = room.width * room.length < 6;
  const nameSize = Math.min(
    Math.max(small ? 12 : 14, 10 / viewportScale),
    height / 4,
    labelWidth / 5,
  );
  const areaSize = Math.min(
    Math.max(small ? 10 : 12, 9 / viewportScale),
    height / 5,
    labelWidth / 5,
  );
  return (
    <Group
      x={room.x * METERS_TO_PX + width * (wide ? 0.3 : 0.5)}
      y={room.y * METERS_TO_PX + height * (hasDetail ? 0.62 : 0.5)}
      listening={false}
    >
      <Text
        x={-labelWidth / 2}
        y={-nameSize * 1.5}
        height={nameSize * 2.05}
        verticalAlign="middle"
        ellipsis
        width={labelWidth}
        align="center"
        text={room.name}
        fontSize={nameSize}
        fontStyle="bold"
        fill="#17212B"
        fontFamily={LABEL_FONT}
        wrap="word"
      />
      <Text
        x={-labelWidth / 2}
        y={nameSize * 0.7}
        width={labelWidth}
        align="center"
        text={roomArea(room)}
        fontSize={areaSize}
        fontStyle="italic"
        fill="#52616E"
        fontFamily={AREA_FONT}
      />
    </Group>
  );
}
