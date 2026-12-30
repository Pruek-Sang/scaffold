import { describe, expect, it } from "vitest";
import * as THREE from "three";
import { fitCamera } from "./camera";
import {
  applyExplode,
  buildExploded,
  buildHighlight,
  disposeExploded,
  explodedBox,
  explodeOffset,
  findPart,
  isShown,
  layoutLabels,
  partGroups,
  type ExplodeState,
} from "./explode";
import { buildModel, disposeModel, metricBox } from "./model";
import {
  groupQuantities,
  partQuantities,
  pendingQuantity,
  printQuantities,
  unplacedLines,
} from "./quantities";
import { filterSectionHits, type Scene } from "./scene";

const box = (x: number, y: number, z: number, w = 1, d = 1, h = 1) =>
  Array.from(
    metricBox([x, y, z], [w, d, h]).toNonIndexed().getAttribute("position")
      .array,
  );

/** Two storeys, one part of most kinds, and faces that no part owns. */
function sample(): Scene {
  return {
    schema: "scaffold.bim_3d_scene/1",
    units: "m",
    project_id: "p",
    lineage: { design_run_id: "r", spec_id: "s" },
    storeys: [
      { id: "f2", floor_number: 2, elevation_m: 3 },
      { id: "f1", floor_number: 1, elevation_m: 0 },
    ],
    walls: [],
    foundations: [
      {
        id: "pad",
        code: "F1",
        center_m: [2, 2],
        top_z_m: -0.6,
        depth_m: 0.4,
        width_m: 1,
        length_m: 1,
      },
    ],
    pedestals: [
      {
        id: "ped",
        floor_id: "f1",
        footing_code: "F1",
        x_m: 2,
        y_m: 2,
        z_bottom_m: -0.6,
        width_m: 0.2,
        depth_m: 0.2,
        height_m: 0.6,
      },
    ],
    beams: [
      {
        id: "beam-1",
        code: "GB1",
        floor_id: "f1",
        start_m: [2, 2],
        end_m: [2, 6],
        length_m: 4,
        width_m: 0.2,
        depth_m: 0.4,
        top_z_m: -0.1,
      },
    ],
    ceilings: [
      {
        id: "ceiling-1",
        floor_id: "f1",
        exterior_m: [
          [0, 0],
          [4, 0],
          [4, 4],
          [0, 4],
        ],
        holes_m: [
          [
            [1, 1],
            [2, 1],
            [2, 2],
            [1, 2],
          ],
        ],
        z_top_m: 2.6,
        thickness_m: 0.01,
      },
    ],
    surfaces: {
      wall_ext: [
        ...box(1, 1, 1.5, 0.1, 4, 3),
        ...box(1, 1, 4.5, 0.1, 4, 3),
        ...box(8, 1, 0.5),
      ],
      glass: box(1, 1, 1.5, 0.1, 1, 1),
      frame: box(1, 1, 1.5, 0.12, 1.1, 1.1),
      "roof/roof": box(2, 2, 7, 6, 6, 1),
    },
    element_ranges: {
      wall_ext: [
        { start: 0, count: 12, id: "w1", category: "wall", floor_id: "f1" },
        { start: 12, count: 12, id: "w2", category: "wall", floor_id: "f2" },
      ],
      glass: [
        { start: 0, count: 12, id: "win", category: "window", floor_id: "f1" },
      ],
      frame: [
        { start: 0, count: 12, id: "win", category: "window", floor_id: "f1" },
      ],
      "roof/roof": [
        { start: 0, count: 12, id: "R:F1", category: "roof", floor_id: "f2" },
      ],
    },
    layers: {
      power: [
        { id: "d2", floor_id: "f2", x_m: 1, y_m: 2, z_m: 4, label: "R-1" },
      ],
      lighting: [],
      fixtures: [],
      schematic_ids: [],
      missing_z: 0,
      xy: [],
      xyz: [
        {
          id: "SUPPLY-01",
          floor_id: "f2",
          dn_mm: 20,
          system: "supply",
          length_m: 2.5,
          points: [
            [0, 1, 3],
            [2, 1, 3],
            [2, 1, 3.5],
          ],
        },
        {
          id: "DRAIN-01",
          floor_id: "f1",
          dn_mm: 50,
          system: "drain",
          points: [
            [0, 1, 0],
            [2, 1, -0.1],
          ],
        },
      ],
      hot_water: {
        central: [
          {
            id: "HW",
            dn_mm: 20,
            points: [
              [0, 0, 0],
              [1, 0, 0],
            ],
          },
        ],
      },
    },
    takeoff: {
      members: [
        {
          id: "F1",
          category: "footing",
          floor_number: null,
          footing_code: null,
          concrete_m3: 0.4,
          formwork_m2: 1.6,
        },
        {
          id: "PC1",
          category: "pedestal",
          floor_number: null,
          footing_code: "F1",
          concrete_m3: 0.024,
          formwork_m2: 0.48,
        },
        {
          id: "GB1",
          category: "grade_beam",
          floor_number: 1,
          footing_code: null,
          concrete_m3: 0.32,
          formwork_m2: 3.2,
        },
      ],
      steel_kg: { grade_beam: 12.5 },
      lines: [
        {
          id: "boq.masonry.f1",
          floor_id: "f1",
          section: "masonry",
          quantity: 10,
          unit: "m2",
        },
        {
          id: "boq.masonry.f2",
          floor_id: "f2",
          section: "masonry",
          quantity: 7,
          unit: "m2",
        },
        {
          id: "a",
          floor_id: null,
          section: "windows",
          quantity: 1,
          unit: "each",
        },
        {
          id: "b",
          floor_id: null,
          section: "new_section",
          quantity: 1,
          unit: "each",
        },
      ],
    },
  };
}
const state = (over: Partial<ExplodeState> = {}): ExplodeState => ({
  mode: "element",
  amount: 1,
  groups: new Set(partGroups),
  floor: "",
  wall: "up",
  section: false,
  cut: 0,
  neutral: false,
  ...over,
});
const open = () => {
  const s = sample();
  const root = buildModel(s);
  const model = buildExploded(s, root);
  return { s, root, model };
};
/** Every triangle where it is drawn, in an order that does not depend on the mesh. */
const triangles = (meshes: THREE.Object3D[]) =>
  meshes
    .flatMap((o) => {
      const m = o as THREE.Mesh<THREE.BufferGeometry>;
      const g = m.geometry.index ? m.geometry.toNonIndexed() : m.geometry;
      const a = g.getAttribute("position").array;
      const rows: string[] = [];
      for (let i = 0; i < a.length; i += 9)
        rows.push(
          Array.from(a.slice(i, i + 9))
            .map((v, j) => (v + m.position.getComponent(j % 3)).toFixed(5))
            .join(),
        );
      return rows;
    })
    .sort();

