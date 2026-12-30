import { describe, it, expect } from "vitest";
import * as THREE from "three";
import { exteriorBounds, houseCamera, views, type View } from "./camera";
import {
  describeFixture,
  describePart,
  describePipe,
  validateScene,
  filterSectionHits,
  type Scene,
} from "./scene";
import {
  metricBox,
  pipeTints,
  siteNodeGeometry,
  metricCylinder,
  applyView,
  buildModel,
  clickedHit,
  disposeModel,
  resolvePickedElement,
} from "./model";

function sample(): Scene {
  return {
    project_id: "p",
    lineage: { design_run_id: "r", spec_id: "s" },
    schema: "scaffold.bim_3d_scene/1",
    units: "m",
    walls: [],
    storeys: [{ id: "f", floor_number: 1, elevation_m: 0 }],
    foundations: [],
    pedestals: [],
    surfaces: {
      wall_ext: [0, 0, 0, 1, 0, 0, 1, 1, 1],
      "roof/frame": [0, 0, 2, 1, 0, 2, 1, 1, 3],
    },
    layers: {
      power: [
        { id: "d", floor_id: "f", x_m: 1, y_m: 2, z_m: 0, label: "outlet" },
      ],
      lighting: [
        { id: "u", floor_id: "f", x_m: 2, y_m: 4, z_m: null, label: "pending" },
      ],
      fixtures: [],
      schematic_ids: [],
      missing_z: 2,
      xy: [
        {
          id: "plan",
          floor_id: "f",
          dn_mm: 50,
          system: "vent",
          points: [
            [0, 1, null],
            [2, 3, null],
          ],
        },
      ],
      xyz: [
        {
          id: "axis",
          floor_id: "f",
          dn_mm: 50,
          system: "vent",
          points: [
            [0, 1, 0],
            [2, 3, -0.1],
          ],
        },
      ],
    },
  };
}

