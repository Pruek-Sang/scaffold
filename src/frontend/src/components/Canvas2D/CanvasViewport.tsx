import { useMemo, useState, useCallback } from "react";
import { Layer, Line, Rect, Stage, Text } from "react-konva";
import type Konva from "konva";
import type { FloorLayoutDTO, RoomLayoutDTO } from "./types";
import { METERS_TO_PX } from "./ScaleBar";
import ScaleBar from "./ScaleBar";
import NorthArrow from "./NorthArrow";
import RoomShape from "./RoomShape";

interface CanvasViewportProps {
  floor: FloorLayoutDTO | null;
  selectedRoomId: string | null;
  onSelectRoom: (roomId: string | null) => void;
}

/**
 * CanvasViewport — Main Konva Stage component for rendering a single floor plan.
 *
 * Features:
 * - Full-floor rendering with grid background
 * - Room shapes with labels and dimension lines
 * - Scale bar and north arrow
 * - Pan & zoom via mouse wheel
 */
export default function CanvasViewport({
  floor,
  selectedRoomId,
  onSelectRoom,
}: CanvasViewportProps) {
  const [stageScale, setStageScale] = useState(0.9);
  const [stagePosition, setStagePosition] = useState({ x: 30, y: 20 });

  const handleWheel = useCallback(
    (event: Konva.KonvaEventObject<WheelEvent>) => {
      event.evt.preventDefault();
      const scaleBy = 1.1;
      const oldScale = stageScale;
      const pointer = event.target.getStage()?.getPointerPosition();
      if (!pointer) {
        return;
      }
      const mousePointTo = {
        x: (pointer.x - stagePosition.x) / oldScale,
        y: (pointer.y - stagePosition.y) / oldScale,
      };
      const newScale =
        event.evt.deltaY < 0 ? oldScale * scaleBy : oldScale / scaleBy;
      setStageScale(Math.max(0.2, Math.min(newScale, 3)));
      setStagePosition({
        x: pointer.x - mousePointTo.x * newScale,
        y: pointer.y - mousePointTo.y * newScale,
      });
    },
    [stageScale, stagePosition],
  );

  const handleSelectRoom = useCallback(
    (roomId: string) => {
      onSelectRoom(roomId === selectedRoomId ? null : roomId);
    },
    [onSelectRoom, selectedRoomId],
  );

  // Background grid
  const gridLines = useMemo(() => {
    if (!floor) {
      return [];
    }
    const totalW = Math.max(floor.total_width * METERS_TO_PX, 400);
    const totalL = Math.max(floor.total_length * METERS_TO_PX, 400);
    const lines: { x1: number; y1: number; x2: number; y2: number }[] = [];
    const gridStep = METERS_TO_PX; // 1m grid

    for (let gx = 0; gx <= totalW; gx += gridStep) {
      lines.push({ x1: gx, y1: 0, x2: gx, y2: totalL });
    }
    for (let gy = 0; gy <= totalL; gy += gridStep) {
      lines.push({ x1: 0, y1: gy, x2: totalW, y2: gy });
    }
    return lines;
  }, [floor]);

  if (!floor) {
    return (
      <Stage width={800} height={600}>
        <Layer>
          <Text
            x={300}
            y={280}
            text="Select a floor to view"
            fontSize={14}
            fill="#8b95a3"
            fontFamily="IBM Plex Sans Thai, sans-serif"
          />
        </Layer>
      </Stage>
    );
  }

  const totalW = Math.max(floor.total_width * METERS_TO_PX, 400);
  const totalL = Math.max(floor.total_length * METERS_TO_PX, 400);

  return (
    <Stage
      width={800}
      height={600}
      scaleX={stageScale}
      scaleY={stageScale}
      x={stagePosition.x}
      y={stagePosition.y}
      onWheel={handleWheel}
      style={{ background: "#080a0d", borderRadius: "8px" }}
    >
      <Layer>
        {/* Background */}
        <Rect
          x={0}
          y={0}
          width={totalW}
          height={totalL}
          fill="#0a0d14"
          stroke="#2b313c"
          strokeWidth={1}
        />
        {/* Grid */}
        {gridLines.map((line, i) => (
          <Line
            key={i}
            x={line.x1}
            y={line.y1}
            points={[0, 0, line.x2 - line.x1, line.y2 - line.y1]}
            stroke="#1a1e2a"
            strokeWidth={0.5}
          />
        ))}
        {/* Rooms */}
        {floor.rooms.map((room: RoomLayoutDTO) => (
          <RoomShape
            key={room.room_id}
            room={room}
            isSelected={selectedRoomId === room.room_id}
            onSelect={handleSelectRoom}
          />
        ))}
        {/* Scale bar (relative to stage, in screen coords) */}
        <ScaleBar x={16} y={totalL - 40} />
        {/* North arrow */}
        <NorthArrow x={totalW - 40} y={20} />
        {/* Floor label */}
        <Text
          x={16}
          y={8}
          text={floor.floor_name}
          fontSize={16}
          fontStyle="bold"
          fill="#eef2f7"
          fontFamily="IBM Plex Sans Thai, Sarabun, sans-serif"
        />
        <Text
          x={16}
          y={28}
          text={`${floor.rooms.length} rooms · ${floor.total_width}m × ${floor.total_length}m`}
          fontSize={11}
          fill="#8b95a3"
          fontFamily="JetBrains Mono, monospace"
        />
      </Layer>
    </Stage>
  );
}
