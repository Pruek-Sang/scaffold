import type { Part, PartGroup } from "./explode";
import { isProviderLine, type Scene } from "./scene";

/**
 * Quantities come from the takeoff of the run. Nothing here counts drawn
 * objects or triangles. A value without a storey in the takeoff is a total of
 * the whole house and says so.
 */
export interface QuantityRow {
  name: string;
  value: number;
  unit: string;
  scope: "floor" | "house";
}
const units: Record<string, string> = {
  m: "ม.",
  m2: "ตร.ม.",
  m3: "ลบ.ม.",
  kg: "กก.",
  each: "หน่วย",
  ea: "หน่วย",
  set: "ชุด",
};
const memberGroups: Record<string, PartGroup> = {
  footing: "base",
  pedestal: "base",
  column: "column",
  grade_beam: "beam",
  floor_beam: "beam",
  slab: "slab",
  slab_on_ground: "slab",
  suspended_slab: "slab",
  stair: "stair",
};
const sections: Record<string, [PartGroup, string]> = {
  floor_finish: ["slab", "ผิวพื้น"],
  concrete: ["slab", "คอนกรีตพื้น"],
  // Measured from the frozen drawing. The BOQ stored in the run has no such row.
  wall_volume: ["wall", "ผนังถอดจากแบบ"],
  masonry: ["wall", "ก่ออิฐ"],
  wall_head_joint: ["wall", "รอยต่อหัวผนัง"],
  doors: ["opening", "ประตู"],
  windows: ["opening", "หน้าต่าง"],
  ceiling_finish: ["ceiling", "ฝ้า"],
  fixtures: ["furniture", "สุขภัณฑ์"],
  roof_covering: ["roof", "หลังคาถอดจากแบบ"],
  roofing: ["roof", "ฉนวนเหนือฝ้า"],
  wiring: ["electrical", "สายไฟ"],
  conduit: ["electrical", "ท่อร้อยสาย"],
  panel: ["electrical", "ตู้ไฟ"],
  branch_protection: ["electrical", "เบรกเกอร์ย่อย"],
  connected_equipment: ["electrical", "อุปกรณ์ไฟฟ้า"],
  solar: ["electrical", "โซลาร์"],
};
const total = (values: number[]) => values.reduce((sum, v) => sum + v, 0);

export function unplacedLines(s: Scene) {
  return (s.takeoff?.lines ?? []).filter((row) => !sections[row.section ?? ""])
    .length;
}

/** Everything the takeoff holds for one group, on one storey or in the whole house. */
export function groupQuantities(
  s: Scene,
  group: PartGroup,
  floor?: string,
): QuantityRow[] {
  const rows: QuantityRow[] = [];
  const add = (
    name: string,
    value: number,
    unit: string,
    scope: QuantityRow["scope"],
  ) => {
    if (value > 0)
      rows.push({
        name,
        value,
        unit: units[unit] ?? unit,
        scope: floor ? scope : "house",
      });
  };
  const storey = s.storeys.find((f) => f.id === floor);
  const members = (s.takeoff?.members ?? []).filter(
    (m) =>
      memberGroups[m.category] === group &&
      // Footings and pedestals have no storey of their own.
      (!storey ||
        m.floor_number == null ||
        m.floor_number === storey.floor_number),
  );
  add("คอนกรีต", total(members.map((m) => m.concrete_m3)), "m3", "floor");
  add("แบบหล่อ", total(members.map((m) => m.formwork_m2)), "m2", "floor");
  add(
    "เหล็กเสริม",
    total(
      Object.entries(s.takeoff?.steel_kg ?? {})
        .filter(([category]) => memberGroups[category] === group)
        .map(([, kg]) => kg),
    ),
    "kg",
    group === "base" ? "floor" : "house",
  );
  const sums = new Map<string, QuantityRow>();
  for (const line of s.takeoff?.lines ?? []) {
    const known = sections[line.section ?? ""];
    if (known?.[0] !== group) continue;
    if (floor && line.floor_id && line.floor_id !== floor) continue;
    const scope = floor && line.floor_id ? "floor" : "house";
    const key = [known[1], line.unit, scope].join("|");
    const row = sums.get(key);
    if (row) row.value += line.quantity;
    else
      sums.set(key, {
        name: known[1],
        value: line.quantity,
        unit: units[line.unit] ?? line.unit,
        scope,
      });
  }
  rows.push(...sums.values());
  const pipes: Partial<
    Record<PartGroup, { floor_id: string; length_m?: number }[]>
  > = {
    water: [
      ...s.layers.xyz.filter((r) => r.system === "supply"),
      ...(s.layers.site_routes ?? []).filter((r) => r.system === "supply"),
    ],
    drain: [
      ...s.layers.xyz.filter((r) => r.system !== "supply"),
      ...(s.layers.site_routes ?? []).filter((r) => r.system !== "supply"),
    ],
    cooling: s.layers.cooling_routes ?? [],
    // The line of the provider is not a conduit of the house.
    communication: (s.layers.communication_routes ?? []).filter(
      (r) => !isProviderLine(r),
    ),
  };
  const own = (pipes[group] ?? []).filter(
    (r) => !floor || r.floor_id === floor,
  );
  // One route without a length would make the sum look complete.
  if (own.length && own.every((r) => r.length_m != null))
    add("แนวท่อก่อนเผื่อ", total(own.map((r) => r.length_m!)), "m", "floor");
  return rows;
}

