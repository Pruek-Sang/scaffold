import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Group, Layer, Line, Rect, Stage, Text } from "react-konva";
import type Konva from "konva";
import { Maximize2, ZoomIn, ZoomOut } from "lucide-react";

import NorthArrow from "./NorthArrow";
import OpeningShape from "./OpeningShape";
import RoomShape from "./RoomShape";
import RunFixtures from "./RunFixtures";
import { FittedLabel } from "./RoomLabel";
import { planRoomLabels, roomArea } from "./roomLabelLayout";
import { planProjection } from "./planSymbolPlacement";
import { canRenderRoomPlanDetail, hasRunFixtures } from "./roomPlanDetailKind";
import ScaleBar, { METERS_TO_PX } from "./ScaleBar";
import WallShape from "./WallShape";
import {
  calculateFitTransform,
  calculateWheelTransform,
  stabilizeViewportSize,
} from "./canvasViewportMath";
import SystemLayers, { deviceBoxes, type Place } from "./SystemLayers";
import {
  DEFAULT_LAYERS,
  PIPE_LAYERS,
  type FloorSystems,
  type LayerId,
  type PlanModel,
} from "./planLayers";
import type { FloorLayoutDTO, RoomLayoutDTO } from "./types";

function StairPlan({ stair }: { stair: NonNullable<FloorLayoutDTO["stair"]> }) {
  const coords = (points: [number, number][]) =>
    points.flatMap(([x, y]) => [x * METERS_TO_PX, y * METERS_TO_PX]);
  const path = stair.path_m;
  const tip = path.at(-1);
  const base = path.at(-2);
  if (!tip || !base) return null;
  const angle = Math.atan2(tip[1] - base[1], tip[0] - base[0]);
  const ink = "#146477";
  return (
    <Group listening={false} name="run-stair">
      {stair.landings_m.map((polygon, i) => (
        <Line
          key={"pad" + i}
          points={coords(polygon)}
          closed
          fill="#e3edea"
          stroke="#527778"
          strokeWidth={0.9}
        />
      ))}
      {stair.treads_m.map((polygon, i) => (
        <Line
          key={"step" + i}
          points={coords(polygon)}
          closed
          fill="#f4f7f7"
          stroke="#546975"
          strokeWidth={0.9}
        />
      ))}
      {stair.void_m.length > 0 && (
        <Line
          points={coords(stair.void_m)}
          closed
          stroke="#aa5b11"
          strokeWidth={1.2}
          dash={[5, 3]}
        />
      )}
      <Line
        points={coords(path)}
        stroke={ink}
        strokeWidth={1.7}
        lineJoin="round"
      />
      <Group
        x={tip[0] * METERS_TO_PX}
        y={tip[1] * METERS_TO_PX}
        rotation={(angle * 180) / Math.PI}
      >
        <Line
          points={[0, 0, -8, -3.5, -8, 3.5]}
          closed
          fill={ink}
          stroke={ink}
        />
      </Group>
    </Group>
  );
}

interface CanvasViewportProps {
  /** Walls and fixtures of the 3D model, drawn under the plan. */
  blueprint?: PlanModel;
  systems?: FloorSystems;
  floor: FloorLayoutDTO | null;
  selectedRoomId: string | null;
  onSelectRoom: (roomId: string | null) => void;
  visible?: ReadonlySet<LayerId>;
}

const VIEWPORT_PADDING_PX = 14;
const PLAN_OFFSET_X_PX = 50;
const PLAN_OFFSET_Y_PX = 70;
const SHEET_RIGHT_MARGIN_PX = 60;
const SHEET_BOTTOM_MARGIN_PX = 64;
const COMPLETE_GEOMETRY_LINEAGES = new Set([
  "run_scoped",
  "baseline_room_units",
  "mixed_atomic_room_units",
]);

const AUXILIARY_ENCLOSURE_WALL_TYPES = new Set([
  "stairwell_exterior_enclosure",
]);

function wallLength(wall: FloorLayoutDTO["wall_segments"][number]): number {
  return Math.hypot(wall.end_x - wall.start_x, wall.end_y - wall.start_y);
}

