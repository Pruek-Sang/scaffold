export type RoomPlanDetailKind =
  | "bathroom"
  | "bedroom"
  | "circulation"
  | "dining"
  | "kitchen"
  | "living"
  | "parking"
  | "utility"
  | "none";

const ROOM_DETAIL_ALIASES: Record<string, RoomPlanDetailKind> = {
  bathroom: "bathroom",
  bedroom: "bedroom",
  corridor: "circulation",
  dining: "dining",
  dining_room: "dining",
  entry: "circulation",
  family_room: "living",
  garage: "parking",
  hallway: "circulation",
  kitchen: "kitchen",
  living: "living",
  living_room: "living",
  master: "bedroom",
  master_bedroom: "bedroom",
  parking: "parking",
  pantry: "kitchen",
  restroom: "bathroom",
  stair: "circulation",
  study: "living",
  toilet: "bathroom",
  utility: "utility",
  utility_room: "utility",
  wc: "bathroom",
};

export function getRoomPlanDetailKind(roomType: string): RoomPlanDetailKind {
  return ROOM_DETAIL_ALIASES[roomType.trim().toLowerCase()] ?? "none";
}

/** The run knows where the fixtures of this room stand, so no example may be drawn. */
export function hasRunFixtures(
  room: { room_id: string; room_type: string },
  fixtures: { room_id: string }[] | undefined,
): boolean {
  if (!fixtures) return false;
  const kind = getRoomPlanDetailKind(room.room_type);
  return (
    kind === "bathroom" ||
    kind === "kitchen" ||
    fixtures.some((fixture) => fixture.room_id === room.room_id)
  );
}

export function canRenderRoomPlanDetail(
  roomType: string,
  widthPx: number,
  heightPx: number,
): boolean {
  return (
    getRoomPlanDetailKind(roomType) !== "none" &&
    widthPx >= 84 &&
    heightPx >= 72
  );
}