/** The takeoff of one part, or null when the takeoff does not list it alone. */
export function partQuantities(s: Scene, part: Part): QuantityRow[] | null {
  const storey = s.storeys.find((f) => f.id === part.floor);
  const mark = s.part_marks?.[part.id]?.mark;
  const members = s.takeoff?.members ?? [];
  let found: typeof members = [];
  if (part.category === "foundation") {
    const code = s.foundations.find((f) => f.id === part.id)?.code;
    found = members.filter((m) => m.category === "footing" && m.id === code);
  } else if (part.category === "pedestal") {
    const host = s.pedestals.find((p) => p.id === part.id)?.footing_code;
    // Several pedestals on one footing carry other codes in the takeoff.
    if (host && s.pedestals.filter((p) => p.footing_code === host).length === 1)
      found = members.filter(
        (m) => m.category === "pedestal" && m.footing_code === host,
      );
  } else if (part.category === "column")
    found = members.filter(
      (m) =>
        m.category === "column" &&
        m.id === mark &&
        m.floor_number === storey?.floor_number,
    );
  else if (part.category === "beam") {
    const code = s.beams?.find((b) => b.id === part.id)?.code;
    found = members.filter(
      (m) =>
        memberGroups[m.category] === "beam" &&
        m.id === code &&
        m.floor_number === storey?.floor_number,
    );
  } else {
    const { layers } = s;
    const route = [
      ...layers.xyz,
      ...(layers.site_routes ?? []),
      ...(layers.conduits ?? []),
      ...(layers.cooling_routes ?? []),
      ...(layers.communication_routes ?? []),
    ].find((r) => r.id === part.id);
    return route?.length_m != null
      ? [
          {
            name: "แนวท่อก่อนเผื่อ",
            value: route.length_m,
            unit: units.m!,
            scope: "floor",
          },
        ]
      : null;
  }
  // Two rows under one code cannot be told apart.
  if (found.length !== 1) return null;
  const row = found[0]!;
  return [
    {
      name: "คอนกรีต",
      value: row.concrete_m3,
      unit: units.m3!,
      scope: "floor" as const,
    },
    {
      name: "แบบหล่อ",
      value: row.formwork_m2,
      unit: units.m2!,
      scope: "floor" as const,
    },
  ].filter((r) => r.value > 0);
}

export const pendingQuantity = "ปริมาณรอยืนยัน";
export function printQuantities(rows: QuantityRow[] | null) {
  if (!rows?.length) return pendingQuantity;
  return rows
    .map(
      (r) =>
        `${r.name} ${r.value.toLocaleString("th-TH-u-nu-latn", { maximumFractionDigits: 2 })} ${r.unit}`,
    )
    .join(" · ");
}
