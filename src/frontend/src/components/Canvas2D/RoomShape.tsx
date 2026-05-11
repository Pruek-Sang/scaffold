import { Group, Rect } from "react-konva";
import type { RoomLayoutDTO } from "./types";
import { getRoomColor } from "./types";
import { METERS_TO_PX } from "./ScaleBar";
import RoomLabel from "./RoomLabel";
import DimensionLine from "./DimensionLine";

interface RoomShapeProps {
  room: RoomLayoutDTO;
  isSelected: boolean;
  onSelect: (roomId: string) => void;
}

/**
 * RoomShape component — a single room rendered as a coloured rectangle
 * with label and dimension lines.
 */
export default function RoomShape({
  room,
  isSelected,
  onSelect,
}: RoomShapeProps) {
  const xPx = room.x * METERS_TO_PX;
  const yPx = room.y * METERS_TO_PX;
  const wPx = room.width * METERS_TO_PX;
  const lPx = room.length * METERS_TO_PX;
  const color = getRoomColor(room.room_type);

  return (
    <Group>
      {/* Room rectangle */}
      <Rect
        x={xPx}
        y={yPx}
        width={wPx}
        height={lPx}
        fill={color}
        stroke={isSelected ? "#F59E0B" : "#eef2f7"}
        strokeWidth={isSelected ? 3 : 2}
        cornerRadius={2}
        shadowColor="rgba(0,0,0,0.4)"
        shadowBlur={10}
        shadowOffset={{ x: 2, y: 2 }}
        onClick={() => onSelect(room.room_id)}
        onTap={() => onSelect(room.room_id)}
      />
      {/* Room label */}
      <RoomLabel room={room} />
      {/* Dimension lines */}
      <DimensionLine room={room} />
    </Group>
  );
}
