import { useMemo, useState, useCallback, useEffect, useRef } from "react";
import { Layer, Line, Rect, Stage, Text } from "react-konva";
import type Konva from "konva";
import type { DisciplineFilter, FloorLayoutDTO, RoomLayoutDTO } from "./types";
import { DISCIPLINE_COLORS } from "./types";
import { METERS_TO_PX } from "./ScaleBar";
import ScaleBar from "./ScaleBar";
import NorthArrow from "./NorthArrow";
import RoomShape from "./RoomShape";
import {
  calculateFitTransform,
  calculateWheelTransform,
  stabilizeViewportSize,
} from "./canvasViewportMath";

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

  const containerRef = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ width: 800, height: 600 });
  useEffect(() => {
    const element = containerRef.current;
    if (!element || typeof ResizeObserver === "undefined") {
      return;
    }
    const measure = (rect: Pick<DOMRectReadOnly, "width" | "height">) => {
      setSize((previous) => stabilizeViewportSize(previous, rect));
    };
    measure(element.getBoundingClientRect());
    const observer = new ResizeObserver(([entry]) => {
      if (entry) {
        measure(entry.contentRect);
      }
    });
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
    const transform = calculateFitTransform(
      floorBounds,
      size,
      VIEWPORT_PADDING_PX,
    );
    setStageScale((previous) =>
      Math.abs(previous - transform.scale) < 0.0001
        ? previous
        : transform.scale,
    );
    setStagePosition((previous) =>
      Math.abs(previous.x - transform.x) < 0.1 &&
      Math.abs(previous.y - transform.y) < 0.1
        ? previous
        : { x: transform.x, y: transform.y },
    );
  }, [floor, floorBounds, size]);

  const handleWheel = useCallback(
    (event: Konva.KonvaEventObject<WheelEvent>) => {
      event.evt.preventDefault();
      const pointer = event.target.getStage()?.getPointerPosition();
      if (!pointer) {
        return;
      }
      const transform = calculateWheelTransform(
        { scale: stageScale, ...stagePosition },
        pointer,
        event.evt.deltaY,
      );
      setStageScale(transform.scale);
      setStagePosition({ x: transform.x, y: transform.y });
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
      data-stage-scale={stageScale.toFixed(4)}
      data-stage-x={stagePosition.x.toFixed(2)}
      data-stage-y={stagePosition.y.toFixed(2)}
      data-viewport-width={size.width}
      data-viewport-height={size.height}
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
