/** Shared types for Canvas 2D components. */

export interface RoomLayoutDTO {
  room_id: string;
  room_code?: string;
  name: string;
  x: number;
  y: number;
  width: number;
  length: number;
  area_m2: number;
  net_area_m2?: number | null;
  room_type: string;
  source_spec_id: string;
  design_run_id: string | null;
  source_status: string;
  geometry_lineage_status: string;
  dimension_source: "persisted_room" | "persisted_boundary" | "run_calculation";
}

export interface WallLayoutDTO {
  wall_segment_id: string;
  room_id: string;
  start_x: number;
  start_y: number;
  end_x: number;
  end_y: number;
  thickness_m: number;
  height_m: number;
  wall_type_code: string | null;
  is_exterior: boolean;
  is_structural: boolean;
  adjacent_wall_segment_id: string | null;
  source: string;
  status: string;
  confidence: number | null;
  source_spec_id: string;
  design_run_id: string | null;
}

export interface OpeningLayoutDTO {
  opening_id: string;
  wall_segment_id: string;
  room_id: string;
  opening_type: "door" | "window" | "opening";
  opening_subtype: string | null;
  width_m: number;
  height_m: number;
  sill_height_m: number;
  position_along_wall_m: number;
  swing_direction: string | null;
  swing_side: string | null;
  connects_to_room_id: string | null;
  source: string;
  status: string;
  confidence: number | null;
  source_spec_id: string;
  design_run_id: string | null;
}

export interface StairPlanDTO {
  shaft_id: string;
  rising: boolean;
  treads_m: [number, number][][];
  landings_m: [number, number][][];
  path_m: [number, number][];
  void_m: [number, number][];
}

/** A sanitary fixture of the run. Its ID and tag match the 3D view and the SN sheets. */
export interface FixturePlanDTO {
  fixture_id: string;
  room_id: string;
  tag: string;
  kind: string;
  shape_status: string;
  /** Plan rectangle of each part in metres: x0, y0, x1, y1. */
  parts_m: Record<string, [number, number, number, number]>;
}

export interface FloorLayoutDTO {
  stair?: StairPlanDTO;
  /** Absent when the run holds no fixture record. */
  fixtures?: FixturePlanDTO[];
  floor_id: string;
  floor_name: string;
  floor_number: number;
  rooms: RoomLayoutDTO[];
  wall_segments: WallLayoutDTO[];
  openings: OpeningLayoutDTO[];
  total_width: number;
  total_length: number;
  origin_x: number;
  origin_y: number;
  layout_variant: string;
  layout_source_status: string;
  geometry_lineage_status:
    | "run_scoped"
    | "baseline_room_units"
    | "mixed_atomic_room_units"
    | "incomplete"
    | "empty";
  circulation_status: "complete" | "incomplete" | "empty" | "needs_data";
  public_access_status?: "complete" | "incomplete" | "empty" | "needs_data";
  public_access_blocked_room_ids?: string[];
  circulation_room_count: number;
  circulation_connected_room_count: number;
  circulation_component_count: number;
}

export interface CanvasDataDTO {
  project_id: string;
  project_name: string;
  floors: FloorLayoutDTO[];
  spec_version: number;
  run_id: string | null;
  is_latest?: boolean;
}

/** Light architectural fills keep room use legible without hiding wall linework. */
export const ROOM_COLORS: Record<string, string> = {
  living_room: "#E8EEF5",
  living: "#E8EEF5",
  dining: "#F2EEE6",
  dining_room: "#F2EEE6",
  bedroom: "#F5E8E2",
  master: "#ECDDD8",
  master_bedroom: "#ECDDD8",
  kitchen: "#F6EDCE",
  bathroom: "#DDF1F2",
  toilet: "#DDF1F2",
  study: "#E8E5F2",
  roof: "#E7E1DA",
  parking: "#E4E7EB",
  garage: "#E4E7EB",
  stair: "#EADFD2",
  hallway: "#F2F3F5",
  utility: "#E8ECE9",
};

export const DEFAULT_ROOM_COLOR = "#EEF1F4";

export function getRoomColor(roomType: string): string {
  return ROOM_COLORS[roomType] ?? DEFAULT_ROOM_COLOR;
}

/** Drawing aids that can be hidden. They never change the saved design. */
export type PlanDetail = "grid" | "labels" | "dimensions" | "furniture";

export type DisciplineFilter =
  | "architecture"
  | "electrical"
  | "sanitary"
  | "civil"
  | "all";

export const DISCIPLINE_COLORS: Record<
  Exclude<DisciplineFilter, "all">,
  string
> = {
  architecture: "#94A3B8",
  electrical: "#F59E0B",
  sanitary: "#38BDF8",
  civil: "#FB923C",
};
