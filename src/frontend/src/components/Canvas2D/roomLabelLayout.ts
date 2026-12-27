import {
  detailPlacement,
  type Box,
  type FixtureMark,
} from "./planSymbolPlacement";
import { canRenderRoomPlanDetail, hasRunFixtures } from "./roomPlanDetailKind";
import { METERS_TO_PX } from "./ScaleBar";
import type { RoomLayoutDTO } from "./types";

export const LABEL_FONT = "IBM Plex Sans Thai, Sarabun, sans-serif";
export const AREA_FONT = "JetBrains Mono, monospace";

export function roomArea(room: RoomLayoutDTO) {
  return room.net_area_m2 == null
    ? `${room.area_m2.toFixed(1)} m²`
    : `${room.net_area_m2.toFixed(2)} m² net`;
}

let context: CanvasRenderingContext2D | null;

function textWidth(text: string, font: number, bold: boolean) {
  if (typeof CanvasRenderingContext2D !== "undefined") {
    context ??= document.createElement("canvas").getContext("2d");
    if (context) {
      context.font = bold
        ? `bold ${font}px ${LABEL_FONT}`
        : `${font}px ${AREA_FONT}`;
      return context.measureText(text).width;
    }
  }
  // Server rendering and DOM-only test environments have no text metrics.
  return [...text].length * font * 0.62;
}

/** Find a clear rectangle for the whole label, including its line heights.
 * A centre point alone can be clear while most of the text crosses a wall.
 */
function findSpace(room: Box, width: number, height: number, obstacles: Box[]) {
  const inset = 6;
  const x0 = room.x + inset;
  const y0 = room.y + inset;
  const x1 = room.x + room.width - inset - width;
  const y1 = room.y + room.height - inset - height;
  if (x1 < x0 || y1 < y0) return null;
  const cx = (x0 + x1) / 2;
  const cy = (y0 + y1) / 2;
  const xs = [cx, x0, x1];
  const ys = [cy, y0, y1];
  for (const o of obstacles) {
    xs.push(o.x - width - 2, o.x + o.width + 2);
    ys.push(o.y - height - 2, o.y + o.height + 2);
  }
  let best: Box | null = null;
  let distance = Infinity;
  for (const x of xs) {
    if (x < x0 || x > x1) continue;
    for (const y of ys) {
      if (y < y0 || y > y1) continue;
      const score = Math.hypot(x - cx, y - cy);
      if (score >= distance) continue;
      if (
        obstacles.every(
          (o) =>
            x <= o.x - width - 2 ||
            x >= o.x + o.width + 2 ||
            y <= o.y - height - 2 ||
            y >= o.y + o.height + 2,
        )
      ) {
        distance = score;
        best = { x, y, width, height };
      }
    }
  }
  return best;
}

export function roomLabelLayout(
  room: Box,
  name: string,
  area: string,
  key: string,
  scale: number,
  obstacles: Box[],
) {
  const nearby = obstacles.filter(
    (o) =>
      o.x < room.x + room.width &&
      o.x + o.width > room.x &&
      o.y < room.y + room.height &&
      o.y + o.height > room.y,
  );
  const words = name.trim().split(/\s+/);
  const lines = [[name]];
  for (let i = 1; i < words.length; i++) {
    if (words[i] === "·" || words[i - 1] === "·") continue;
    lines.push([words.slice(0, i).join(" "), words.slice(i).join(" ")]);
  }
  // Keep readable type at fit. Prefer a wrapped name or navigator key to
  // shrinking down to unreadable glyphs inside a narrow bay.
  for (const mode of ["full", "key"] as const) {
    for (const size of [Math.max(14, 12 / scale), Math.max(11, 10 / scale)]) {
      const areaSize = size * 0.9;
      const showArea = mode === "full";
      for (const rows of mode === "key" ? [[key]] : lines) {
        const width =
          Math.ceil(
            Math.max(
              ...rows.map((row) => textWidth(row, size, true)),
              showArea ? textWidth(area, areaSize, false) : 0,
            ),
          ) + 3;
        const nameHeight = rows.length * size * 1.2;
        const height = nameHeight + (showArea ? areaSize * 1.25 : 0);
        const box = findSpace(room, width, height, nearby);
        if (box) {
          return { box, rows, size, nameHeight, areaSize, showArea, mode };
        }
      }
    }
  }
  return null;
}

export type LabelLayout = ReturnType<typeof roomLabelLayout>;

/** Place net room labels after north-up projection. Unused spaces outside
 * rooms may hold a keyed legend, but never cover another room or a pipe layer.
 */
export function planRoomLabels(
  rooms: RoomLayoutDTO[],
  sweeps: Box[],
  plan: Box | null,
  scale: number,
  selected: string | null,
  fixtures?: FixtureMark[],
  symbols: Box[] = [],
) {
  const bodies = (floorMarks: boolean) =>
    (fixtures ?? [])
      .filter(
        ({ kind }) => floorMarks || !["shower", "floor_drain"].includes(kind),
      )
      .flatMap(({ parts }) => Object.values(parts));
  const boxes = rooms.map((room) => ({
    x: room.x * METERS_TO_PX,
    y: room.y * METERS_TO_PX,
    width: room.width * METERS_TO_PX,
    height: room.length * METERS_TO_PX,
  }));
  const occupied = boxes.map((box) => ({
    x: box.x - 5,
    y: box.y - 5,
    width: box.width + 10,
    height: box.height + 10,
  }));
  occupied.push(...symbols);
  return rooms.map((room, i) => {
    if (room.net_area_m2 == null) return null;
    const box = boxes[i]!;
    const obstacles = [...sweeps, ...symbols];
    const { width, height, x, y } = box;
    if (
      canRenderRoomPlanDetail(room.room_type, width, height) &&
      !hasRunFixtures(room, fixtures)
    ) {
      const { corner, detailWidth, detailHeight } = detailPlacement(
        box,
        sweeps,
      );
      if (corner) {
        obstacles.push({ ...corner, width: detailWidth, height: detailHeight });
      }
    }
    if (selected === room.room_id) {
      const offset = Math.min(12, Math.max(7, Math.min(width, height) * 0.08));
      obstacles.push(
        { x, y: y + height - offset - 14, width, height: offset + 14 },
        { x, y, width: offset, height },
        { x, y: y + height / 2 - 9, width: offset + 38, height: 14 },
      );
    }
    const key = String(i + 1);
    const area = roomArea(room);
    // In a tight wet room the text may cross the shower floor, then a fixture.
    const place = (marks: Box[]) =>
      roomLabelLayout(box, room.name, area, key, scale, [
        ...obstacles,
        ...marks,
      ]);
    const label = place(bodies(true)) ?? place(bodies(false)) ?? place([]);
    if (label?.mode === "full") return { label, legend: null, key: null };
    const legend =
      plan && label
        ? roomLabelLayout(
            plan,
            `${key} · ${room.name}`,
            area,
            key,
            scale,
            occupied,
          )
        : null;
    if (legend?.mode === "full") {
      occupied.push(legend.box);
      return { label, legend, key };
    }
    return { label, legend: null, key };
  });
}