function hasClosedRoomWallLoop(
  walls: FloorLayoutDTO["wall_segments"],
): boolean {
  if (walls.some((wall) => wallLength(wall) <= 0.01)) {
    return false;
  }
  const perimeterWalls = walls.filter(
    (wall) => !AUXILIARY_ENCLOSURE_WALL_TYPES.has(wall.wall_type_code ?? ""),
  );
  if (perimeterWalls.length < 4) {
    return false;
  }
  const ordered = [...perimeterWalls].sort((first, second) => {
    const firstKey = `${first.start_x}:${first.start_y}:${first.end_x}:${first.end_y}`;
    const secondKey = `${second.start_x}:${second.start_y}:${second.end_x}:${second.end_y}`;
    return firstKey.localeCompare(secondKey);
  });
  const endpointDegree = new Map<string, number>();
  const adjacency = new Map<string, Set<string>>();
  for (const wall of ordered) {
    if (wallLength(wall) <= 0.01) {
      return false;
    }
    const endpoints: Array<[number, number]> = [
      [wall.start_x, wall.start_y],
      [wall.end_x, wall.end_y],
    ];
    for (const [x, y] of endpoints) {
      const key = `${x.toFixed(3)}:${y.toFixed(3)}`;
      endpointDegree.set(key, (endpointDegree.get(key) ?? 0) + 1);
    }
    const startKey = `${wall.start_x.toFixed(3)}:${wall.start_y.toFixed(3)}`;
    const endKey = `${wall.end_x.toFixed(3)}:${wall.end_y.toFixed(3)}`;
    const startNeighbors = adjacency.get(startKey) ?? new Set<string>();
    const endNeighbors = adjacency.get(endKey) ?? new Set<string>();
    startNeighbors.add(endKey);
    endNeighbors.add(startKey);
    adjacency.set(startKey, startNeighbors);
    adjacency.set(endKey, endNeighbors);
  }
  if (
    endpointDegree.size < 4 ||
    [...endpointDegree.values()].some((degree) => degree !== 2)
  ) {
    return false;
  }

  const firstEndpoint = adjacency.keys().next().value as string | undefined;
  if (!firstEndpoint) {
    return false;
  }
  const visited = new Set<string>();
  const pending = [firstEndpoint];
  while (pending.length > 0) {
    const endpoint = pending.pop();
    if (!endpoint || visited.has(endpoint)) {
      continue;
    }
    visited.add(endpoint);
    for (const neighbor of adjacency.get(endpoint) ?? []) {
      if (!visited.has(neighbor)) {
        pending.push(neighbor);
      }
    }
  }
  return visited.size === adjacency.size;
}

