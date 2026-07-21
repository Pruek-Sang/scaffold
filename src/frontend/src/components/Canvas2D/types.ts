/** Shared types for Canvas 2D components. */

export interface RoomLayoutDTO {
  room_id: string;
  name: string;
  x: number;
  y: number;
  width: number;
  length: number;
  area_m2: number;
  room_type: string;
}

export interface FloorLayoutDTO {
  floor_id: string;
  floor_name: string;
  floor_number: number;
  rooms: RoomLayoutDTO[];
  total_width: number;
  total_length: number;
  layout_variant?: string;
  layout_source_status?: string;
}

export interface CanvasDataDTO {
  project_id: string;
  project_name: string;
  floors: FloorLayoutDTO[];
  spec_version: number;
  run_id: string | null;
}

/** Room type colours for the dark theme. */
export const ROOM_COLORS: Record<string, string> = {
  living_room: "#1e293b",
  dining: "#1e293b",
  bedroom: "#1e3a5f",
  master: "#1e3a5f",
  kitchen: "#3b2413",
  bathroom: "#1a3a3a",
  study: "#1e293b",
  roof: "#1a1a2e",
  parking: "#1a1a2e",
  stair: "#2a1a0e",
  hallway: "#1a1a2e",
};

export const DEFAULT_ROOM_COLOR = "#1a1a2e";

export function getRoomColor(roomType: string): string {
  return ROOM_COLORS[roomType] ?? DEFAULT_ROOM_COLOR;
}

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
