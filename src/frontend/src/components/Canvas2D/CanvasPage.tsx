import { lazy, Suspense, useCallback, useState } from "react";
import { Box, Layers } from "lucide-react";
import { fetchScene } from "../Viewer3D/scene";
import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";

import { fetchCanvasData } from "../../services/scaffoldApi";
import CanvasViewport from "./CanvasViewport";
import DisciplineFilterControl from "./DisciplineFilter";
import FixtureList from "./FixtureList";
import FloorTabBar from "./FloorTabBar";
import PropertyPanel from "./PropertyPanel";
import LayoutDraftLinks from "./LayoutDraftLinks";
import LayoutGateNotice from "./LayoutGateNotice";
import RoomSwapPanel from "./RoomSwapPanel";
import type {
  CanvasDataDTO,
  DisciplineFilter,
  PlanDetail,
  FloorLayoutDTO,
  RoomLayoutDTO,
} from "./types";

const Viewer = lazy(() => import("../Viewer3D/Viewer"));

const PLAN_DETAILS: [PlanDetail, string][] = [
  ["grid", "เส้นตาราง"],
  ["labels", "ชื่อห้องและพื้นที่"],
  ["dimensions", "ระยะของห้องที่เลือก"],
  ["furniture", "เฟอร์นิเจอร์แนะนำ"],
];