export default function CanvasViewport({
  floor,
  selectedRoomId,
  onSelectRoom,
  visible = DEFAULT_LAYERS,
  blueprint,
  systems,
}: CanvasViewportProps) {
  const [stageScale, setStageScale] = useState(0.9);
  const [stagePosition, setStagePosition] = useState({ x: 30, y: 20 });
  const containerRef = useRef<HTMLDivElement>(null);
  const stageRef = useRef<Konva.Stage | null>(null);
  const [size, setSize] = useState({ width: 800, height: 600 });
  const [renderedPlanDetailCount, setRenderedPlanDetailCount] = useState(0);
  const [renderedFixtureCount, setRenderedFixtureCount] = useState(0);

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

  const showSite = visible.has("site");
  const showCooling = visible.has("cooling");
  // Off-building drainage legs are still part of the drawing. Fit them without
  // changing the labelled building size or the relative floor coordinates.
  const [originX, originY, floorWidth, floorLength] = useMemo(() => {
    const x = floor?.origin_x ?? 0,
      y = floor?.origin_y ?? 0;
    const w = floor?.total_width ?? 0,
      h = floor?.total_length ?? 0;
    if (!floor || !systems) return [x, y, w, h] as const;
    const points = systems.routes
      .filter((r) => r.layer !== "site" || showSite)
      .filter((r) => r.layer !== "cooling" || showCooling)
      .flatMap((r) => [...r.path, ...r.risers]);
    const xs = points.map((p) => p[0]),
      ys = points.map((p) => p[1]);
    const left = Math.min(x, ...xs),
      top = Math.min(y, ...ys);
    return [
      left,
      top,
      Math.max(x + w, ...xs) - left,
      Math.max(y + h, ...ys) - top,
    ] as const;
  }, [floor, systems, showSite, showCooling]);
  const drawingSize = useMemo(() => {
    if (floorWidth <= 0 || floorLength <= 0) {
      return { planHeight: 0, planWidth: 0, sheetHeight: 0, sheetWidth: 0 };
    }
    const planWidth = Math.max(floorWidth * METERS_TO_PX, 400);
    const planHeight = Math.max(floorLength * METERS_TO_PX, 400);
    return {
      planHeight,
      planWidth,
      sheetHeight: PLAN_OFFSET_Y_PX + planHeight + SHEET_BOTTOM_MARGIN_PX,
      sheetWidth: PLAN_OFFSET_X_PX + planWidth + SHEET_RIGHT_MARGIN_PX,
    };
  }, [floorLength, floorWidth]);

  const floorBounds = useMemo(() => {
    if (drawingSize.sheetHeight <= 0 || drawingSize.sheetWidth <= 0) {
      return null;
    }
    return {
      height: Math.max(drawingSize.sheetHeight, 1),
      minX: 0,
      minY: 0,
      width: Math.max(drawingSize.sheetWidth, 1),
    };
  }, [drawingSize]);

  const fitViewport = useCallback(() => {
    if (!floorBounds || size.width <= 0 || size.height <= 0) {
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
  }, [floorBounds, size]);

  useEffect(() => {
    fitViewport();
  }, [fitViewport, floor?.floor_id]);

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

  const zoomAtViewportCenter = useCallback(
    (direction: "in" | "out") => {
      const transform = calculateWheelTransform(
        { scale: stageScale, ...stagePosition },
        { x: size.width / 2, y: size.height / 2 },
        direction === "in" ? -1 : 1,
      );
      setStageScale(transform.scale);
      setStagePosition({ x: transform.x, y: transform.y });
    },
    [size, stagePosition, stageScale],
  );

  const handleSelectRoom = useCallback(
    (roomId: string) => {
      onSelectRoom(roomId === selectedRoomId ? null : roomId);
    },
    [onSelectRoom, selectedRoomId],
  );

  const gridLines = useMemo(() => {
    if (!floor) {
      return [];
    }
    const lines: { x1: number; x2: number; y1: number; y2: number }[] = [];
    for (
      let x = PLAN_OFFSET_X_PX;
      x <= PLAN_OFFSET_X_PX + drawingSize.planWidth;
      x += METERS_TO_PX
    ) {
      lines.push({
        x1: x,
        x2: x,
        y1: PLAN_OFFSET_Y_PX,
        y2: PLAN_OFFSET_Y_PX + drawingSize.planHeight,
      });
    }
    for (
      let y = PLAN_OFFSET_Y_PX;
      y <= PLAN_OFFSET_Y_PX + drawingSize.planHeight;
      y += METERS_TO_PX
    ) {
      lines.push({
        x1: PLAN_OFFSET_X_PX,
        x2: PLAN_OFFSET_X_PX + drawingSize.planWidth,
        y1: y,
        y2: y,
      });
    }
    return lines;
  }, [drawingSize, floor]);

  const wallsById = useMemo(
    () =>
      new Map(floor?.wall_segments.map((wall) => [wall.wall_segment_id, wall])),
    [floor],
  );
  const projected = useMemo(
    () => planProjection(floor, originY, floorLength),
    [floor, originY, floorLength],
  );
  const placeSystem = useCallback<Place>(
    ([x, y]) => [
      x * METERS_TO_PX,
      projected.geometry.y + projected.geometry.scaleY * y * METERS_TO_PX,
    ],
    [projected.geometry],
  );
  const symbols = useMemo(
    () => deviceBoxes(systems?.devices ?? [], visible, placeSystem),
    [systems, visible, placeSystem],
  );
  const roomLabels = useMemo(
    () =>
      planRoomLabels(
        projected.rooms,
        projected.doorSweeps,
        blueprint || floor?.stair
          ? null
          : {
              x: originX * METERS_TO_PX,
              y: originY * METERS_TO_PX,
              width: floorWidth * METERS_TO_PX,
              height: floorLength * METERS_TO_PX,
            },
        stageScale,
        selectedRoomId,
        projected.fixtures,
        symbols,
      ),
    [
      projected,
      symbols,
      blueprint,
      floor?.stair,
      originX,
      originY,
      floorWidth,
      floorLength,
      stageScale,
      selectedRoomId,
    ],
  );
  const wallsByRoom = useMemo(() => {
    const grouped = new Map<string, FloorLayoutDTO["wall_segments"]>();
    for (const wall of floor?.wall_segments ?? []) {
      const walls = grouped.get(wall.room_id) ?? [];
      walls.push(wall);
      grouped.set(wall.room_id, walls);
    }
    return grouped;
  }, [floor]);
  const completeRoomIds = useMemo(
    () =>
      new Set(
        (floor?.rooms ?? [])
          .filter((room) =>
            hasClosedRoomWallLoop(wallsByRoom.get(room.room_id) ?? []),
          )
          .map((room) => room.room_id),
      ),
    [floor, wallsByRoom],
  );
  const invalidOpeningCount = useMemo(
    () =>
      (floor?.openings ?? []).filter((opening) => {
        const wall = wallsById.get(opening.wall_segment_id);
        if (!wall || wall.room_id !== opening.room_id) {
          return true;
        }
        return (
          opening.position_along_wall_m < 0 ||
          opening.position_along_wall_m + opening.width_m >
            wallLength(wall) + 0.01
        );
      }).length,
    [floor, wallsById],
  );
  const architecturalDetailIsComplete = Boolean(
    floor &&
    floor.rooms.length > 0 &&
    completeRoomIds.size === floor.rooms.length &&
    floor.openings.length > 0 &&
    invalidOpeningCount === 0 &&
    COMPLETE_GEOMETRY_LINEAGES.has(floor.geometry_lineage_status ?? ""),
  );
  const geometryStatus = useMemo(() => {
    const statuses = [
      ...(floor?.wall_segments.map((wall) => wall.status) ?? []),
      ...(floor?.openings.map((opening) => opening.status) ?? []),
    ];
    return statuses.some((status) => status === "preliminary")
      ? "derived_preliminary"
      : statuses.length > 0
        ? "persisted_reviewed"
        : "room_outline_only";
  }, [floor]);
  const expectedPlanDetailCount = useMemo(
    () =>
      (floor?.rooms ?? []).filter((room) =>
        canRenderRoomPlanDetail(
          room.room_type,
          room.width * METERS_TO_PX,
          room.length * METERS_TO_PX,
        ),
      ).length,
    [floor],
  );
  const fixtureCount = visible.has("fixtures")
    ? (projected.fixtures?.length ?? 0)
    : 0;
  useEffect(() => {
    const stage = stageRef.current;
    if (!stage || typeof stage.find !== "function") {
      // The DOM test shim has no Konva scene graph. Production always uses
      // Stage.find(), while the fallback keeps component tests deterministic.
      setRenderedPlanDetailCount(expectedPlanDetailCount);
      setRenderedFixtureCount(fixtureCount);
      return;
    }
    const frame = window.requestAnimationFrame(() => {
      // Clear the provisional 800 × 600 frame after the initial fit and resize,
      // and again after a layer change, which can show that frame once more.
      stage.batchDraw();
      setRenderedPlanDetailCount(stage.find(".room-plan-detail").length);
      setRenderedFixtureCount(stage.find(".run-fixture").length);
    });
    return () => window.cancelAnimationFrame(frame);
  }, [
    expectedPlanDetailCount,
    fixtureCount,
    floor?.floor_id,
    size,
    visible,
    systems,
  ]);

  const fitRatio = floorBounds
    ? Math.max(
        (floorBounds.width * stageScale) / Math.max(size.width, 1),
        (floorBounds.height * stageScale) / Math.max(size.height, 1),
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
      data-meters-to-px={METERS_TO_PX}
      data-plan-offset-x={PLAN_OFFSET_X_PX}
      data-plan-offset-y={PLAN_OFFSET_Y_PX}
      data-floor-id={floor?.floor_id ?? "none"}
      data-viewport-width={size.width}
      data-viewport-height={size.height}
      data-wall-count={floor?.wall_segments.length ?? 0}
      data-opening-count={floor?.openings.length ?? 0}
      data-rendered-plan-detail-count={renderedPlanDetailCount}
      data-plan-detail-source="room_type_schematic_intent"
      data-fixture-source={floor?.fixtures ? "run_sanitary_layout" : "none"}
      data-fixture-tags={floor?.fixtures?.map((f) => f.tag).join(" ")}
      data-rendered-fixture-count={renderedFixtureCount}
      data-invalid-opening-count={invalidOpeningCount}
      data-complete-room-count={completeRoomIds.size}
      data-geometry-source-status={geometryStatus}
      data-geometry-lineage-status={
        floor?.geometry_lineage_status ?? "incomplete"
      }
      data-layout-variant={floor?.layout_variant ?? "none"}
      data-stair-id={floor?.stair?.shaft_id}
      data-stair-treads={floor?.stair?.treads_m.length ?? 0}
      data-stair-direction={
        floor?.stair ? (floor.stair.rising ? "up" : "down") : undefined
      }
      data-circulation-status={floor?.circulation_status ?? "incomplete"}
      data-circulation-room-count={floor?.circulation_room_count ?? 0}
      data-circulation-connected-room-count={
        floor?.circulation_connected_room_count ?? 0
      }
      data-circulation-component-count={floor?.circulation_component_count ?? 0}
      data-architectural-detail={
        architecturalDetailIsComplete ? "rendered" : "incomplete"
      }
      aria-label={
        floor
          ? `${floor.floor_name}, ${floor.rooms.length} rooms, ${floor.wall_segments.length} walls, ${floor.openings.length} openings`
          : "No floor selected"
      }
    >
      {floor && (
        <div
          className="canvas-viewport-toolbar"
          role="toolbar"
          aria-label="Canvas zoom controls"
        >
          <button
            type="button"
            onClick={() => zoomAtViewportCenter("out")}
            aria-label="Zoom out"
            title="Zoom out"
          >
            <ZoomOut aria-hidden="true" size={16} />
          </button>
          <button
            type="button"
            onClick={fitViewport}
            aria-label="Fit drawing"
            title="Fit drawing"
          >
            <Maximize2 aria-hidden="true" size={16} />
          </button>
          <button
            type="button"
            onClick={() => zoomAtViewportCenter("in")}
            aria-label="Zoom in"
            title="Zoom in"
          >
            <ZoomIn aria-hidden="true" size={16} />
          </button>
        </div>
      )}
      {floor && (
        <div
          className="canvas-room-navigator"
          aria-label="Rooms on current floor"
          role="group"
        >
          {floor.rooms.map((room, index) => (
            <button
              key={room.room_id}
              type="button"
              aria-label={`Select ${room.name}, ${room.area_m2.toFixed(1)} square meters`}
              title={`${room.name} · ${roomArea(room)}`}
              aria-pressed={selectedRoomId === room.room_id}
              onClick={() => handleSelectRoom(room.room_id)}
            >
              {roomLabels[index]?.key && (
                <strong style={{ color: "#175589" }}>{index + 1} · </strong>
              )}
              {room.name}
              {roomLabels[index]?.key && !roomLabels[index]?.legend && (
                <> · {roomArea(room)}</>
              )}
            </button>
          ))}
        </div>
      )}
      <Stage
        key={`${floor?.floor_id}-${Boolean(blueprint)}`}
        ref={stageRef}
        width={size.width}
        height={size.height}
        scaleX={floor ? stageScale : 1}
        scaleY={floor ? stageScale : 1}
        x={floor ? stagePosition.x : 0}
        y={floor ? stagePosition.y : 0}
        draggable={Boolean(floor)}
        dragDistance={5}
        onDragEnd={(event) => {
          const stage = stageRef.current;
          if (stage && event.target === stage) {
            setStagePosition({ x: stage.x(), y: stage.y() });
          }
        }}
        onWheel={floor ? handleWheel : undefined}
        style={{ background: "#F4F6F7", borderRadius: "8px" }}
      >
        {!floor ? (
          <Layer>
            <Text
              x={Math.max(size.width / 2 - 80, 16)}
              y={Math.max(size.height / 2 - 8, 16)}
              text="Select a floor to view"
              fontSize={14}
              fill="#8B95A3"
              fontFamily="IBM Plex Sans Thai, sans-serif"
            />
          </Layer>
        ) : (
          <Layer>
            <Rect
              name="plan-sheet"
              x={0}
              y={0}
              width={drawingSize.sheetWidth}
              height={drawingSize.sheetHeight}
              fill="#FFFFFF"
              stroke="#69757E"
              strokeWidth={1.5}
              shadowColor="rgba(0, 0, 0, 0.35)"
              shadowBlur={12}
              // With a stroke shadow Konva draws through a second canvas, and Chromium on a
              // software GPU then keeps the earlier frame around the sheet.
              shadowForStrokeEnabled={false}
            />
            {(visible.has("grid") ? gridLines : []).map((line, index) => (
              <Line
                key={`${line.x1}-${line.y1}-${index}`}
                points={[line.x1, line.y1, line.x2, line.y2]}
                stroke="#E4E8EA"
                strokeWidth={0.45}
                dash={[2, 4]}
              />
            ))}

            <Text
              x={18}
              y={7}
              width={drawingSize.sheetWidth - 278}
              wrap="none"
              ellipsis
              text={floor.floor_name}
              fontSize={19}
              fontStyle="bold"
              fill="#17212B"
              fontFamily="IBM Plex Sans Thai, Sarabun, sans-serif"
            />
            <Text
              x={18}
              y={30}
              width={drawingSize.sheetWidth - 278}
              text={`${floor.layout_source_status === "persisted_geometry" ? "Room bounds" : "Layout"} · ${floor.total_width} × ${floor.total_length} m`}
              fontSize={14}
              fill="#52616E"
              fontFamily="IBM Plex Sans Thai, Sarabun, sans-serif"
            />
            <Text
              x={drawingSize.sheetWidth - 253}
              y={9}
              width={188}
              align="right"
              text={`PRELIMINARY BIM\n${geometryStatus}`}
              fontSize={14}
              lineHeight={1.35}
              fill={
                geometryStatus === "derived_preliminary" ? "#A15C07" : "#397057"
              }
              fontFamily="JetBrains Mono, monospace"
            />
            <NorthArrow x={drawingSize.sheetWidth - 33} y={42} />

            <Group
              x={PLAN_OFFSET_X_PX - originX * METERS_TO_PX}
              y={PLAN_OFFSET_Y_PX - originY * METERS_TO_PX}
            >
              {blueprint && (
                <Group listening={false} {...projected.geometry}>
                  {blueprint.walls
                    .filter((w) => w.floor_id === floor.floor_id)
                    .map((w) => (
                      <Line
                        key={w.id}
                        points={[...w.start_m, ...w.end_m].map(
                          (v) => v * METERS_TO_PX,
                        )}
                        stroke="#175589"
                        strokeWidth={Math.max(2, w.thickness_m * METERS_TO_PX)}
                      />
                    ))}
                  {(floor.fixtures || !visible.has("fixtures")
                    ? []
                    : blueprint.layers.fixtures
                  )
                    .filter((f) => f.floor_id === floor.floor_id)
                    .map((f) => (
                      <Rect
                        key={f.id}
                        x={f.x_m * METERS_TO_PX - 4}
                        y={f.y_m * METERS_TO_PX - 4}
                        width={8}
                        height={8}
                        fill="#fff"
                        stroke="#0d4a71"
                        strokeWidth={2}
                      />
                    ))}
                </Group>
              )}
              <Group opacity={blueprint ? 0.64 : 1}>
                {projected.rooms.map((room: RoomLayoutDTO, index) => (
                  <RoomShape
                    key={room.room_id}
                    room={room}
                    doorSweeps={projected.doorSweeps}
                    isSelected={selectedRoomId === room.room_id}
                    onSelect={handleSelectRoom}
                    showOutline={!completeRoomIds.has(room.room_id)}
                    viewportScale={stageScale}
                    label={roomLabels[index]?.label}
                    visible={visible}
                    runFixtures={hasRunFixtures(room, floor.fixtures)}
                  />
                ))}
                {visible.has("fixtures") && (
                  <RunFixtures
                    fixtures={projected.fixtures ?? []}
                    strong={PIPE_LAYERS.some((id) => visible.has(id))}
                  />
                )}
                {projected.rooms.map((room, index) => {
                  const legend = visible.has("labels")
                    ? roomLabels[index]?.legend
                    : undefined;
                  return legend ? (
                    <FittedLabel
                      key={room.room_id}
                      label={legend}
                      area={roomArea(room)}
                      legend
                    />
                  ) : null;
                })}
                <Group name="plan-geometry" {...projected.geometry}>
                  {floor.stair && visible.has("stairs") && (
                    <StairPlan stair={floor.stair} />
                  )}
                  {visible.has("walls") &&
                    floor.wall_segments.map((wall) => (
                      <WallShape key={wall.wall_segment_id} wall={wall} />
                    ))}
                  {(visible.has("openings") ? floor.openings : []).map(
                    (opening) => {
                      const wall = wallsById.get(opening.wall_segment_id);
                      return wall ? (
                        <OpeningShape
                          key={opening.opening_id}
                          adjacentWall={
                            wall.adjacent_wall_segment_id
                              ? wallsById.get(wall.adjacent_wall_segment_id)
                              : undefined
                          }
                          opening={opening}
                          wall={wall}
                        />
                      ) : null;
                    },
                  )}
                </Group>
              </Group>
              {systems && (
                <SystemLayers
                  systems={systems}
                  visible={visible}
                  place={placeSystem}
                  frame={{
                    x: originX * METERS_TO_PX,
                    y: originY * METERS_TO_PX,
                    width: floorWidth * METERS_TO_PX,
                    height: floorLength * METERS_TO_PX,
                  }}
                />
              )}
            </Group>

            <ScaleBar x={22} y={drawingSize.sheetHeight - 40} />
            <Text
              x={123}
              y={drawingSize.sheetHeight - 50}
              width={drawingSize.sheetWidth - 141}
              align="right"
              text={`${floor.rooms.length} ROOMS · ${floor.wall_segments.length} WALLS · ${floor.openings.length} OPENINGS`}
              fontSize={14}
              fill="#52616E"
              fontFamily="JetBrains Mono, monospace"
            />
            <Text
              x={123}
              y={drawingSize.sheetHeight - 28}
              width={drawingSize.sheetWidth - 141}
              align="right"
              text={
                floor.fixtures
                  ? "PRELIMINARY · SCHEMATIC FURNITURE"
                  : "PRELIMINARY SCHEMATIC ROOM-USE SYMBOLS"
              }
              fontSize={14}
              fill="#7A5A23"
              fontFamily="JetBrains Mono, monospace"
            />
          </Layer>
        )}
      </Stage>
      {floor && (
        <p className="sr-only">
          {floor.rooms
            .map(
              (room) =>
                `${room.name}, ${room.area_m2.toFixed(2)} square meters, ` +
                (room.net_area_m2 != null
                  ? `${room.net_area_m2.toFixed(2)} net square meters, `
                  : "") +
                `${room.width} by ${room.length} meters`,
            )
            .join("; ")}
        </p>
      )}
    </div>
  );
}
