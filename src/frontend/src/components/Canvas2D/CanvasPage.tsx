import { lazy, Suspense, useCallback, useState } from "react";
import { Box, Layers } from "lucide-react";
import { fetchScene } from "../Viewer3D/scene";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Link,
  useLocation,
  useNavigate,
  useSearchParams,
} from "react-router-dom";

import {
  canvasDataKey,
  currentRunKey,
  scheduleKey,
} from "../../services/projectQueryKeys";
import { fetchCanvasData } from "../../services/scaffoldApi";
import type { ReturnState } from "../AuthPage/AuthPage";
import { LAYER_GROUPS } from "./planLayers";
import { readableReference, revisionText } from "../revisionLabels";
import CanvasViewport from "./CanvasViewport";
import FixtureList from "./FixtureList";
import FloorTabBar from "./FloorTabBar";
import LayerMenu from "./LayerMenu";
import PropertyPanel from "./PropertyPanel";
import LayoutDraftLinks from "./LayoutDraftLinks";
import LayoutGateNotice from "./LayoutGateNotice";
import RoomSwapPanel from "./RoomSwapPanel";
import { useCurrentRun } from "./useCurrentRun";
import { usePlanLayers } from "./usePlanLayers";
import type { CanvasDataDTO, FloorLayoutDTO, RoomLayoutDTO } from "./types";

const Viewer = lazy(() => import("../Viewer3D/Viewer"));