describe("exploded view", () => {
  it("keeps every triangle of the measured model once, with its own ID", () => {
    const { root, model } = open();
    const source = root.children.filter(
      (m) => m.userData.layer !== "hot_water",
    );
    const own = model.meshes.filter(
      (m) => !["beam", "ceiling"].includes(m.userData.layer),
    );
    expect(triangles(own)).toEqual(triangles(source));
    expect(model.parts.map((p) => p.id).sort()).toEqual(
      [
        "pad",
        "ped",
        "beam-1",
        "ceiling-1",
        "w1",
        "w2",
        "win",
        "R:F1",
        "d2",
        "SUPPLY-01",
        "DRAIN-01",
      ].sort(),
    );
    // Both segments of a pipe and both finishes of a window stay one part.
    const count = (id: string) =>
      model.parts.find((p) => p.id === id)!.pieces.length;
    expect(count("SUPPLY-01")).toBe(2);
    expect(count("win")).toBe(2);
    // The ownerless box is shown, and it has no invented name.
    const loose = model.meshes.filter(
      (m) =>
        m.geometry.getAttribute("position").count / 3 >
        m.userData.elementRanges.reduce((n, r) => n + r.count, 0),
    );
    expect(loose).toHaveLength(1);
    disposeExploded(model);
    disposeModel(root);
  });

  it("returns to the exact true positions at 0 percent in every mode", () => {
    const { model } = open();
    applyExplode(model, state({ amount: 0 }));
    const before = triangles(model.meshes);
    for (const mode of ["floor", "element", "systems"] as const) {
      for (const amount of [0.5, 1]) {
        applyExplode(model, state({ mode, amount }));
        expect(triangles(model.meshes)).not.toEqual(before);
        for (const m of model.meshes) {
          const { group, floor, rank } = m.userData;
          const full = explodeOffset(
            model,
            state({ mode }),
            group,
            floor,
            rank,
          );
          expect(m.position.distanceTo(full.multiplyScalar(amount))).toBe(0);
        }
      }
      applyExplode(model, state({ mode, amount: 0 }));
      expect(model.meshes.every((m) => m.position.length() === 0)).toBe(true);
      expect(triangles(model.meshes)).toEqual(before);
    }
  });

  it("pulls the parts of a stair apart in climbing order, by their own codes", () => {
    const s = sample();
    const parts = [
      ["st:FLIGHT-2", box(6, 6, 2, 1, 1, 2)],
      ["st:LANDING-TURN", box(5, 6, 1.4, 1, 1, 0.2)],
      ["st:FLIGHT-1", box(4, 6, 0.6, 1, 1, 1.2)],
    ] as const;
    const row = (id: string, start: number) => ({
      start,
      count: 12,
      id,
      category: "stair",
      floor_id: "f1",
    });
    s.surfaces.stair = parts.flatMap(([, faces]) => faces);
    s.element_ranges!.stair = parts.map(([id], i) => row(id, i * 12));
    s.surfaces.frame = [...s.surfaces.frame!, ...box(4, 6, 1, 0.1, 1, 0.9)];
    s.element_ranges!.frame!.push(row("st:FLIGHT-1:rail", 12));
    s.part_marks = { "st:FLIGHT-1": { mark: "ST1-FLIGHT-1" } };
    const root = buildModel(s);
    const model = buildExploded(s, root);
    const lift = (mode: ExplodeState["mode"], id: string) => {
      applyExplode(model, state({ mode }));
      return model.parts.find((p) => p.id === id)!.pieces[0]!.mesh.position.z;
    };
    const order = ["FLIGHT-1", "LANDING-TURN", "FLIGHT-2", "FLIGHT-1:rail"];
    const heights = order.map((id) => lift("element", "st:" + id));
    expect(heights).toEqual([...heights].sort((a, b) => a - b));
    expect(new Set(heights).size).toBe(4);
    // One storey stays together in the other modes.
    for (const mode of ["floor", "systems"] as const)
      expect(new Set(order.map((id) => lift(mode, "st:" + id))).size).toBe(1);
    disposeExploded(model);
    disposeModel(root);
  });

  it("moves storeys, elements and systems apart as each mode says", () => {
    const { model } = open();
    const at = (
      mode: ExplodeState["mode"],
      group: (typeof partGroups)[number],
      floor: string,
      groups = state().groups,
    ) => explodeOffset(model, { mode, groups }, group, floor);
    expect(at("floor", "wall", "f1").z).toBe(0);
    expect(at("floor", "wall", "f2").z).toBeGreaterThan(model.unit);
    expect(at("floor", "wall", "f2")).toEqual(at("floor", "water", "f2"));
    expect(at("floor", "base", "f1").z).toBeLessThan(0);
    const order = (
      ["beam", "slab", "column", "wall", "ceiling", "roof"] as const
    ).map((g) => at("element", g, "f1").z);
    expect(order).toEqual([...order].sort((a, b) => a - b));
    expect(new Set(order).size).toBe(order.length);
    expect(at("systems", "wall", "f2").length()).toBe(0);
    const pulled = (["electrical", "communication", "water"] as const).map(
      (g) => at("systems", g, "f1").x,
    );
    expect(pulled[0]).toBeGreaterThan(0);
    expect(pulled[1]).toBe(-pulled[0]!);
    expect(pulled[2]).toBe(2 * pulled[0]!);
    // A hidden system leaves no gap for the next one.
    expect(at("systems", "water", "f1", new Set(["water"])).x).toBe(pulled[0]);
  });

  it("filters one storey and one group without losing or repeating a part", () => {
    const { model } = open();
    const seen = (over: Partial<ExplodeState>) =>
      model.parts.filter((p) => isShown(state(over), p)).map((p) => p.id);
    expect([...seen({ floor: "f1" }), ...seen({ floor: "f2" })].sort()).toEqual(
      seen({}).sort(),
    );
    expect(seen({ floor: "f2" }).sort()).toEqual(
      ["w2", "R:F1", "d2", "SUPPLY-01"].sort(),
    );
    expect(seen({ groups: new Set(["wall"]) })).toEqual(["w1", "w2"]);
    expect(seen({ wall: "down" })).not.toContain("win");
    applyExplode(model, state({ floor: "f2" }));
    expect(
      model.meshes.every((m) => m.visible === (m.userData.floor === "f2")),
    ).toBe(true);
  });

  it("cuts a moved part at its true coordinate", () => {
    const { model } = open();
    const wall = model.meshes.find(
      (m) => m.userData.group === "wall" && m.userData.floor === "f2",
    )!;
    for (const amount of [0, 0.5, 1]) {
      applyExplode(
        model,
        state({ amount, section: true, cut: 1, wall: "cutaway" }),
      );
      const kept = (x: number, z: number) =>
        filterSectionHits(
          [{ point: new THREE.Vector3(x, 1, z).add(wall.position) }],
          wall.material.clippingPlanes!,
        ).length;
      expect([kept(0.96, 4.4), kept(1.04, 4.4), kept(0.96, 4.5)]).toEqual([
        1, 0, 0,
      ]);
    }
  });

  it("highlights only the chosen part, at its present shift", () => {
    const { model } = open();
    applyExplode(model, state());
    const part = findPart(model, { id: "w2", category: "wall" })!;
    const mark = buildHighlight(part);
    expect(mark.geometry.getAttribute("position").count).toBe(36);
    const shown = new THREE.Box3().setFromObject(mark);
    const truth = part.box.clone().translate(part.pieces[0]!.mesh.position);
    expect(shown.min.distanceTo(truth.min)).toBeLessThan(1e-5);
    expect(findPart(model, { id: "other" })).toBeUndefined();
  });

  it("frames everything again from the same side", () => {
    const { model } = open();
    const toward = new THREE.Vector3(-0.68, -0.85, 0.67).normalize();
    const near = fitCamera(
      explodedBox(model, state({ amount: 0 })),
      toward,
      1.5,
      30,
    );
    const far = fitCamera(explodedBox(model, state()), toward, 1.5, 30);
    expect(far.distance).toBeGreaterThan(near.distance);
    const back = far.position.clone().sub(far.target).normalize();
    expect(back.distanceTo(toward)).toBeLessThan(1e-9);
    // Switching a wall off keeps the picture still.
    expect(
      explodedBox(model, state({ groups: new Set(partGroups.slice(1)) })),
    ).toEqual(explodedBox(model, state()));
  });

  it("frees every geometry and material", () => {
    const { model } = open();
    let freed = 0;
    for (const m of model.meshes) {
      m.geometry.addEventListener("dispose", () => freed++);
      m.material.addEventListener("dispose", () => freed++);
    }
    disposeExploded(model);
    expect(freed).toBe(2 * model.meshes.length);
  });
});