describe("3D coordination", () => {
  it("isolates site pipes and conduit legs, keeps one ID through bends and rejects stale lengths", () => {
    const s = sample();
    s.layers.site_nodes = ["CW-01", "WM-01"].map((id, i) => ({
      id,
      name: id,
      floor_id: "f",
      x_m: 0,
      y_m: i,
      level_m: -0.3,
    }));
    s.layers.site_routes = [
      {
        id: "SW-01",
        floor_id: "f",
        system: "supply",
        from: "CW-01",
        to: "WM-01",
        length_m: 1,
        dn_mm: 25,
        points: [
          [0, 0, -0.3],
          [0, 1, -0.3],
        ],
      },
    ];
    s.layers.conduits = [
      {
        id: "C-01:1",
        floor_id: "f",
        layer: "power",
        circuit_id: "C-01",
        conductors: 3,
        from: "LP-1",
        to: "JB-01-1",
        length_m: 2,
        dn_mm: 20,
        points: [
          [0, 0, 1],
          [0, 0, 2],
          [1, 0, 2],
        ],
      },
    ];
    const root = buildModel(validateScene(s, "p", "r"));
    const opts = {
      wall: "up" as const,
      section: false,
      level: 0,
      cut: 0,
      lighting: false,
      power: false,
      sanitary: false,
      roof: true,
    };
    applyView(root, { ...opts, site: true });
    const legs = root.children.filter((m) => m.name === "C-01:1");
    expect(legs).toHaveLength(2);
    expect(legs.every((m) => !m.visible)).toBe(true);
    expect(root.getObjectByName("SW-01")?.visible).toBe(true);
    applyView(root, { ...opts, conduits: true });
    expect(root.getObjectByName("SW-01")?.visible).toBe(false);
    for (const object of legs) {
      expect(object.visible).toBe(true);
      expect(resolvePickedElement({ object })).toMatchObject({
        id: "C-01:1",
        category: "conduits",
        floor_id: "f",
      });
    }
    disposeModel(root);
    s.layers.site_routes[0]!.length_m = 3;
    expect(() => validateScene(s, "p", "r")).toThrow();
  });
  it("draws a site body at its frozen size and colours each pipe system", () => {
    const size = (geometry: THREE.BufferGeometry) => {
      geometry.computeBoundingBox();
      const { min, max } = geometry.boundingBox!;
      return max.clone().sub(min).toArray();
    };
    const node = { id: "ST-01", name: "ST-01", floor_id: "f", x_m: 1, y_m: 2 };
    const tank = siteNodeGeometry({
      ...node,
      level_m: -0.5,
      diameter_m: 1.5,
      top_m: -0.2,
      bottom_m: -2,
    });
    size(tank).forEach((v, i) => expect(v).toBeCloseTo([1.5, 1.5, 1.8][i]!, 1));
    expect(tank.boundingBox!.max.z).toBeCloseTo(-0.2);
    const chamber = siteNodeGeometry({ ...node, level_m: -0.6, side_m: 0.6 });
    size(chamber).forEach((v, i) =>
      expect(v).toBeCloseTo([0.6, 0.6, 0.7][i]!, 5),
    );
    const point = siteNodeGeometry({ ...node, level_m: 0 });
    expect(size(point)[2]).toBeCloseTo(0.16);
    expect(new Set(Object.values(pipeTints)).size).toBe(5);
    expect(pipeTints.storm).toBeTruthy();
  });
  it("shows an outdoor unit at its catalogue size with its pipes on one switch", () => {
    const s = sample();
    s.layers.cooling_units = [
      {
        id: "CU-01",
        model: "RKM09",
        room_id: "bed",
        floor_id: "f",
        x_m: 5,
        y_m: 1,
        z_m: 0.1,
        height_m: 0.55,
        footprint_m: [
          [4.8, 0.6],
          [5.2, 0.6],
          [5.2, 1.4],
          [4.8, 1.4],
        ],
      },
    ];
    s.layers.cooling_routes = [
      {
        id: "CU-01:RF",
        unit_id: "CU-01",
        system: "refrigerant",
        floor_id: "f",
        from: "AC CU-01",
        to: "CU-01",
        dn_mm: 9.52,
        liquid_mm: 6.35,
        length_m: 2,
        points: [
          [3, 1, 0.3],
          [5, 1, 0.3],
        ],
      },
    ];
    const root = buildModel(validateScene(s, "p", "r"));
    const unit = root.getObjectByName("CU-01") as THREE.Mesh;
    const pipe = root.getObjectByName("CU-01:RF")!;
    unit.geometry.computeBoundingBox();
    const size = unit.geometry.boundingBox!.getSize(new THREE.Vector3());
    expect(size.x).toBeCloseTo(0.4);
    expect(size.y).toBeCloseTo(0.8);
    expect(size.z).toBeCloseTo(0.55);
    const view = {
      wall: "up" as const,
      section: false,
      level: 0,
      cut: 0,
      lighting: false,
      power: false,
      sanitary: false,
      roof: true,
    };
    applyView(root, view);
    expect([unit.visible, pipe.visible]).toEqual([false, false]);
    applyView(root, { ...view, cooling: true });
    expect([unit.visible, pipe.visible]).toEqual([true, true]);
    disposeModel(root);
    s.layers.cooling_routes[0]!.unit_id = "CU-02";
    expect(() => validateScene(s, "p", "r")).toThrow();
  });
  it("shows the rack, each data point and its conduit on one switch", () => {
    const s = sample();
    const spot = { room_id: "bed", floor_id: "f", y_m: 1, z_m: 1.8 };
    s.layers.communication_points = [
      { ...spot, id: "RK-01", kind: "rack", x_m: 1 },
      { ...spot, id: "CAM-01", kind: "cctv", x_m: 4 },
    ];
    s.layers.communication_routes = [
      {
        id: "CAM-01:CD",
        point_id: "CAM-01",
        system: "cctv",
        cables: 1,
        floor_id: "f",
        from: "RK-01",
        to: "CAM-01",
        dn_mm: 20,
        length_m: 3,
        points: [
          [1, 1, 1.8],
          [4, 1, 1.8],
        ],
      },
    ];
    const root = buildModel(validateScene(s, "p", "r"));
    const parts = ["RK-01", "CAM-01", "CAM-01:CD"].map(
      (id) => root.getObjectByName(id)!,
    );
    const view = {
      wall: "up" as const,
      section: false,
      level: 0,
      cut: 0,
      lighting: false,
      power: false,
      sanitary: false,
      roof: true,
    };
    applyView(root, view);
    expect(parts.map((part) => part.visible)).toEqual([false, false, false]);
    applyView(root, { ...view, communication: true });
    expect(parts.map((part) => part.visible)).toEqual([true, true, true]);
    disposeModel(root);
    // The provider's line comes from the road, not from the rack.
    s.layers.communication_points.push({
      ...spot,
      id: "NET-01",
      kind: "entry",
      x_m: 5,
    });
    s.layers.communication_routes.push({
      id: "NET-01:DROP",
      point_id: "NET-01",
      system: "entry",
      cables: 0,
      floor_id: "f",
      from: "ROAD",
      to: "NET-01",
      dn_mm: 5,
      length_m: 5,
      points: [
        [8, 1, 5.8],
        [5, 1, 1.8],
      ],
    });
    expect(() => validateScene(s, "p", "r")).not.toThrow();
    // One code for two parts would make a click name the wrong one.
    s.layers.communication_points.push({
      ...spot,
      id: "CAM-01",
      kind: "cctv",
      x_m: 6,
    });
    expect(() => validateScene(s, "p", "r")).toThrow();
    s.layers.communication_points.pop();
    s.layers.communication_routes[1]!.from = "elsewhere";
    expect(() => validateScene(s, "p", "r")).toThrow();
    s.layers.communication_routes.pop();
    s.layers.communication_routes[0]!.system = "wifi";
    expect(() => validateScene(s, "p", "r")).toThrow();
  });
  it("follows a house pipe from the model to the code in BOQ-SAN", () => {
    const s = sample();
    const pipe = s.layers.xyz[0]!;
    Object.assign(pipe, { length_m: 1.5, material: "PVC", slope: "1:50" });
    const root = buildModel(s);
    const view = {
      wall: "up" as const,
      section: false,
      level: 0,
      cut: 0,
      lighting: false,
      power: false,
      sanitary: true,
      roof: true,
    };
    const mesh = root.children.find((m) => m.name === pipe.id) as THREE.Mesh;
    const mat = mesh.material as THREE.MeshStandardMaterial;
    applyView(root, view);
    const plain = mat.color.getHexString();
    expect(resolvePickedElement({ object: mesh })).toMatchObject({
      id: pipe.id,
      category: "sanitary",
      floor_id: pipe.floor_id,
    });
    applyView(root, { ...view, focusRoute: pipe.id });
    expect(mat.color.getHexString()).not.toBe(plain);
    applyView(root, view);
    expect(mat.color.getHexString()).toBe(plain);
    expect(mat.opacity).toBe(1);
    const text = describePipe(s, pipe);
    for (const part of [pipe.id, "PVC", "1.500 ม.", "ลาด 1:50"])
      expect(text).toContain(part);
    expect(describePipe(s, { ...pipe, mark: "R01-02-DR-01" })).toContain(
      `R01-02-DR-01 (${pipe.id})`,
    );
    disposeModel(root);
  });
  it("names a picked part as the drawings and the quantity books do", () => {
    const s = {
      part_marks: {
        a: { mark: "D203", type: "D02" },
        b: { mark: "C-A1" },
      },
    } as unknown as Scene;
    expect(describePart(s, { id: "a", category: "door" })).toBe(
      "ประตู D203 · แบบ D02 · ดูใน A-11, A-24, BOQ-DW",
    );
    expect(describePart(s, { id: "b", category: "column" })).toContain(
      "เสา C-A1",
    );
    expect(describePart(s, { id: "b", category: "wall" })).toBeNull();
    expect(describePart(s, { id: "c", category: "door" })).toBeNull();
    expect(describePart({} as Scene, { id: "a" })).toBeNull();
  });
  it("tells a pedestal from its footing on one layer switch", () => {
    const s = sample();
    s.foundations = [
      {
        id: "pad",
        code: "PC4",
        center_m: [3, 4],
        top_z_m: -1,
        depth_m: 0.4,
        width_m: 0.7,
        length_m: 0.7,
      },
    ];
    const post = {
      floor_id: "f",
      x_m: 3,
      y_m: 4,
      z_bottom_m: -1,
      width_m: 0.25,
      depth_m: 0.25,
      height_m: 0.9,
    };
    s.pedestals = [
      { ...post, id: "ped-c", footing_code: "PC4" },
      { ...post, id: "post-st", x_m: 5, footing_code: "GB-09" },
      { ...post, id: "ped-old", x_m: 7 },
    ];
    s.part_marks = {
      pad: { mark: "PC4" },
      "ped-c": { mark: "PED-B-1" },
      "post-st": { mark: "ST1-P1" },
      "ped-old": { mark: "PED-C-1" },
    };
    const root = buildModel(s);
    const options = {
      wall: "up" as const,
      section: false,
      cut: 0,
      level: 0,
      roof: true,
      power: false,
      lighting: false,
      sanitary: false,
    };
    for (const [id, category, text] of [
      ["pad", "foundation", "ฐานราก PC4 · ดูใน C4"],
      ["ped-c", "pedestal", "ตอม่อ PED-B-1 · ตั้งบน PC4 · ดูใน REBAR"],
      ["post-st", "landing_post", "เสารับชานพัก ST1-P1 · ตั้งบน GB-09"],
      ["ped-old", "pedestal", "ตอม่อ PED-C-1 · ดูใน REBAR"],
    ] as const) {
      const object = root.getObjectByName(id)!;
      const picked = resolvePickedElement({ object });
      expect(picked).toMatchObject({ id, category, style: "foundation" });
      expect(describePart(s, picked)).toContain(text);
      applyView(root, { ...options, foundation: false });
      expect(object.visible).toBe(false);
      applyView(root, { ...options, foundation: true });
      expect(object.visible).toBe(true);
    }
    disposeModel(root);
  });
  it("frames all eight corners for either parking side and both viewport orientations", () => {
    const box = new THREE.Box3(
      new THREE.Vector3(2, 3, -0.2),
      new THREE.Vector3(12.5, 14, 8),
    );
    for (const aspect of [0.52, 1.65])
      for (const side of ["left", "right"] as const)
        for (const view of Object.keys(views) as View[]) {
          const { position, target } = houseCamera(box, side, view, aspect, 30);
          if (view === "cover") {
            expect(position.y).toBeLessThan(box.min.y);
            expect(position.x < target.x).toBe(side === "left");
          }
          const cam = new THREE.PerspectiveCamera(30, aspect, 0.03, 2000);
          cam.position.copy(position);
          cam.up.set(0, 0, 1);
          cam.lookAt(target);
          cam.updateMatrixWorld();
          for (const x of [box.min.x, box.max.x])
            for (const y of [box.min.y, box.max.y])
              for (const z of [box.min.z, box.max.z]) {
                const p = new THREE.Vector3(x, y, z).project(cam);
                expect(Math.abs(p.x)).toBeLessThan(0.92);
                expect(Math.abs(p.y)).toBeLessThan(0.84);
                expect(Math.abs(p.z)).toBeLessThan(1);
              }
        }
  });
  it("switches finish in place without refitting to foundations or losing selection", () => {
    const s = sample();
    s.foundations = [
      {
        id: "pad",
        center_m: [3, 4],
        top_z_m: -1,
        depth_m: 1,
        width_m: 2,
        length_m: 2,
      },
    ];
    s.element_ranges = { wall_ext: [{ start: 0, count: 1, id: "w" }] };
    expect(exteriorBounds(s).min.z).toBe(0);
    const root = buildModel(s);
    const wall = root.children[0] as THREE.Mesh<
      THREE.BufferGeometry,
      THREE.MeshStandardMaterial
    >;
    const geo = wall.geometry;
    const options = {
      wall: "up" as const,
      section: false,
      cut: 0,
      level: 0,
      roof: true,
      power: false,
      lighting: false,
      sanitary: false,
      foundation: false,
    };
    applyView(root, options);
    const original = wall.material.color.getHex();
    expect(root.getObjectByName("pad")?.visible).toBe(false);
    applyView(root, { ...options, neutral: true, foundation: true });
    expect(wall.material.color.getHex()).not.toBe(original);
    expect(wall.geometry).toBe(geo);
    expect(root.getObjectByName("pad")?.visible).toBe(true);
    expect(resolvePickedElement({ object: wall, faceIndex: 0 })?.id).toBe("w");
    applyView(root, options);
    expect(wall.material.color.getHex()).toBe(original);
    disposeModel(root);
  });
  it("shows a lintel at its true size only when the walls do not cover it", () => {
    const s = sample();
    s.lintels = [
      {
        id: "lintel:d",
        kind: "lintel",
        floor_id: "f",
        start_m: [2, 1],
        end_m: [2, 2.5],
        length_m: 1.5,
        width_m: 0.1,
        height_m: 0.2,
        z_bottom_m: 2,
      },
    ];
    s.part_marks = { "lintel:d": { mark: "L1 · D101" } };
    const root = buildModel(s);
    const part = root.getObjectByName("lintel:d") as THREE.Mesh;
    const box = new THREE.Box3().setFromObject(part);
    [1.95, 1, 2].forEach((v, i) =>
      expect(box.min.getComponent(i)).toBeCloseTo(v),
    );
    [2.05, 2.5, 2.2].forEach((v, i) =>
      expect(box.max.getComponent(i)).toBeCloseTo(v),
    );
    const options = {
      section: false,
      level: 0,
      cut: 0,
      lighting: false,
      power: false,
      sanitary: false,
      roof: true,
    };
    for (const [wall, seen] of [
      ["up", false],
      ["cutaway", false],
      ["down", true],
      ["translucent", true],
    ] as const) {
      applyView(root, { ...options, wall });
      expect(part.visible).toBe(seen);
      expect((part.material as THREE.MeshStandardMaterial).opacity).toBe(1);
    }
    expect(describePart(s, resolvePickedElement({ object: part }))).toBe(
      "ทับหลัง L1 · D101 · ดูใน A-24",
    );
    disposeModel(root);
  });
  it("picks the lintel, not the wall that shares its faces", () => {
    const s = sample();
    const wall = metricBox([2, 2, 1.5], [0.1, 3, 3]).toNonIndexed();
    s.surfaces = { wall_ext: Array.from(wall.getAttribute("position").array) };
    s.layers.xy = [];
    s.layers.xyz = [];
    s.lintels = [
      {
        id: "lintel:d",
        kind: "lintel",
        floor_id: "f",
        start_m: [2, 1],
        end_m: [2, 2.5],
        length_m: 1.5,
        width_m: 0.1,
        height_m: 0.2,
        z_bottom_m: 2,
      },
    ];
    const root = buildModel(s);
    root.updateMatrixWorld(true);
    const ray = new THREE.Raycaster();
    for (let i = 0; i < 40; i++) {
      const from = root.localToWorld(
        new THREE.Vector3(
          7 + (i % 5) * 0.73,
          -1 + i * 0.17,
          3 + (i % 7) * 0.61,
        ),
      );
      const to = root.localToWorld(
        new THREE.Vector3(2.05, 1.1 + (i % 9) * 0.15, 2.03 + (i % 4) * 0.04),
      );
      ray.set(from, to.sub(from).normalize());
      const hit = clickedHit(ray.intersectObjects(root.children, false));
      expect(resolvePickedElement(hit!)?.id).toBe("lintel:d");
    }
    disposeModel(root);
  });
  it("rejects overlapping, unordered and anonymous face ranges", () => {
    const s = sample();
    const a = { start: 0, count: 1, id: "w1" };
    const b = { start: 1, count: 1, id: "w2" };
    s.surfaces.wall_ext = [...s.surfaces.wall_ext!, ...s.surfaces.wall_ext!];
    for (const ranges of [
      [a, { ...b, start: 0 }],
      [b, a],
      [{ ...a, id: " " }],
      [{ ...a, count: 2 }, b],
    ]) {
      s.element_ranges = { wall_ext: ranges };
      expect(() => validateScene(s, "p", "r")).toThrow();
    }
  });
  it("keeps only sourced heights, including a measured zero", () => {
    const s = sample(),
      copy = structuredClone(s);
    const g = buildModel(validateScene(s, "p", "r"));
    expect(g.children.map((o) => o.name)).toEqual([
      "wall_ext",
      "roof/frame",
      "d",
      "axis",
    ]);
    expect(s).toEqual(copy);
    disposeModel(g);
  });
  it("rejects wrong lineage, invalid meshes and missing XYZ", () => {
    const s = sample();
    expect(() => validateScene(s, "other", "r")).toThrow();
    expect(() => validateScene(s, "p", "other")).toThrow();
    expect(() =>
      validateScene({ ...s, surfaces: { wall: [0, 1] } }, "p", "r"),
    ).toThrow();
    s.layers.xyz[0]!.points[0]![2] = NaN;
    expect(() => validateScene(s, "p", "r")).toThrow();
  });
  it("resolves metric extents for boxes and nonvertical axes", () => {
    const b = metricBox([1, 2, 3], [2, 4, 6]);
    b.computeBoundingBox();
    expect(b.boundingBox?.max.toArray()).toEqual([2, 4, 6]);
    const c = metricCylinder([1, 2, 3], [4, 2, 3], 0.05);
    c.computeBoundingBox();
    expect(c.boundingBox?.max.x).toBeCloseTo(4);
    expect(c.boundingBox?.max.z).toBeCloseTo(3.05);
    expect(() => metricCylinder([0, 1, 2], [0, 1, 2], 1)).toThrow();
    expect(() => metricBox([1, 2, 3], [2, 4, -6])).toThrow();
    b.dispose();
    c.dispose();
  });
  it("ignores clipped intersections and restores hidden layers", () => {
    const g = buildModel(sample());
    const wall = g.children[0] as THREE.Mesh<
      THREE.BufferGeometry,
      THREE.MeshStandardMaterial
    >;
    const options = {
      section: true,
      cut: 1,
      level: 0,
      power: false,
      lighting: false,
      sanitary: true,
      roof: false,
    };
    applyView(g, { ...options, wall: "cutaway" });
    const hits = [
      new THREE.Vector3(2, 0, 1),
      new THREE.Vector3(1, 2, 2),
      new THREE.Vector3(1, 0, 1),
    ].map((point) => ({ point }));
    expect(filterSectionHits(hits, wall.material.clippingPlanes!)).toEqual([
      hits[2],
    ]);
    expect(g.children.map((m) => m.visible)).toEqual([
      true,
      false,
      false,
      true,
    ]);
    applyView(g, { ...options, wall: "down" });
    expect(wall.visible).toBe(false);
    applyView(g, { ...options, wall: "translucent" });
    expect(wall.material.opacity).toBeLessThan(1);
    applyView(g, {
      ...options,
      wall: "up",
      section: false,
      power: true,
      roof: true,
    });
    expect(wall.material.clippingPlanes).toEqual([]);
    expect(g.children.every((m) => m.visible)).toBe(true);
    disposeModel(g);
  });
  it("resolves distinct BIM IDs from merged surface ranges", () => {
    const s = sample();
    const wallSouth = [0, 0, 0, 1, 0, 0, 1, 0, 2];
    const wallNorth = [0, 4, 0, 1, 4, 0, 1, 4, 2];
    s.surfaces.wall_ext = [...wallSouth, ...wallNorth];
    s.element_ranges = {
      wall_ext: [
        {
          start: 0,
          count: 1,
          id: "wall-south",
          category: "wall",
          floor_id: "f",
        },
        {
          start: 1,
          count: 1,
          id: "wall-north",
          category: "wall",
          floor_id: "f",
        },
      ],
    };
    const g = buildModel(validateScene(s, "p", "r"));
    const wallMesh = g.children[0]!;
    expect(resolvePickedElement({ object: wallMesh, faceIndex: 0 })).toEqual({
      id: "wall-south",
      category: "wall",
      floor_id: "f",
      style: "wall_ext",
    });
    expect(resolvePickedElement({ object: wallMesh, faceIndex: 1 })).toEqual({
      id: "wall-north",
      category: "wall",
      floor_id: "f",
      style: "wall_ext",
    });
    const outletMesh = g.children.find((m) => m.name === "d")!;
    const outletPick = resolvePickedElement({
      object: outletMesh,
      faceIndex: 0,
    });
    expect(outletPick?.id).toBe("d");
    disposeModel(g);

    const legacy = buildModel(validateScene(sample(), "p", "r"));
    const legacyMesh = legacy.children[0]!;
    const legacyPick = resolvePickedElement({
      object: legacyMesh,
      faceIndex: 0,
    });
    expect(legacyPick).toBeNull();
    disposeModel(legacy);

    const bad = {
      ...s,
      element_ranges: {
        wall_ext: [{ start: 0, count: 5, id: "wall-overflow" }],
      },
    };
    expect(() => validateScene(bad, "p", "r")).toThrow();
  });
  it("names a picked fixture with its tag, size and status", () => {
    const s = sample();
    // Two boxes of one toilet share one ID.
    s.surfaces.furn_ceramic = [
      ...[0, 0, 0, 1, 0, 0, 1, 1, 0],
      ...[0, 1, 0, 1, 1, 0, 1, 1, 1],
    ];
    const part = { id: "FX-1", category: "sanitary_fixture", floor_id: "f" };
    s.element_ranges = { furn_ceramic: [{ start: 0, count: 2, ...part }] };
    s.layers.fixtures = [
      {
        id: "FX-1",
        floor_id: "f",
        x_m: 0.187,
        y_m: 0.4,
        tag: "L01-WC-01",
        model: "2531SC-WT-0",
        shape_status: "PRODUCT_SIZE",
        body_m: [0, 0, 0, 0.374, 0.74, 0.73],
      },
      { id: "FX-2", floor_id: "f", x_m: 1, y_m: 1 },
    ];
    const g = buildModel(validateScene(s, "p", "r"));
    const mesh = g.children.find((m) => m.name === "furn_ceramic")!;
    for (const faceIndex of [0, 1])
      expect(resolvePickedElement({ object: mesh, faceIndex })?.id).toBe(
        "FX-1",
      );
    disposeModel(g);
    expect(describeFixture(s, "FX-1")).toBe(
      "L01-WC-01 · 2531SC-WT-0 · 374×740×730 มม. · ขนาดตามรุ่น",
    );
    // A run from before this record still opens and shows no invented size.
    expect(describeFixture(s, "FX-2")).toBeNull();
    s.layers.fixtures[0]!.clearances = {
      wet_zone_review: true,
      dry_entry_widths_mm: [750, 350],
      dry_entry_target_mm: 600,
    };
    expect(describeFixture(s, "FX-1")).toContain(
      "ทบทวนโซนเปียก ทางแห้ง 350 มม. เป้าร่าง 600 มม.",
    );
    s.layers.fixtures[0]!.clearances = { wet_zone_review: true };
    expect(describeFixture(s, "FX-1")).toContain("ทบทวนโซนเปียก");
    s.layers.fixtures[0]!.model = null;
    s.layers.fixtures[0]!.shape_status = "ASSUMED_BOX";
    expect(describeFixture(s, "FX-1")).toContain("กล่องขนาดสมมติ");
    s.layers.fixtures[0]!.body_m = [0, 0, 0, 0.374, 0.74, 0];
    expect(() => validateScene(s, "p", "r")).toThrow();
  });
  it("shows only the hot-water study that the owner picks", () => {
    const s = sample();
    s.layers.hot_water = {
      multipoint: [
        {
          id: "HOT-A",
          dn_mm: 20,
          points: [
            [0, 0, 1],
            [1, 0, 1],
          ],
        },
      ],
      central: [
        {
          id: "HOT-B",
          dn_mm: 32,
          points: [
            [0, 0, 2],
            [1, 0, 2],
          ],
        },
      ],
    };
    const g = buildModel(validateScene(s, "p", "r"));
    const shown = (hot: string, sanitary = true) => {
      applyView(g, {
        wall: "up",
        section: false,
        cut: 0,
        level: 0,
        roof: true,
        power: false,
        lighting: false,
        sanitary,
        hot,
      });
      return g.children
        .filter((m) => m.name.startsWith("HOT-") && m.visible)
        .map((m) => m.name);
    };
    expect(shown("")).toEqual([]);
    expect(shown("central")).toEqual(["HOT-B"]);
    expect(shown("multipoint")).toEqual(["HOT-A"]);
    expect(shown("central", false)).toEqual([]);
    disposeModel(g);
    const exported = buildModel(s, false);
    expect(exported.children.some((m) => m.name.startsWith("HOT-"))).toBe(
      false,
    );
    disposeModel(exported);
  });
  it("keeps clay tonal separation across wall, frame, and door", () => {
    const s = sample();
    s.surfaces.frame = [0, 0, 0, 0.1, 0, 0, 0.1, 0, 2];
    s.surfaces.door_leaf = [0.1, 0, 0, 1, 0, 0, 1, 0, 2];
    const g = buildModel(validateScene(s, "p", "r"));
    const wall = g.children.find((m) => m.name === "wall_ext") as THREE.Mesh<
      THREE.BufferGeometry,
      THREE.MeshStandardMaterial
    >;
    const frame = g.children.find((m) => m.name === "frame") as THREE.Mesh<
      THREE.BufferGeometry,
      THREE.MeshStandardMaterial
    >;
    const door = g.children.find((m) => m.name === "door_leaf") as THREE.Mesh<
      THREE.BufferGeometry,
      THREE.MeshStandardMaterial
    >;
    const opts = {
      wall: "up" as const,
      section: false,
      cut: 0,
      level: 0,
      roof: true,
      power: false,
      lighting: false,
      sanitary: false,
    };
    applyView(g, opts);
    const origWall = wall.material.color.getHex();
    const origFrame = frame.material.color.getHex();
    const origDoor = door.material.color.getHex();
    applyView(g, { ...opts, neutral: true });
    const clayWall = wall.material.color.getHex();
    const clayFrame = frame.material.color.getHex();
    const clayDoor = door.material.color.getHex();
    expect(clayWall).not.toBe(clayFrame);
    expect(clayWall).not.toBe(clayDoor);
    expect(clayFrame).not.toBe(clayDoor);
    applyView(g, opts);
    expect(wall.material.color.getHex()).toBe(origWall);
    expect(frame.material.color.getHex()).toBe(origFrame);
    expect(door.material.color.getHex()).toBe(origDoor);
    disposeModel(g);
  });
});
