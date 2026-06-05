import { useMemo, useState, useCallback, useEffect, useRef } from "react";
import { Layer, Line, Rect, Stage, Text } from "react-konva";
import type Konva from "konva";
import type { DisciplineFilter, FloorLayoutDTO, RoomLayoutDTO } from "./types";
import { DISCIPLINE_COLORS } from "./types";
import { METERS_TO_PX } from "./ScaleBar";
import ScaleBar from "./ScaleBar";
import NorthArrow from "./NorthArrow";
import RoomShape from "./RoomShape";

interface CanvasViewportProps {
  floor: FloorLayoutDTO | null;
  selectedRoomId: string | null;
  onSelectRoom: (roomId: string | null) => void;
  /**
   * UX #7: the active discipline "lens". Currently drives a visible
   * active-discipline indicator on the canvas (so the tabs are no longer
   * inert). Full per-discipline geometry overlays (lighting, pipes, columns)
   * require backend discipline data on the canvas DTO — tracked as a follow-up.
   */
  disciplineFilter?: DisciplineFilter;
}

const DISCIPLINE_LABELS: Record<Exclude<DisciplineFilter, "all">, string> = {
  architecture: "สถาปัตยกรรม",
  electrical: "ไฟฟ้า",
  sanitary: "สุขาภิบาล",
  civil: "โครงสร้าง",
};

/**
 * CanvasViewport — Main Konva Stage component for rendering a single floor plan.
 *
 * Features:
 * - Full-floor rendering with grid background
 * - Room shapes with labels and dimension lines
 * - Scale bar and north arrow
 * - Pan & zoom via mouse wheel
 */
const VIEWPORT_PADDING_PX = 32;

export default function CanvasViewport({
  floor,
  selectedRoomId,
  onSelectRoom,
  disciplineFilter = "all",
}: CanvasViewportProps) {
  const [stageScale, setStageScale] = useState(0.9);
  const [stagePosition, setStagePosition] = useState({ x: 30, y: 20 });

  // UX #6: size the Konva Stage to its container instead of a hardcoded
  // 800x600, so the floor plan fills the available viewport. Falls back to
  // 800x600 until the container is measured.
  const containerRef = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ width: 800, height: 600 });
  useEffect(() => {
    const element = containerRef.current;
    if (!element || typeof ResizeObserver === "undefined") {
      return;
    }
    const measure = () => {
      const rect = element.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) {
        setSize({
          width: Math.round(rect.width),
          height: Math.round(rect.height),
        });
      }
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const floorBounds = useMemo(() => {
    if (!floor) {
      return null;
    }
    const fallbackWidth = Math.max(floor.total_width * METERS_TO_PX, 400);
    const fallbackHeight = Math.max(floor.total_length * METERS_TO_PX, 400);
    if (floor.rooms.length === 0) {
      return {
        height: fallbackHeight,
        minX: 0,
        minY: 0,
        width: fallbackWidth,
      };
    }
    const xs = floor.rooms.flatMap((room) => [
      room.x * METERS_TO_PX,
      (room.x + room.width) * METERS_TO_PX,
    ]);
    const ys = floor.rooms.flatMap((room) => [
      room.y * METERS_TO_PX,
      (room.y + room.length) * METERS_TO_PX,
    ]);
    const minX = Math.min(0, ...xs);
    const minY = Math.min(0, ...ys);
    const maxX = Math.max(fallbackWidth, ...xs);
    const maxY = Math.max(fallbackHeight, ...ys);
    return {
      height: Math.max(maxY - minY, 1),
      minX,
      minY,
      width: Math.max(maxX - minX, 1),
    };
  }, [floor]);

  useEffect(() => {
    if (!floor || !floorBounds || size.width <= 0 || size.height <= 0) {
      return;
    }
    const usableWidth = Math.max(size.width - VIEWPORT_PADDING_PX * 2, 1);
    const usableHeight = Math.max(size.height - VIEWPORT_PADDING_PX * 2, 1);
    const fitScale = Math.max(
      0.2,
      Math.min(
        Math.min(
          usableWidth / floorBounds.width,
          usableHeight / floorBounds.height,
        ),
        3,
      ),
    );
    setStageScale(fitScale);
    setStagePosition({
      x:
        (size.width - floorBounds.width * fitScale) / 2 -
        floorBounds.minX * fitScale,
      y:
        (size.height - floorBounds.height * fitScale) / 2 -
        floorBounds.minY * fitScale,
    });
  }, [floor, floorBounds, size.height, size.width]);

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

  const totalW = floor ? Math.max(floor.total_width * METERS_TO_PX, 400) : 0;
  const totalL = floor ? Math.max(floor.total_length * METERS_TO_PX, 400) : 0;
  const fitRatio = floorBounds
    ? Math.min(
        1,
        Math.max(
          (floorBounds.width * stageScale) / Math.max(size.width, 1),
          (floorBounds.height * stageScale) / Math.max(size.height, 1),
        ),
      )
    : 0;

  return (
    <div
      ref={containerRef}
      className="canvas-viewport-fill"
      data-testid="canvas-viewport-fill"
      data-fit-ratio={fitRatio.toFixed(2)}
    >
      <Stage
        width={size.width}
        height={size.height}
        scaleX={floor ? stageScale : 1}
        scaleY={floor ? stageScale : 1}
        x={floor ? stagePosition.x : 0}
        y={floor ? stagePosition.y : 0}
        onWheel={floor ? handleWheel : undefined}
        style={{ background: "#080a0d", borderRadius: "8px" }}
      >
        {!floor ? (
          <Layer>
            <Text
              x={Math.max(size.width / 2 - 80, 16)}
              y={Math.max(size.height / 2 - 8, 16)}
              text="Select a floor to view"
              fontSize={14}
              fill="#8b95a3"
              fontFamily="IBM Plex Sans Thai, sans-serif"
            />
          </Layer>
        ) : (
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
            {/* UX #7: visible active-discipline indicator so the discipline
                tabs have a real effect (full overlays pending backend data). */}
            {disciplineFilter !== "all" && (
              <>
                <Rect
                  x={16}
                  y={48}
                  width={12}
                  height={12}
                  cornerRadius={2}
                  fill={DISCIPLINE_COLORS[disciplineFilter]}
                />
                <Text
                  x={34}
                  y={48}
                  text={`เลเยอร์: ${DISCIPLINE_LABELS[disciplineFilter]}`}
                  fontSize={12}
                  fill={DISCIPLINE_COLORS[disciplineFilter]}
                  fontFamily="IBM Plex Sans Thai, Sarabun, sans-serif"
                />
              </>
            )}
          </Layer>
        )}
      </Stage>
    </div>
  );
}
