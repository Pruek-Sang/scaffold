import { useCallback, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type {
  CanvasDataDTO,
  FloorLayoutDTO,
  RoomLayoutDTO,
  DisciplineFilter,
} from "./types";
import {
  apiRequest,
  fetchCanvasData,
  type ProjectRead,
} from "../../services/scaffoldApi";
import CanvasViewport from "./CanvasViewport";
import FloorTabBar from "./FloorTabBar";
import DisciplineFilterControl from "./DisciplineFilter";
import PropertyPanel from "./PropertyPanel";

/**
 * CanvasPage — Page wrapper combining all canvas 2D components.
 *
 * Fetches canvas data from the API, manages floor tabs, discipline
 * layers, and room selection.
 */
export default function CanvasPage() {
  const [activeFloorIndex, setActiveFloorIndex] = useState(0);
  const [selectedRoomId, setSelectedRoomId] = useState<string | null>(null);
  const [disciplineFilter, setDisciplineFilter] =
    useState<DisciplineFilter>("all");

  // Fetch canvas data — first, get a project using scaffoldApi auth handling
  const projectsQuery = useQuery({
    queryFn: ({ signal }) =>
      apiRequest<{ items: ProjectRead[] }>("/api/v1/projects?limit=1", {
        signal,
      }),
    queryKey: ["projects", "minimal"],
  });

  const firstProject: ProjectRead | null =
    projectsQuery.data?.items?.[0] ?? null;

  const canvasQuery = useQuery({
    queryFn: ({ signal }) =>
      firstProject ? fetchCanvasData(firstProject.id, undefined, signal) : null,
    queryKey: ["canvas-data", firstProject?.id],
    enabled: Boolean(firstProject),
  });

  const canvasData: CanvasDataDTO | null = canvasQuery.data ?? null;
  const floors: FloorLayoutDTO[] = canvasData?.floors ?? [];
  const activeFloor: FloorLayoutDTO | null = floors[activeFloorIndex] ?? null;

  // Find selected room
  const selectedRoom: RoomLayoutDTO | null =
    activeFloor?.rooms.find((r) => r.room_id === selectedRoomId) ?? null;

  // Reset selection when floor changes
  const handleSelectFloor = useCallback((index: number) => {
    setActiveFloorIndex(index);
    setSelectedRoomId(null);
  }, []);

  const handleSelectRoom = useCallback((roomId: string | null) => {
    setSelectedRoomId(roomId);
  }, []);

  return (
    <div className="canvas-grid-layout">
      {/* Left toolbar */}
      <section className="panel tool-panel" aria-label="Canvas tools">
        <h2 style={{ fontSize: "13px", margin: 0 }}>Type Catalog</h2>
        {["Room", "Wall", "Door", "Window", "Sanitary", "Electrical"].map(
          (item) => (
            <button
              className="catalog-item"
              type="button"
              key={item}
              style={{
                display: "flex",
                alignItems: "center",
                gap: "8px",
                padding: "8px 10px",
                border: "1px solid var(--line, #2b313c)",
                borderRadius: "8px",
                background: "var(--panel-2, #151922)",
                color: "var(--text-soft, #c5ccd6)",
                cursor: "pointer",
                fontSize: "12px",
              }}
            >
              <span>{item}</span>
            </button>
          ),
        )}

        <div style={{ marginTop: "16px" }}>
          <h2
            style={{
              fontSize: "11px",
              margin: "0 0 8px 0",
              color: "var(--muted, #8b95a3)",
            }}
          >
            Discipline Layers
          </h2>
          <DisciplineFilterControl
            activeFilter={disciplineFilter}
            onFilterChange={setDisciplineFilter}
          />
        </div>

        <div style={{ marginTop: "16px" }}>
          <h2
            style={{
              fontSize: "11px",
              margin: "0 0 8px 0",
              color: "var(--muted, #8b95a3)",
            }}
          >
            Project
          </h2>
          <p
            style={{
              fontSize: "11px",
              color: "var(--text-soft, #c5ccd6)",
              margin: 0,
            }}
          >
            {canvasData?.project_name ?? "Loading..."}
          </p>
          <p
            style={{
              fontSize: "10px",
              color: "var(--muted, #8b95a3)",
              margin: "4px 0 0",
            }}
          >
            Spec v{canvasData?.spec_version ?? "-"}
          </p>
        </div>
      </section>

      {/* Main canvas area */}
      <section
        className="panel canvas-panel"
        aria-label="2D model canvas"
        style={{ padding: "10px" }}
      >
        {/* Floor tabs */}
        {floors.length > 0 && (
          <FloorTabBar
            floors={floors}
            activeFloorIndex={activeFloorIndex}
            onSelectFloor={handleSelectFloor}
          />
        )}

        {/* Konva stage */}
        <div
          style={{
            width: "100%",
            overflow: "hidden",
            borderRadius: "8px",
            border: "1px solid var(--line, #2b313c)",
          }}
        >
          <CanvasViewport
            floor={activeFloor}
            selectedRoomId={selectedRoomId}
            onSelectRoom={handleSelectRoom}
          />
        </div>
      </section>

      {/* Property panel */}
      <PropertyPanel selectedRoom={selectedRoom} floor={activeFloor} />
    </div>
  );
}