export default function CanvasPage({ projectId }: { projectId: string }) {
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const location = useLocation();
  const previousRun: unknown = location.state?.previousRun;
  const [chosenFloor, setActiveFloorIndex] = useState<number>();
  const [selectedRoomId, setSelectedRoomId] = useState<string | null>(null);

  const activeProjectId = projectId;
  const requestedRunId = searchParams.get("run_id") ?? undefined;
  const selection = (location.state as ReturnState)?.planSelection;
  const resume =
    selection?.project === projectId && selection.run === requestedRunId
      ? selection
      : undefined;

  const canvasQuery = useQuery({
    enabled: Boolean(activeProjectId),
    queryFn: ({ signal }) =>
      activeProjectId
        ? fetchCanvasData(activeProjectId, requestedRunId, signal)
        : null,
    queryKey: [...canvasDataKey(activeProjectId), requestedRunId],
    // This address means "the main design", and another tab may have replaced it.
    ...(requestedRunId ? {} : { staleTime: 0 }),
  });

  const mismatch =
    canvasQuery.data &&
    (canvasQuery.data.project_id !== projectId ||
      (requestedRunId && requestedRunId !== canvasQuery.data.run_id));
  const canvasData: CanvasDataDTO | null = mismatch
    ? null
    : (canvasQuery.data ?? null);
  const [show3d, setShow3d] = useState(false);
  const run = canvasData?.run_id;
  // Never read another run than the one that the address names.
  const openRun =
    run && (!requestedRunId || requestedRunId === run) ? run : undefined;
  const bim = useQuery({
    enabled: Boolean(show3d && openRun),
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
  const activeFloorIndex =
    chosenFloor ??
    (resume && !geometryIncomplete
      ? Math.max(
          0,
          floors.findIndex((floor) => floor.floor_id === resume.floor),
        )
      : 0);
  const activeFloor: FloorLayoutDTO | null = geometryIncomplete
    ? null
    : (floors[activeFloorIndex] ?? null);
  const swappable =
    activeFloor?.rooms[0]?.source_spec_id &&
    activeFloor.rooms.filter((room) => room.room_code).length > 1;
  // Neither the address nor a cached plan proves that this run is still current.
  const currentRun = useCurrentRun(projectId, swappable ? openRun : undefined);
  const plan = usePlanLayers(
    projectId,
    openRun,
    activeFloor?.floor_id,
    resume && Array.isArray(resume.layers)
      ? LAYER_GROUPS.flatMap((group) =>
          group.layers.map((row) => row.id),
        ).filter((id) => resume.layers.includes(id))
      : undefined,
  );
  function signInForPlan() {
    if (!openRun || !activeFloor) return;
    const params = new URLSearchParams(searchParams);
    params.set("run_id", openRun);
    const state: ReturnState = {
      returnTo: `/projects/${encodeURIComponent(projectId)}/canvas?${params}${location.hash}`,
      planSelection: {
        project: projectId,
        run: openRun,
        floor: activeFloor.floor_id,
        layers: [...plan.visible],
      },
    };
    navigate("/login", { replace: true, state });
  }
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

  if (mismatch || (requestedRunId && canvasQuery.isError)) {
    return <p role="alert">{revisionText.invalidRun}</p>;
  }
  if (canvasQuery.isError && canvasData) {
    // The plan in the cache may be an earlier version, so do not offer it as the main design.
    return (
      <p role="alert">
        {revisionText.staleMain}{" "}
        <button type="button" onClick={() => void canvasQuery.refetch()}>
          {revisionText.retry}
        </button>
      </p>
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
        {openRun && (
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
              aria-pressed={plan.blueprintOn}
              className={
                plan.blueprintOn ? "catalog-item active" : "catalog-item"
              }
              onClick={plan.toggleBlueprint}
            >
              <Layers size={16} /> พิมพ์เขียวซ้อนผัง
            </button>
            {show3d && bim.isFetching && <p role="status">กำลังโหลดแบบ…</p>}
            {show3d && bim.isError && (
              <p role="alert">
                เปิดแบบไม่ได้{" "}
                <button onClick={() => void bim.refetch()}>ลองอีกครั้ง</button>
              </p>
            )}
            {plan.missingLevels !== undefined && (
              <small>
                ผัง XY · ขาดระดับท่อ {plan.missingLevels} จุดทั้งโครงการ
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
        {activeFloor && (
          <LayerMenu
            floor={activeFloor}
            visible={plan.visible}
            onChange={plan.changeLayers}
            systems={plan.systems}
            loading={plan.loading}
            error={plan.error}
            onSignIn={plan.needsLogin ? signInForPlan : undefined}
            onRetry={plan.retry}
          />
        )}
        {activeFloor && plan.visible.has("fixtures") && (
          <details>
            <summary>รหัสสุขภัณฑ์บนผัง</summary>
            <FixtureList floor={activeFloor} />
          </details>
        )}

        {activeFloor?.rooms[0]?.source_spec_id && (
          <LayoutGateNotice
            projectId={activeProjectId}
            specId={activeFloor.rooms[0].source_spec_id}
            runId={openRun}
          />
        )}
        {openRun && activeFloor && (
          <RoomSwapPanel
            key={`${openRun}:${activeFloor.floor_id}`}
            projectId={activeProjectId}
            runId={openRun}
            rooms={activeFloor.rooms}
            current={canvasData.is_latest !== false && currentRun.isCurrent}
            check={currentRun.check}
            onRecheck={currentRun.recheck}
            onOpenCurrent={() => {
              // The link leads to this same address, so the router would load nothing.
              if (!requestedRunId) void canvasQuery.refetch();
            }}
            onCommitted={(next) => {
              setSelectedRoomId(null);
              // Every page cached before the swap still names the old run.
              for (const queryKey of [
                canvasDataKey(activeProjectId),
                scheduleKey(activeProjectId),
                currentRunKey(activeProjectId),
              ])
                void queryClient.invalidateQueries({
                  queryKey,
                  refetchType: "none",
                });
              setSearchParams(
                { run_id: next },
                { state: { previousRun: run } },
              );
            }}
          />
        )}
        {typeof previousRun === "string" &&
          previousRun &&
          previousRun !== run && (
            <Link to={`?run_id=${encodeURIComponent(previousRun)}`}>
              เปิดผังก่อนสลับ
            </Link>
          )}
        <LayoutDraftLinks
          projectId={activeProjectId}
          page="canvas"
          openRunId={requestedRunId}
          openSpecId={activeFloor?.rooms[0]?.source_spec_id}
        />

        <div className="canvas-tool-section">
          <h2>Project</h2>
          <p title={canvasData.project_name}>
            {readableReference(canvasData.project_name)}
          </p>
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
              blueprint={plan.blueprint}
              systems={plan.systems}
              floor={activeFloor}
              selectedRoomId={selectedRoomId}
              onSelectRoom={handleSelectRoom}
              visible={plan.visible}
            />
          </div>
        </div>
      </section>

      <PropertyPanel selectedRoom={selectedRoom} floor={activeFloor} />
    </div>
  );
}
