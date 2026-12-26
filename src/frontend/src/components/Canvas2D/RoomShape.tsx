import { Group, Rect } from "react-konva";
import type { LayerId } from "./planLayers";
import type { RoomLayoutDTO } from "./types";
import { getRoomColor } from "./types";
import { METERS_TO_PX } from "./ScaleBar";
import RoomLabel from "./RoomLabel";
import DimensionLine from "./DimensionLine";
import RoomPlanDetail from "./RoomPlanDetail";
import type { Box } from "./planSymbolPlacement";
import type { LabelLayout } from "./roomLabelLayout";

interface RoomShapeProps {
  room: RoomLayoutDTO;
  isSelected: boolean;
  onSelect: (roomId: string) => void;
  showOutline?: boolean;
  viewportScale?: number;
  doorSweeps?: Box[];
  label?: LabelLayout;
  visible: ReadonlySet<LayerId>;
  runFixtures?: boolean;
}

/**
 * RoomShape component — a single room rendered as a coloured rectangle
 * with label and dimension lines.
 */
export default function RoomShape({
  room,
  isSelected,
  onSelect,
  showOutline = true,
  viewportScale = 1,
  doorSweeps,
  label,
  visible,
  runFixtures,
}: RoomShapeProps) {
  const xPx = room.x * METERS_TO_PX;
  const yPx = room.y * METERS_TO_PX;
  const wPx = room.width * METERS_TO_PX;
  const lPx = room.length * METERS_TO_PX;
  const color = getRoomColor(room.room_type);

  return (
    <Group>
      {/* Room rectangle */}
      {visible.has("rooms") && (
        <Rect
          x={xPx}
          y={yPx}
          width={wPx}
          height={lPx}
          fill={color}
          stroke={isSelected ? "#D97706" : showOutline ? "#4B5563" : undefined}
          strokeWidth={isSelected ? 3 : showOutline ? 1.5 : 0}
          onClick={() => onSelect(room.room_id)}
          onTap={() => onSelect(room.room_id)}
        />
      )}
      {visible.has("furniture") && (
        <RoomPlanDetail
          room={room}
          doorSweeps={doorSweeps}
          runFixtures={runFixtures}
        />
      )}
      {/* Room label */}
      {visible.has("labels") && (
        <RoomLabel room={room} viewportScale={viewportScale} label={label} />
      )}
      {/* Interactive room dimensions stay clipped to the selected room. */}
      {isSelected && visible.has("dimensions") ? (
        <DimensionLine room={room} />
      ) : null}
    </Group>
  );
}
