import { describe, expect, it } from "vitest";

import { floorSystems, validatePlan, type PlanModel } from "./planLayers";
import { samplePlan } from "./planLayers.fixture";

describe("plan layers", () => {
  it("keeps the position and ID of every item of the floor", () => {
    const plan = samplePlan();
    const source = structuredClone(plan);
    const floor = floorSystems(plan, "f1")!;
    expect(
      floor.devices.map(({ id, layer, x, y }) => [id, layer, x, y]),
    ).toEqual([
      ["l1", "lights", 1, 2],
      ["s1", "switches", 1, 2],
      ["o1", "outlets", 1, 2],
      ["db", "equipment", 1, 2],
      ["p1", "equipment", 1, 2],
    ]);
    const routes = new Map(floor.routes.map((row) => [row.id, row]));
    expect([...routes.keys()]).toEqual([
      "cold",
      "soil",
      "flat",
      "C-01:1",
      "CU-01:RF",
      "DT-01:CD",
      "RK-01",
      "DT-01",
      "CU-01",
    ]);
    // The pipe from the air conditioner upstairs passes here on its way to its unit.
    expect(routes.get("CU-01:RF")).toMatchObject({
      path: [],
      risers: [[4, 1]],
    });
    expect(routes.get("CU-01")!.path).toHaveLength(5);
    expect(routes.get("DT-01:CD")).toMatchObject({
      layer: "communication",
      path: [
        [0, 2],
        [3, 2],
      ],
    });
    expect(routes.get("DT-01")).toMatchObject({
      mark: "DT-01",
      path: [],
      risers: [[3, 2]],
    });
    // The vertical part of the cold pipe is a mark, not a second line.
    expect(routes.get("cold")!.path).toEqual([
      [1, 1],
      [2, 1],
    ]);
    expect(routes.get("cold")!.risers).toEqual([[1, 1]]);
    expect(routes.get("soil")).toMatchObject({ path: [], risers: [[4, 1]] });
    expect(floor.columns).toHaveLength(1);
    expect(floor.beams).toHaveLength(0);
    expect(floor.footings).toHaveLength(1);
    expect(plan).toEqual(source);
  });

  it("marks a pipe on the floor above only where it passes that level", () => {
    const upper = floorSystems(samplePlan(), "f2")!;
    // The cold pipe stops at 3.0 for a point on its way to 3.6. The soil stack ends below.
    expect(upper.routes).toEqual([
      {
        id: "cold",
        layer: "supply",
        mark: "M-cold",
        path: [],
        risers: [[1, 1]],
      },
      {
        id: "CU-01:RF",
        layer: "cooling",
        mark: "CU-01:RF",
        path: [
          [0, 1],
          [4, 1],
        ],
        risers: [[4, 1]],
      },
    ]);
    expect(upper.footings).toEqual([]);
    expect(upper.status.footings).toEqual({ count: 0, total: 1 });
    expect(upper.status.lights).toEqual({ count: 0, total: 1 });
  });

  it("names what the run does not hold instead of drawing it", () => {
    const { status, unplaced } = floorSystems(samplePlan(), "f1")!;
    expect(status.conduits!.note).toBe("ยังไม่มีแนวท่อของวงจร C-02");
    expect(status.circuits).toEqual({
      count: 2,
      total: 2,
      note: "ไม่ระบุวงจร 1 จุด",
    });
    expect(status.drain!.note).toBe("ขาดระดับ 1 จุด แสดงเฉพาะแนวราบ");
    expect(status.vent).toEqual({ count: 0, total: 0 });
    expect(unplaced).toEqual([
      "ท่อดิ่งไม่มีพิกัด RISER-X",
      "ไม่รู้ชนิดท่อ odd (gas)",
    ]);
  });

  it("returns nothing for a floor that the run does not have", () => {
    expect(floorSystems(samplePlan(), "other")).toBeNull();
  });

  it.each([
    ["another run", (p: PlanModel) => (p.lineage.design_run_id = "main")],
    ["another project", (p: PlanModel) => (p.project_id = "q")],
    [
      "the 3D response",
      (p: PlanModel) => (p.schema = "scaffold.bim_3d_scene/1"),
    ],
    ["an unknown floor", (p: PlanModel) => (p.columns[0]!.floor_id = "x")],
    ["a broken position", (p: PlanModel) => (p.layers.power[0]!.x_m = NaN)],
    [
      "a repeated conduit",
      (p: PlanModel) => p.layers.conduits!.push(p.layers.conduits![0]!),
    ],
    [
      "a cooling pipe without its unit",
      (p: PlanModel) => (p.layers.cooling_units = []),
    ],
    [
      "a data conduit without its rack",
      (p: PlanModel) => p.layers.communication_points!.shift(),
    ],
  ])("refuses %s", (_, spoil) => {
    const plan = samplePlan();
    expect(validatePlan(plan, "p", "r")).toBe(plan);
    spoil(plan);
    expect(() => validatePlan(plan, "p", "r")).toThrow("ไม่ตรงกับโครงการ");
  });
});