export default function CanvasPage({ projectId }: { projectId: string }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const [previousRun, setPreviousRun] = useState<string | null>(null);
  const [activeFloorIndex, setActiveFloorIndex] = useState(0);
  const [selectedRoomId, setSelectedRoomId] = useState<string | null>(null);
  const [disciplineFilter, setDisciplineFilter] =
    useState<DisciplineFilter>("all");
  const [hidden, setHidden] = useState<ReadonlySet<PlanDetail>>(new Set());

  const activeProjectId = projectId;
  const requestedRunId = searchParams.get("run_id") ?? undefined;

  const canvasQuery = useQuery({
    enabled: Boolean(activeProjectId),
    queryFn: ({ signal }) =>
      activeProjectId
        ? fetchCanvasData(activeProjectId, requestedRunId, signal)
        : null,
    queryKey: ["canvas-data", activeProjectId, requestedRunId],
  });

  const canvasData: CanvasDataDTO | null = canvasQuery.data ?? null;
  const [show3d, setShow3d] = useState(false);
  const [blueprint, setBlueprint] = useState(false);
  const run = canvasData?.run_id;
  const bim = useQuery({
    enabled: Boolean(
      (show3d || blueprint) &&
      run &&
      (!requestedRunId || requestedRunId === run),
    ),
    queryKey: ["bim-scene", projectId, run],
    queryFn: ({ signal }) => fetchScene(projectId, run!, signal),
    retry: false,
    staleTime: 0,
    refetchOnWindowFocus: false,
    gcTime: 0,
  });
  const floors: FloorLayoutDTO[] = canvasData?.floors ?? [];
  const geometryIncomplete =
    !Array.isArray(floors) ||
    floors.some(
      (floor) =>
        !Array.isArray(floor?.rooms) ||
        !Array.isArray(floor?.wall_segments) ||
        !Array.isArray(floor?.openings),
    );
  const activeFloor: FloorLayoutDTO | null = geometryIncomplete
    ? null
    : (floors[activeFloorIndex] ?? null);
  const selectedRoom: RoomLayoutDTO | null =
    activeFloor?.rooms.find((room) => room.room_id === selectedRoomId) ?? null;

  const handleSelectFloor = useCallback((index: number) => {
    setActiveFloorIndex(index);
    setSelectedRoomId(null);
  }, []);

  const handleSelectRoom = useCallback((roomId: string | null) => {
    setSelectedRoomId(roomId);
  }, []);

  if (!activeProjectId) {
    return (
      <section
        className="canvas-empty-state"
        aria-label="No project for canvas"
      >
        <div className="brand-mark">SC</div>
        <p className="eyebrow">Canvas 2D</p>
        <h2>No project is selected</h2>
        <p>Open or create a project before loading the BIM canvas.</p>
        <Link to="/brief">Start from Brief Mode</Link>
      </section>
    );
  }

  if (geometryIncomplete) {
    return (
      <section
        className="canvas-empty-state"
        data-testid="canvas-incomplete-geometry"
        role="alert"
      >
        <h2>ข้อมูลแปลนไม่ครบ</h2>
        <p>
          ไม่พบรายการห้อง ผนัง หรือช่องเปิดของบางชั้น กรุณาโหลดข้อมูลอีกครั้ง
        </p>
        <button type="button" onClick={() => void canvasQuery.refetch()}>
          โหลดแปลนอีกครั้ง
        </button>
      </section>
    );
  }

  if (canvasQuery.isError || !canvasData || floors.length === 0) {
    return (
      <section
        className="canvas-empty-state"
        aria-label="Canvas needs brief data"
      >
        <div className="brand-mark">SC</div>
        <p className="eyebrow">Canvas 2D</p>
        <h2>Canvas is waiting for a generated model</h2>
        <p>
          Finish the brief and generate the initial BIM model for this project.
          The canvas will render rooms, floors, dimensions, and object
          properties.
        </p>
        <Link to={`/projects/${activeProjectId}/brief`}>
          Return to Brief Mode
        </Link>
      </section>
    );
  }

  return (
    <div
      className="canvas-grid-layout"
      data-testid="canvas-workbench"
      data-layout-variant={activeFloor?.layout_variant}
      data-layout-source-status={activeFloor?.layout_source_status}
    >
      <section className="panel tool-panel" aria-label="Canvas tools">
        {run && (!requestedRunId || requestedRunId === run) && (
          <>
            <button
              type="button"
              aria-pressed={show3d}
              className={show3d ? "catalog-item active" : "catalog-item"}
              onClick={() => setShow3d(!show3d)}
            >
              <Box size={16} /> ตรวจแบบ 3 มิติ
            </button>
            <button
              type="button"
              aria-pressed={blueprint}
              className={blueprint ? "catalog-item active" : "catalog-item"}
              onClick={() => setBlueprint(!blueprint)}
            >
              <Layers size={16} /> พิมพ์เขียวซ้อนผัง
            </button>
            {(show3d || blueprint) && bim.isFetching && (
              <p role="status">กำลังโหลดแบบ…</p>
            )}
            {(show3d || blueprint) && bim.isError && (
              <p role="alert">
                เปิดแบบไม่ได้{" "}
                <button onClick={() => void bim.refetch()}>ลองอีกครั้ง</button>
              </p>
            )}
            {blueprint && bim.isSuccess && !bim.isFetching && (
              <small>
                ผัง XY · ขาดระดับท่อ {bim.data.layers.missing_z} จุดทั้งโครงการ
              </small>
            )}
            {show3d && bim.isSuccess && !bim.isFetching && (
              <Suspense fallback={<p role="status">กำลังเปิดภาพ…</p>}>
                <Viewer
                  key={run}
                  scene={bim.data}
                  onClose={() => setShow3d(false)}
                />
              </Suspense>
            )}
          </>
        )}
        <h2>หมวดงานบนผัง</h2>
        {(
          [
            { label: "ห้องและพื้นที่ (Room)", filter: "architecture" },
            { label: "ผนังและช่องเปิด (Wall/Door)", filter: "architecture" },
            { label: "สุขาภิบาล (Sanitary)", filter: "sanitary" },
            { label: "ไฟฟ้าและแสงสว่าง (Electrical)", filter: "electrical" },
            { label: "โครงสร้าง (Civil)", filter: "civil" },
            { label: "แสดงทั้งหมด (All)", filter: "all" },
          ] as const
        ).map((item) => (
          <button
            className={
              disciplineFilter === item.filter
                ? "catalog-item active"
                : "catalog-item"
            }
            type="button"
            key={item.label}
            aria-pressed={disciplineFilter === item.filter}
            onClick={() => setDisciplineFilter(item.filter)}
          >
            <span>{item.label}</span>
          </button>
        ))}

        <div className="canvas-tool-section">
          <h2>Discipline Layers</h2>
          <DisciplineFilterControl
            activeFilter={disciplineFilter}
            onFilterChange={setDisciplineFilter}
          />
        </div>
        {disciplineFilter === "sanitary" && activeFloor && (
          <FixtureList floor={activeFloor} />
        )}

        <fieldset className="canvas-tool-section">
          <legend>แสดงบนผัง</legend>
          {PLAN_DETAILS.map(([detail, label]) => (
            <label key={detail}>
              <input
                type="checkbox"
                checked={!hidden.has(detail)}
                onChange={() => {
                  const next = new Set(hidden);
                  if (!next.delete(detail)) next.add(detail);
                  setHidden(next);
                }}
              />{" "}
              {label}
            </label>
          ))}
        </fieldset>

        {activeFloor?.rooms[0]?.source_spec_id && (
          <LayoutGateNotice
            projectId={activeProjectId}
            specId={activeFloor.rooms[0].source_spec_id}
          />
        )}
        {run && (!requestedRunId || requestedRunId === run) && activeFloor && (
          <RoomSwapPanel
            key={`${run}:${activeFloor.floor_id}`}
            projectId={activeProjectId}
            runId={run}
            rooms={activeFloor.rooms}
            current={canvasData.is_latest !== false}
            onCommitted={(next) => {
              setPreviousRun(run);
              setSelectedRoomId(null);
              setSearchParams({ run_id: next });
            }}
          />
        )}
        {previousRun && previousRun !== run && (
          <Link to={`?run_id=${previousRun}`}>เปิดผังก่อนสลับ</Link>
        )}
        <LayoutDraftLinks
          projectId={activeProjectId}
          page="canvas"
          openRunId={requestedRunId}
        />

        <div className="canvas-tool-section">
          <h2>Project</h2>
          <p>{canvasData.project_name}</p>
          <small>Spec v{canvasData.spec_version}</small>
        </div>
      </section>

      <section className="panel canvas-panel" aria-label="2D model canvas">
        <FloorTabBar
          floors={floors}
          activeFloorIndex={activeFloorIndex}
          onSelectFloor={handleSelectFloor}
        />
        <div
          id="canvas-floor-panel"
          className="canvas-floor-panel"
          role="tabpanel"
          aria-labelledby={`canvas-floor-tab-${activeFloorIndex}`}
        >
          <div className="canvas-stage-frame">
            <CanvasViewport
              blueprint={
                blueprint && bim.isSuccess && !bim.isFetching
                  ? bim.data
                  : undefined
              }
              floor={activeFloor}
              selectedRoomId={selectedRoomId}
              onSelectRoom={handleSelectRoom}
              disciplineFilter={disciplineFilter}
              hidden={hidden}
            />
          </div>
        </div>
      </section>

      <PropertyPanel selectedRoom={selectedRoom} floor={activeFloor} />
    </div>
  );
}
