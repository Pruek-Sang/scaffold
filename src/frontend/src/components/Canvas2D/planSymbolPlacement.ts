import { getDoorSwingGeometry, getOpeningSpan } from "./architecturalGeometry";
import type { FixturePlanDTO, FloorLayoutDTO } from "./types";
import { METERS_TO_PX } from "./ScaleBar";

export type Box = { x: number; y: number; width: number; height: number };

/** A run fixture on the sheet. Its size never depends on the size of the room. */
export type FixtureMark = Omit<FixturePlanDTO, "parts_m"> & {
  parts: Record<string, Box>;
};

/** World +Y is north. Konva's +Y is down. Keep source IDs and coordinates intact. */
export function planProjection(
  floor: FloorLayoutDTO | null,
  originY: number,
  length: number,
) {
  const northUp = Boolean(
    floor?.layout_variant.startsWith("SC-") &&
    floor.rooms.some((room) => room.net_area_m2 != null),
  );
  const sumY = 2 * originY + length;
  return {
    geometry: northUp
      ? { y: sumY * METERS_TO_PX, scaleY: -1 }
      : { y: 0, scaleY: 1 },
    rooms: (floor?.rooms ?? []).map((room) =>
      northUp ? { ...room, y: sumY - room.y - room.length } : room,
    ),
    doorSweeps: swingBoxes(floor).map((box) =>
      northUp ? { ...box, y: sumY * METERS_TO_PX - box.y - box.height } : box,
    ),
    fixtures: floor?.fixtures?.map(
      ({ parts_m, ...fixture }): FixtureMark => ({
        ...fixture,
        parts: Object.fromEntries(
          Object.entries(parts_m).map(([part, [x0, y0, x1, y1]]) => [
            part,
            {
              x: x0 * METERS_TO_PX,
              y: (northUp ? sumY - y1 : y0) * METERS_TO_PX,
              width: (x1 - x0) * METERS_TO_PX,
              height: (y1 - y0) * METERS_TO_PX,
            },
          ]),
        ),
      }),
    ),
  };
}

export function swingBoxes(floor: FloorLayoutDTO | null): Box[] {
  if (!floor?.rooms.some((room) => room.net_area_m2 != null)) return [];
  const walls = new Map(floor.wall_segments.map((w) => [w.wall_segment_id, w]));
  return floor.openings.flatMap((opening) => {
    const wall = walls.get(opening.wall_segment_id);
    if (!wall || opening.opening_type !== "door") return [];
    const span = getOpeningSpan(wall, opening);
    if (!span) return [];
    const swing = getDoorSwingGeometry(
      span,
      opening.swing_side,
      opening.swing_direction,
    );
    const vertices = [swing.hinge, swing.leafEnd, ...swing.arc];
    const xs = vertices.map((p) => p.x * METERS_TO_PX);
    const ys = vertices.map((p) => p.y * METERS_TO_PX);
    const x = Math.min(...xs);
    const y = Math.min(...ys);
    return [{ x, y, width: Math.max(...xs) - x, height: Math.max(...ys) - y }];
  });
}

/** Schematic marks must not cross a door leaf or its quarter-circle sweep. */
export function clearCorner(
  room: Box,
  width: number,
  height: number,
  pad: number,
  obstacles: Box[],
) {
  const right = room.x + room.width - width - pad;
  const left = room.x + pad;
  const top = room.y + pad;
  const bottom = room.y + room.height - height - pad;
  if (right < left || bottom < top) return null;
  for (const y of [top, bottom]) {
    for (const x of [right, left]) {
      if (
        obstacles.every(
          (o) =>
            x + width + 2 <= o.x ||
            o.x + o.width + 2 <= x ||
            y + height + 2 <= o.y ||
            o.y + o.height + 2 <= y,
        )
      )
        return { x, y };
    }
  }
  return null;
}

export function detailPlacement(room: Box, sweeps: Box[]) {
  const pad = Math.max(
    7,
    Math.min(14, Math.min(room.width, room.height) * 0.08),
  );
  const detailWidth = Math.max(30, room.width * 0.34);
  const detailHeight = Math.max(28, room.height * 0.34);
  const corner = clearCorner(room, detailWidth, detailHeight, pad, sweeps);
  return { pad, detailWidth, detailHeight, corner };
}

/** Centre text in the largest unoccupied vertical interval of its column. */
export function freeLabelY(column: Box, obstacles: Box[]) {
  let cursor = column.y;
  const end = column.y + column.height;
  let best = 0;
  let mid = column.y + column.height / 2;
  for (const box of obstacles
    .filter(
      (b) =>
        b.x < column.x + column.width &&
        b.x + b.width > column.x &&
        b.y < end &&
        b.y + b.height > column.y,
    )
    .sort((a, b) => a.y - b.y)) {
    if (box.y - cursor > best) {
      best = box.y - cursor;
      mid = cursor + best / 2;
    }
    cursor = Math.max(cursor, box.y + box.height);
  }
  return end - cursor > best ? (cursor + end) / 2 : mid;
}
