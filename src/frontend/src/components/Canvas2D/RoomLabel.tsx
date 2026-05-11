import { Group, Text } from "react-konva";
import type { RoomLayoutDTO } from "./types";
import { METERS_TO_PX } from "./ScaleBar";

interface RoomLabelProps {
  room: RoomLayoutDTO;
}

/**
 * RoomLabel component — centered room name + area label.
 * Rendered at the center of the room rectangle.
 */
export default function RoomLabel({ room }: RoomLabelProps) {
  const centerX = room.x * METERS_TO_PX + (room.width * METERS_TO_PX) / 2;
  const centerY = room.y * METERS_TO_PX + (room.length * METERS_TO_PX) / 2;
  const isSmallRoom = room.width * room.length < 6; // small room threshold

  return (
    <Group x={centerX} y={centerY}>
      {/* Room name */}
      <Text
        x={-80}
        y={isSmallRoom ? -18 : -16}
        width={160}
        align="center"
        text={room.name}
        fontSize={isSmallRoom ? 12 : 14}
        fontStyle="bold"
        fill="#eef2f7"
        fontFamily="IBM Plex Sans Thai, Sarabun, sans-serif"
        wrap="word"
      />
      {/* Room area */}
      <Text
        x={-80}
        y={isSmallRoom ? -4 : 4}
        width={160}
        align="center"
        text={`${room.area_m2.toFixed(1)} m²`}
        fontSize={isSmallRoom ? 10 : 12}
        fontStyle="italic"
        fill="#8b95a3"
        fontFamily="JetBrains Mono, monospace"
      />
    </Group>
  );
}