describe("labels", () => {
  it.each([
    [900, 700],
    [374, 480],
  ])("never cover each other at %i by %i", (width, height) => {
    const sources = Array.from({ length: 60 }, (_, i) => ({
      key: "k" + i,
      title: "t" + i,
      detail: "d",
      points: [
        { x: width / 2 - 40, y: (i * 37) % height },
        { x: width / 2 + 40, y: (i * 37) % height },
      ],
    }));
    const { labels, hidden } = layoutLabels(sources, width, height);
    expect(labels.length + hidden).toBe(60);
    expect(hidden).toBeGreaterThan(0);
    for (const [i, a] of labels.entries()) {
      expect(a.y).toBeGreaterThanOrEqual(0);
      expect(a.y + a.height).toBeLessThanOrEqual(height);
      expect(a.x).toBeGreaterThanOrEqual(0);
      expect(a.x + a.width).toBeLessThanOrEqual(width);
      for (const b of labels.slice(i + 1))
        expect(
          a.x + a.width <= b.x ||
            b.x + b.width <= a.x ||
            a.y + a.height <= b.y ||
            b.y + b.height <= a.y,
        ).toBe(true);
    }
  });
});

describe("quantities", () => {
  it("reads the takeoff by storey and never adds a house total twice", () => {
    const s = sample();
    const value = (
      group: (typeof partGroups)[number],
      name: string,
      floor?: string,
    ) => groupQuantities(s, group, floor).find((q) => q.name === name);
    expect(value("wall", "ก่ออิฐ")?.value).toBe(17);
    expect(value("wall", "ก่ออิฐ", "f1")).toMatchObject({
      value: 10,
      scope: "floor",
      unit: "ตร.ม.",
    });
    expect(value("wall", "ก่ออิฐ", "f2")?.value).toBe(7);
    expect(value("beam", "คอนกรีต", "f1")?.value).toBe(0.32);
    expect(value("beam", "คอนกรีต", "f2")).toBeUndefined();
    // No storey is named for these rows, so they stay a total of the house.
    expect(value("beam", "เหล็กเสริม", "f1")?.scope).toBe("house");
    expect(value("opening", "หน้าต่าง", "f1")?.scope).toBe("house");
    expect(unplacedLines(s)).toBe(1);
  });

  it("says that a value waits instead of counting what is drawn", () => {
    const s = sample();
    expect(printQuantities(groupQuantities(s, "ceiling"))).toBe(
      pendingQuantity,
    );
    // One pipe has no length, so the group has no sum.
    expect(groupQuantities(s, "drain")).toEqual([]);
    expect(groupQuantities(s, "water")[0]?.value).toBe(2.5);
    delete s.takeoff;
    expect(groupQuantities(s, "wall")).toEqual([]);
    expect(printQuantities(groupQuantities(s, "base"))).toBe(pendingQuantity);
  });

  it("gives one part its own row only when the code names it alone", () => {
    const { s, model } = open();
    const own = (id: string) =>
      partQuantities(s, model.parts.find((p) => p.id === id)!);
    expect(own("pad")?.[0]?.value).toBe(0.4);
    expect(own("ped")?.[0]?.value).toBe(0.024);
    expect(own("beam-1")?.[0]?.value).toBe(0.32);
    expect(own("SUPPLY-01")?.[0]?.value).toBe(2.5);
    expect(own("DRAIN-01")).toBeNull();
    expect(own("w1")).toBeNull();
    s.takeoff!.members.push({ ...s.takeoff!.members[2]! });
    expect(own("beam-1")).toBeNull();
  });
});
