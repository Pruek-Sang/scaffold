import { useMemo, useState } from "react";
import type { PickedElement } from "./model";
import type { CommunicationRoute, CoolingRoute, Scene } from "./scene";

export type ViewerRoute =
  | NonNullable<Scene["layers"]["conduits"]>[number]
  | NonNullable<Scene["layers"]["site_routes"]>[number]
  | CoolingRoute
  | CommunicationRoute;

export function routeCategory(route: ViewerRoute) {
  if ("unit_id" in route) return "cooling";
  if ("point_id" in route) return "communication";
  return "circuit_id" in route ? "conduits" : "site";
}

function groupKey(route: ViewerRoute) {
  if ("unit_id" in route) return "cooling:" + route.unit_id;
  if ("point_id" in route) return "communication";
  return "circuit_id" in route ? "circuit:" + route.circuit_id : "site";
}

function groupRoutes(routes: ViewerRoute[]) {
  const groups = new Map<string, ViewerRoute[]>();
  for (const route of routes) {
    const key = groupKey(route);
    const group = groups.get(key);
    if (group) group.push(route);
    else groups.set(key, [route]);
  }
  // Preserve the model's order within each circuit, including shared legs.
  return Array.from(groups, ([key, legs]) => {
    const first = legs[0]!;
    let other = "ท่อนอกบ้าน";
    if ("unit_id" in first) other = "ท่อแอร์ " + first.unit_id;
    else if ("point_id" in first) other = "ท่อสายสื่อสาร";
    const name = "circuit_id" in first ? first.circuit_id : other;
    const length = legs.reduce((sum, leg) => sum + leg.length_m, 0);
    return {
      key,
      legs,
      label: `${name} · ${legs.length} ช่วง · ${length.toFixed(3)} ม.`,
    };
  }).sort((a, b) => a.key.localeCompare(b.key, "en", { numeric: true }));
}

export function RoutePicker({
  routes,
  selected,
  unit,
  pick,
}: {
  routes: ViewerRoute[];
  selected?: ViewerRoute;
  /** The outdoor unit picked on the model. Its own pipes are listed. */
  unit?: string;
  pick: (element: PickedElement | null) => void;
}) {
  const groups = useMemo(() => groupRoutes(routes), [routes]);
  const [filter, setFilter] = useState("");
  // A pick on the 3D model always takes precedence over the last list filter.
  const unitKey = unit && "cooling:" + unit;
  const current = selected ? groupKey(selected) : unitKey || filter;
  const group = groups.find((g) => g.key === current);
  const circuits = groups.filter((g) => g.key.startsWith("circuit:")).length;
  const visible = group ? [group] : groups;
  // Without circuits the outdoor units and site routes still need a way back to all.
  const grouped = circuits > 0 || groups.length > 1;
  const all = [
    circuits > 0 && `${circuits} วงจร`,
    groups.some((g) => g.key === "site") && "ท่อนอกบ้าน",
    groups.some((g) => g.key.startsWith("cooling:")) && "ท่อแอร์",
    groups.some((g) => g.key === "communication") && "ท่อสายสื่อสาร",
  ].filter(Boolean);
  return (
    <>
      {grouped && (
        <select
          aria-label="กรองช่วงท่อตามวงจร"
          value={group?.key ?? ""}
          onChange={(event) => {
            setFilter(event.target.value);
            if (selected || unit) pick(null);
          }}
        >
          <option value="">ทั้งหมด · {all.join(" และ")}</option>
          {groups.map((g) => (
            <option key={g.key} value={g.key}>
              {g.label}
            </option>
          ))}
        </select>
      )}
      <select
        aria-label="เลือกช่วงท่อ"
        value={selected?.id ?? ""}
        onChange={(event) => {
          const route = routes.find((row) => row.id === event.target.value);
          setFilter((grouped && group?.key) || "");
          pick(
            route
              ? {
                  id: route.id,
                  category: routeCategory(route),
                  floor_id: route.floor_id,
                }
              : null,
          );
        }}
      >
        <option value="">
          {group && grouped ? "เลือกช่วงท่อ" : "ดูทุกช่วงท่อที่เปิด"}
        </option>
        {visible.map((g) => (
          <optgroup key={g.key} label={g.label}>
            {g.legs.map((route) => (
              <option key={route.id} value={route.id}>
                {route.id} · {route.from} → {route.to}
              </option>
            ))}
          </optgroup>
        ))}
      </select>
    </>
  );
}
