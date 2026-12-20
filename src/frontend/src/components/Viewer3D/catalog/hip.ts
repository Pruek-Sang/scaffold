import * as THREE from "three";
import type { Scene } from "../scene";
import { Kit, type P2, type P3, type Style } from "./kit";
import {
  Leaves,
  belt,
  boundary,
  car,
  fanPalm,
  frangipani,
  hedge,
  lawnBlades,
  tree,
} from "./garden";
import {
  block,
  downlight,
  glazing,
  holesFor,
  panelDoor,
  rect,
  finish,
  roomBehind,
  sideOpenings,
  surroundings,
  wallLamp,
  wallWith,
  type Rect,
  type Surroundings,
  type Wall,
} from "./parts";

// Proportions read from the catalogue photograph of SC-2F-HIP by single view perspective.
// X runs from the carport to the porch wing, Y from the garage front to the back, Z from the drive.
const scale = 0.93;
const garage = { post: 0.58, right: 6.27, back: 6.1, beam: 3.18 };
const bay = { left: 6.27, right: 9.07 };
const wing = { left: 9.07, right: 14.85, front: -1.25, beam: 3.06 };
const back = 10.05;
const upper = 3.92;
const bedroom = { left: 2.5, front: 2.65 };
const soffit = 6.52;
const eave = 6.76;
const slope = 0.577;
// Three hips share one eave level and pitch. The highest surface wins where they meet.
const hips: Rect[] = [
  [1.45, 1.55, 15.95, 11.15],
  [5.3, -1.0, 14.7, 11.05],
  [8.2, -2.35, 15.93, 10.95],
];

export const hipCamera = {
  eye: [-0.08 * scale, -19.35 * scale, 2.36 * scale] as P3,
  heading: 19.8,
  tilt: 4.5,
  spread: 672 / 1230,
};
export const hipSize = {
  width: wing.right * scale,
  depth: back * scale,
  height: 9.6 * scale,
};

export function buildHip(s: Scene) {
  const kit = new Kit("hip");
  groundFloor(kit, s);
  upperFloor(kit, s);
  stairHall(kit);
  balcony(kit);
  porch(kit);
  roof(kit);
  const around = surroundings({ left: -4.2, right: 20.4, rear: 12.4 });
  site(kit, around);
  const group = kit.build();
  group.add(...finish(around));
  group.scale.setScalar(scale);
  return group;
}

function pier(kit: Kit, [a, b, c, d]: Rect, top: number) {
  kit.box("base", [a - 0.015, b - 0.015, -0.1], [c + 0.015, d + 0.015, 0.5]);
  kit.box("taupe", [a, b, 0.4], [c, d, top]);
}

const stair = { hole: [6.78, 2.14, 8.6, 6.1] as Rect };

function groundFloor(kit: Kit, s: Scene) {
  const openings = sideOpenings(s, 0);
  const left: Wall = { plane: "yz", face: 0, out: -1 };
  const right: Wall = { plane: "yz", face: wing.right, out: 1 };
  const rear: Wall = { plane: "xz", face: back, out: 1 };
  const front: Wall = { plane: "xz", face: 0, out: -1 };
  // Carport portal.
  pier(kit, [0, 0, garage.post, 0.55], upper - 0.2);
  kit.box("taupe", [0, 0.0, garage.beam], [bay.left + 0.05, 0.45, upper - 0.1]);
  kit.box("taupe", [0, 0.0, garage.beam], [0.4, 3.0, upper - 0.1]);
  kit.box(
    "trim",
    [garage.post, 0.04, garage.beam - 0.08],
    [bay.left, 0.4, garage.beam + 0.015],
  );
  kit.box(
    "soffit",
    [0.2, 0.4, garage.beam + 0.05],
    [bay.left, garage.back, garage.beam + 0.1],
  );
  for (const x of [1.7, 3.4, 5.1])
    for (const y of [1.6, 4]) downlight(kit, x, y, garage.beam + 0.05);
  // Garage shell.
  const inner: Wall = { plane: "xz", face: garage.back, out: -1 };
  block(kit, "taupe", inner, [0, 0.4, bay.left, upper - 0.2], 0, -0.16);
  block(kit, "base", inner, [0, -0.1, bay.left, 0.5], 0.015, -0.16);
  const side: Wall = { plane: "yz", face: bay.left, out: -1 };
  const leaf: Rect = [4.35, 0.12, 5.3, 2.35];
  wallWith(kit, "taupe", side, rect([0, 0.1, garage.back, upper - 0.1]), [
    leaf,
  ]);
  block(kit, "base", side, [0, -0.1, leaf[0], 0.5], 0.015, -0.1);
  block(kit, "base", side, [leaf[2], -0.1, garage.back, 0.5], 0.015, -0.1);
  panelDoor(kit, side, leaf, "teak", "low", true);
  const sideHoles = holesFor(openings, "left", 3.2, back, 0.1, 2.9);
  wallWith(kit, "taupe", left, rect([2.4, 0.1, back, upper - 0.1]), sideHoles);
  block(kit, "base", left, [2.4, -0.1, back, 0.5], 0.015, -0.1);
  // Bay front below the stair window.
  wallWith(kit, "taupe", front, rect([bay.left, 0.1, bay.right, upper]), [
    [stair.hole[0], stair.hole[1], stair.hole[2], upper - 0.0005],
  ]);
  block(kit, "base", front, [bay.left, -0.1, bay.right, 0.32], 0.015, -0.1);
  // Plain side and rear.
  const rightHoles = holesFor(openings, "right", 1.2, back, 0.45, 2.95);
  wallWith(
    kit,
    "taupe",
    right,
    rect([0.35, 0.1, back, upper - 0.1]),
    rightHoles,
  );
  block(kit, "base", right, [0.35, -0.1, back, 0.5], 0.015, -0.1);
  const rearHoles = holesFor(openings, "rear", 0, wing.right, 0.2, 2.9);
  wallWith(
    kit,
    "taupe",
    rear,
    rect([0, 0.1, wing.right, upper - 0.1]),
    rearHoles,
  );
  block(kit, "base", rear, [0, -0.1, wing.right, 0.5], 0.015, -0.1);
  for (const [wall, holes] of [
    [left, sideHoles],
    [right, rightHoles],
    [rear, rearHoles],
  ] as const)
    plainWindows(kit, wall, holes);
  // Floor plate and the white band that ties the storeys together.
  kit.box(
    "soffit",
    [0.1, 0.1, upper - 0.12],
    [wing.right - 0.1, back - 0.1, upper - 0.02],
  );
  kit.box(
    "trim",
    [-0.06, back, upper - 0.24],
    [wing.right + 0.06, back + 0.06, upper + 0.02],
  );
  kit.box(
    "trim",
    [wing.right, wing.front, upper - 0.24],
    [wing.right + 0.06, back + 0.06, upper + 0.02],
  );
  kit.box(
    "trim",
    [-0.08, -0.08, upper - 0.2],
    [0.02, back + 0.06, upper + 0.06],
  );
}

function plainWindows(kit: Kit, wall: Wall, holes: Rect[]) {
  for (const hole of holes) {
    glazing(kit, wall, hole, {
      columns: hole[2] - hole[0] > 0.75 ? 2 : 1,
      sill: true,
    });
    block(kit, "room", wall, hole, -0.5, -0.55, { tint: 0.75 });
  }
}

function upperFloor(kit: Kit, s: Scene) {
  const openings = sideOpenings(s, 1);
  const top = soffit + 0.05;
  const bed: Wall = { plane: "xz", face: bedroom.front, out: -1 };
  const left: Wall = { plane: "yz", face: bedroom.left, out: -1 };
  const bayFront: Wall = { plane: "xz", face: 0, out: -1 };
  const bayLeft: Wall = { plane: "yz", face: bay.left, out: -1 };
  const wingFront: Wall = { plane: "xz", face: wing.front, out: -1 };
  const wingLeft: Wall = { plane: "yz", face: wing.left, out: -1 };
  const right: Wall = { plane: "yz", face: wing.right, out: 1 };
  const rear: Wall = { plane: "xz", face: back, out: 1 };

  const slider: Rect = [3.5, upper + 0.02, 5.72, 6.2];
  wallWith(kit, "white", bed, rect([bedroom.left, upper, bay.left, top]), [
    slider,
  ]);
  glazing(kit, bed, slider, { columns: 2, curtain: "sides", bar: 0.065 });
  block(
    kit,
    "trim",
    bed,
    [slider[0] - 0.14, 6.2, slider[2] + 0.14, 6.3],
    0.07,
    0,
  );
  roomBehind(kit, bed, [2.8, upper, 6.2, 6.4], 3.4);
  kit.box("fabric", [3.6, 4.4, upper], [5.4, 6, upper + 0.6]);

  const sideHoles = holesFor(
    openings,
    "left",
    bedroom.front + 0.4,
    back,
    upper,
    6.2,
  );
  wallWith(
    kit,
    "white",
    left,
    rect([bedroom.front, upper, back, top]),
    sideHoles,
  );
  const rightHoles = holesFor(openings, "right", 3, back, upper, 6.2);
  wallWith(
    kit,
    "white",
    right,
    rect([wing.front, upper, back, top]),
    rightHoles,
  );
  const rearHoles = holesFor(
    openings,
    "rear",
    bedroom.left,
    wing.right,
    upper,
    6.2,
  );
  wallWith(
    kit,
    "white",
    rear,
    rect([bedroom.left, upper, wing.right, top]),
    rearHoles,
  );
  for (const [wall, holes] of [
    [left, sideHoles],
    [right, rightHoles],
    [rear, rearHoles],
  ] as const)
    plainWindows(kit, wall, holes);

  wallWith(kit, "white", bayFront, rect([bay.left, upper, bay.right, top]), [
    [stair.hole[0], upper + 0.0005, stair.hole[2], stair.hole[3]],
  ]);
  wallWith(kit, "white", bayLeft, rect([0, upper, bedroom.front, top]));
  block(
    kit,
    "trim",
    bayFront,
    [
      stair.hole[0] - 0.12,
      stair.hole[3],
      stair.hole[2] + 0.12,
      stair.hole[3] + 0.1,
    ],
    0.06,
    0,
  );

  // Timber wing with one slender and one wide window.
  const slim: Rect = [9.95, 4.28, 10.62, 6.12];
  const wide: Rect = [12.3, 4.26, 14.05, 6.1];
  wallWith(
    kit,
    "timberDark",
    wingFront,
    rect([wing.left, upper, wing.right, top]),
    [slim, wide],
  );
  wallWith(kit, "timberDark", wingLeft, rect([wing.front, upper, 0.05, top]));
  kit.slats(
    "teak",
    "xz",
    [wing.left - 0.03, upper, wing.right + 0.03, top],
    wing.front - 0.004,
    -1,
    {
      holes: [slim, wide],
      pitch: 0.118,
      gap: 0.018,
      depth: 0.034,
      seed: 3,
    },
  );
  kit.slats(
    "teak",
    "yz",
    [wing.front - 0.03, upper, 0, top],
    wing.left - 0.004,
    -1,
    {
      pitch: 0.118,
      gap: 0.018,
      depth: 0.034,
      seed: 4,
    },
  );
  kit.box(
    "timberDark",
    [wing.right, wing.front, upper],
    [wing.right + 0.012, 2.6, top],
  );
  kit.slats(
    "teak",
    "yz",
    [wing.front - 0.03, upper, 2.6, top],
    wing.right + 0.004,
    1,
    {
      pitch: 0.118,
      gap: 0.018,
      depth: 0.034,
      seed: 6,
    },
  );
  glazing(kit, wingFront, slim, {
    columns: 1,
    rows: [4.72],
    curtain: "left",
    depth: 0.05,
  });
  glazing(kit, wingFront, wide, {
    columns: 2,
    rows: [4.72],
    curtain: "sides",
    depth: 0.05,
  });
  roomBehind(kit, wingFront, [9.4, upper, 14.5, 6.4], 4);
  kit.box("fabric", [12, 1.2, upper], [14, 2.6, upper + 0.8]);
}

function stairHall(kit: Kit) {
  const wall: Wall = { plane: "xz", face: 0, out: -1 };
  const [a, b, c, d] = stair.hole;
  glazing(kit, wall, stair.hole, {
    columns: 2,
    rows: [3.48, 4.8],
    curtain: "none",
    bar: 0.065,
  });
  // Tall lit hall.
  const x0 = bay.left + 0.2,
    x1 = bay.right - 0.12,
    end = 3.9;
  kit.box("hall", [x0, end, 0.2], [x1, end + 0.06, 6.5]);
  kit.box("hall", [x1 - 0.05, 0.2, 0.2], [x1, end, 6.5], { tint: 0.92 });
  kit.box("hall", [x0, 0.2, 0.2], [x0 + 0.05, end, 6.5], { tint: 0.85 });
  kit.box("soffit", [x0, 0.2, 6.35], [x1, end, 6.4]);
  downlight(kit, (a + c) / 2, 1.4, 6.35);
  // Flight rising away from the window, with an upper landing.
  const steps = 11,
    from = { y: 0.75, z: b - 0.1 },
    rise = (upper - from.z) / steps,
    run = 0.235;
  const s0 = 7.62,
    s1 = x1 - 0.06;
  for (let i = 0; i < steps; i += 1) {
    const y = from.y + i * run,
      z = from.z + (i + 1) * rise;
    kit.box("trim", [s0, y, z - rise], [s1, y + 0.03, z - 0.04]);
    kit.box("teak", [s0 - 0.03, y - 0.03, z - 0.04], [s1, y + run + 0.02, z], {
      grain: "x",
      tint: 1.1,
    });
    kit.box("black", [s0 - 0.01, y + 0.08, z], [s0 + 0.012, y + 0.1, z + 0.9]);
    kit.box(
      "black",
      [s0 - 0.01, y + 0.19, z],
      [s0 + 0.012, y + 0.21, z + 0.97],
    );
  }
  kit.bar(
    "teak",
    [s0, from.y, from.z + rise + 0.9],
    [s0, from.y + steps * run, upper + 0.92],
    0.06,
    0.05,
    { grain: "y", tint: 1.15 },
  );
  kit.box(
    "roomFloor",
    [x0, from.y + steps * run, upper - 0.15],
    [x1, end, upper],
  );
  // Lower flight crossing the window to the left.
  for (let i = 0; i < 7; i += 1) {
    const x = s0 - 0.16 * i,
      z = from.z - 0.02 + i * 0.185;
    kit.box("teak", [x - 0.16, 0.35, z], [x, 0.72, z + 0.04], {
      grain: "y",
      tint: 0.95,
    });
    kit.box("black", [x - 0.09, 0.36, z + 0.04], [x - 0.07, 0.38, z + 0.9]);
  }
  kit.bar(
    "teak",
    [s0, 0.37, from.z + 0.9],
    [s0 - 1.12, 0.37, from.z + 0.9 + 1.295],
    0.06,
    0.05,
    { grain: "x" },
  );
  const lampWall: Wall = { plane: "yz", face: x1 - 0.05, out: -1 };
  wallLamp(kit, lampWall, 1.5, 3.55);
  wallLamp(kit, lampWall, 2.7, 4.6);
  wallLamp(kit, { plane: "xz", face: end, out: -1 }, 7.3, d - 1.2);
}

function balcony(kit: Kit) {
  const z = upper + 0.06;
  const rail = z + 1.0;
  kit.box("trim", [-0.1, -0.1, upper - 0.26], [bay.left + 0.02, 0.1, z]);
  kit.box("trim", [-0.14, -0.14, z - 0.06], [bay.left + 0.02, 0.16, z + 0.02]);
  kit.box("trim", [-0.14, -0.14, z - 0.06], [0.16, back, z + 0.02]);
  kit.box(
    "pavers",
    [0.1, 0.1, upper - 0.02],
    [bay.left, bedroom.front, upper + 0.01],
    { tint: 1.25 },
  );
  kit.box(
    "pavers",
    [0.1, bedroom.front, upper - 0.02],
    [bedroom.left, back, upper + 0.01],
    { tint: 1.25 },
  );
  const panes = 4,
    width = bay.left - 0.06;
  for (let i = 0; i < panes; i += 1)
    kit.box(
      "railGlass",
      [0.04 + (width * i) / panes, 0.025, z + 0.04],
      [0.02 + (width * (i + 1)) / panes, 0.04, rail],
    );
  for (let i = 0; i < 7; i += 1)
    kit.box(
      "railGlass",
      [0.025, 0.06 + ((back - 0.2) * i) / 7, z + 0.04],
      [0.04, 0.04 + ((back - 0.2) * (i + 1)) / 7, rail],
    );
  kit.box("black", [0, 0.005, rail - 0.01], [bay.left, 0.06, rail + 0.03]);
  kit.box("black", [0, 0.005, rail - 0.01], [0.06, back - 0.1, rail + 0.03]);
  kit.box("black", [0, 0, z], [0.05, 0.05, rail]);
  kit.box("white", [0, back - 0.15, upper], [bedroom.left, back, 5.0]);
  // Loungers, low table and potted plants.
  for (const [x, turn] of [
    [0.95, 1],
    [2.0, 1],
    [3.15, -1],
  ] as const)
    armchair(kit, [x, 1.15, upper + 0.01], turn);
  kit.box("timber", [2.35, 0.75, upper + 0.3], [3.0, 1.35, upper + 0.34], {
    grain: "x",
  });
  for (const [x, y] of [
    [2.4, 0.8],
    [2.95, 0.8],
    [2.4, 1.3],
    [2.95, 1.3],
  ] as const)
    kit.box(
      "timber",
      [x - 0.02, y - 0.02, upper],
      [x + 0.02, y + 0.02, upper + 0.3],
    );
  const leaves = new Leaves(77);
  for (const [x, y, h, r] of [
    [0.55, 0.6, 1.25, 0.2],
    [5.55, 1.1, 1.35, 0.22],
    [5.1, 0.55, 0.55, 0.15],
    [5.85, 0.5, 0.5, 0.15],
  ] as const) {
    kit.tube("trim", [x, y, upper], [x, y, upper + r * 1.7], r * 0.8, r, 20);
    leaves.clump([x, y, upper + r * 1.6], h * 0.72, 20, "deep", 0.2);
    leaves.clump([x, y, upper + r * 1.6], h * 0.95, 9, "bright", 0.16);
  }
  leaves.into(kit);
}

function armchair(kit: Kit, [x, y, z]: P3, turn: 1 | -1) {
  const w = 0.36;
  for (const a of [-w, w])
    for (const b of [-w, w])
      kit.bar(
        "timber",
        [x + a, y + b, z],
        [x + a * 0.92, y + b * 0.95, z + 0.56],
        0.04,
        0.04,
        { grain: "z" },
      );
  for (const b of [-w, w])
    kit.box(
      "timber",
      [x - w, y + b - 0.03, z + 0.54],
      [x + w, y + b + 0.03, z + 0.58],
      { grain: "x" },
    );
  kit.box(
    "curtain",
    [x - w + 0.03, y - w + 0.05, z + 0.26],
    [x + w - 0.03, y + w - 0.05, z + 0.42],
  );
  kit.bar(
    "curtain",
    [x - turn * (w - 0.08), y, z + 0.38],
    [x - turn * (w + 0.1), y, z + 0.86],
    0.62,
    0.12,
    { up: [turn, 0, 0.3] },
  );
}

function porch(kit: Kit) {
  const floor = 0.46;
  const inner: Wall = { plane: "xz", face: 0.35, out: -1 };
  const front: Wall = { plane: "xz", face: wing.front, out: -1 };
  const post = 0.62;
  kit.box(
    "concrete",
    [wing.left + 0.05, wing.front, -0.1],
    [wing.right, 0.5, floor],
    { tint: 1.08 },
  );
  for (let i = 0; i < 3; i += 1)
    kit.box(
      "concrete",
      [wing.left + 0.5, wing.front - 0.34 * (i + 1), -0.1],
      [wing.right + 0.5, wing.front - 0.34 * i + 0.02, floor - 0.115 * (i + 1)],
      { tint: 1.1 - i * 0.02 },
    );
  kit.box(
    "concrete",
    [wing.right - 0.1, wing.front - 0.2, -0.1],
    [wing.right + 0.5, 0.9, floor - 0.115],
    { tint: 1.06 },
  );
  pier(
    kit,
    [wing.left, wing.front, wing.left + post, wing.front + 0.6],
    wing.beam + 0.1,
  );
  pier(
    kit,
    [wing.right - post, wing.front, wing.right, wing.front + 0.6],
    wing.beam + 0.1,
  );
  // Beam, recessed white trim and cornice.
  kit.box(
    "taupe",
    [wing.left, wing.front, wing.beam],
    [wing.right, wing.front + 0.5, upper - 0.2],
  );
  kit.box(
    "taupe",
    [wing.left, wing.front, wing.beam],
    [wing.left + 0.4, 0.4, upper - 0.2],
  );
  kit.box(
    "taupe",
    [wing.right - 0.4, wing.front, wing.beam],
    [wing.right, 0.5, upper - 0.2],
  );
  kit.box(
    "trim",
    [wing.left + post, wing.front + 0.05, wing.beam - 0.09],
    [wing.right - post, wing.front + 0.4, wing.beam + 0.01],
  );
  kit.box(
    "trim",
    [wing.left - 0.1, wing.front - 0.1, upper - 0.26],
    [wing.right + 0.1, wing.front + 0.1, upper - 0.02],
  );
  kit.box(
    "trim",
    [wing.left - 0.14, wing.front - 0.14, upper - 0.08],
    [wing.right + 0.14, wing.front + 0.1, upper + 0.02],
  );
  kit.box(
    "trim",
    [wing.left - 0.1, wing.front - 0.1, upper - 0.26],
    [wing.left + 0.1, 0, upper + 0.02],
  );
  kit.box(
    "soffit",
    [wing.left + 0.1, wing.front + 0.1, wing.beam + 0.12],
    [wing.right - 0.1, 0.4, wing.beam + 0.18],
  );
  for (const x of [10.6, 13.2]) downlight(kit, x, -0.5, wing.beam + 0.12);
  // Back of the porch.
  const door: Rect = [10.3, floor, 11.32, 2.66];
  const glass: Rect = [11.92, floor, 13.98, 2.66];
  wallWith(
    kit,
    "taupe",
    inner,
    rect([wing.left, floor - 0.05, wing.right, wing.beam + 0.15]),
    [door, glass],
  );
  panelDoor(kit, inner, door, "teak", "low", true);
  glazing(kit, inner, glass, { columns: 2, curtain: "sides", bar: 0.065 });
  roomBehind(kit, inner, [11.4, floor, 14.6, 2.95], 4);
  kit.box("fabric", [12.4, 2.8, floor], [14.2, 3.6, floor + 0.45]);
  kit.box("fabric", [12.4, 3.4, floor + 0.4], [14.2, 3.7, floor + 0.85]);
  kit.box(
    "taupe",
    [wing.left, 0, 0.1],
    [wing.left + 0.16, 0.4, wing.beam + 0.2],
  );
  wallLamp(kit, front, wing.left + 0.31, 2.15);
  wallLamp(kit, front, wing.right - 0.31, 2.15);
  wallLamp(kit, { plane: "xz", face: 0, out: -1 }, 0.29, 2.15);
}

/** Courses of flat tiles laid on one face of a hip, each lapping the one below. */
function tiled(kit: Kit, hip: Rect, side: 0 | 1 | 2 | 3) {
  const [x0, y0, x1, y1] = hip;
  const w = x1 - x0,
    d = y1 - y0;
  const along = side % 2 ? d : w;
  const half = Math.min(w, d) / 2;
  const course = 0.25;
  const at = (a: number, t: number, lift: number): P3 => {
    const z = eave + t * slope + lift;
    if (side === 0) return [x0 + a, y0 + t, z];
    if (side === 1) return [x1 - t, y0 + a, z];
    if (side === 2) return [x1 - a, y1 - t, z];
    return [x0 + t, y1 - a, z];
  };
  const points: number[] = [];
  const quad = (a: P3, b: P3, c: P3, e: P3) =>
    points.push(...a, ...b, ...c, ...a, ...c, ...e);
  const rows = Math.ceil(half / course);
  for (let i = 0; i < rows; i += 1) {
    const t0 = i * course,
      t1 = Math.min(half, t0 + course);
    const lift = 0.034;
    quad(
      at(t0, t0, lift),
      at(along - t0, t0, lift),
      at(along - t1, t1, 0.004),
      at(t1, t1, 0.004),
    );
    quad(
      at(t0, t0, -0.01),
      at(along - t0, t0, -0.01),
      at(along - t0, t0, lift),
      at(t0, t0, lift),
    );
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(points, 3));
  g.computeVertexNormals();
  // Eight courses fill one texture, so the joints follow the courses.
  const inward = (p: Record<"x" | "y" | "z", number>) =>
    side === 0
      ? p.y - y0
      : side === 1
        ? x1 - p.x
        : side === 2
          ? y1 - p.y
          : p.x - x0;
  kit.put("tile", g, {
    uv: (p) => [
      side % 2 ? p.y : p.x,
      (inward(p) / (course * 8)) * 2.72 + 0.001,
    ],
  });
}

function roof(kit: Kit) {
  hips.forEach((hip, index) => {
    const [x0, y0, x1, y1] = hip;
    for (const side of [0, 1, 2, 3] as const) tiled(kit, hip, side);
    const half = Math.min(x1 - x0, y1 - y0) / 2;
    const top = eave + half * slope;
    const wide = x1 - x0 > y1 - y0;
    const a: P3 = [x0 + half, y0 + half, top];
    const b: P3 = wide
      ? [x1 - half, y0 + half, top]
      : [x0 + half, y1 - half, top];
    const cap = (from: P3, to: P3) =>
      kit.bar(
        "ridge",
        [from[0], from[1], from[2] + 0.045],
        [to[0], to[1], to[2] + 0.045],
        0.2,
        0.06,
      );
    cap(a, b);
    cap([x0, y0, eave], a);
    cap([x1, y0, eave], wide ? b : a);
    cap([x0, y1, eave], wide ? a : b);
    cap([x1, y1, eave], b);
    edge(kit, index);
  });
  // Broad pale eaves lining.
  hips.forEach((hip, i) => {
    const [a, b, c, d] = hip;
    kit.box(
      "soffit",
      [a + 0.03, b + 0.03, soffit - 0.02 - i * 0.002],
      [c - 0.03, d - 0.03, soffit + 0.02],
    );
  });
  const grooves = (p: P3, q: P3) => kit.box("joint", p, q, { tint: 1.5 });
  for (let i = 1; i < 10; i += 1) {
    const y = 1.55 + i * 0.12;
    if (i < 9)
      grooves([1.5, y, soffit - 0.027], [5.3, y + 0.008, soffit - 0.02]);
  }
}

/** Fascia only where this hip forms the outer edge. */
function edge(kit: Kit, index: number) {
  const [x0, y0, x1, y1] = hips[index]!;
  const others = hips.filter((_, i) => i !== index);
  const sides: [P2, P2][] = [
    [
      [x0, y0],
      [x1, y0],
    ],
    [
      [x1, y0],
      [x1, y1],
    ],
    [
      [x0, y1],
      [x1, y1],
    ],
    [
      [x0, y0],
      [x0, y1],
    ],
  ];
  for (const [p, q] of sides) {
    const k = p[0] === q[0] ? 1 : 0;
    const fixed = p[1 - k]!;
    let free: P2[] = [[p[k]!, q[k]!]];
    for (const o of others) {
      if (fixed <= o[1 - k]! + 0.01 || fixed >= o[3 - k]! - 0.01) continue;
      free = free.flatMap(([s, e]): P2[] => {
        const l = o[k]!,
          r = o[k + 2]!;
        if (r <= s || l >= e) return [[s, e]];
        return (
          [
            [s, Math.min(e, l)],
            [Math.max(s, r), e],
          ] as P2[]
        ).filter(([m, n]) => n - m > 0.02);
      });
    }
    for (const [s, e] of free) {
      const a: P3 = k
        ? [fixed - 0.035, s - 0.035, soffit - 0.03]
        : [s - 0.035, fixed - 0.035, soffit - 0.03];
      const b: P3 = k
        ? [fixed + 0.035, e + 0.035, eave + 0.02]
        : [e + 0.035, fixed + 0.035, eave + 0.02];
      kit.box("fascia", a, b);
      kit.box(
        "ridge",
        [a[0] - 0.03, a[1] - 0.03, eave - 0.03],
        [b[0] + 0.03, b[1] + 0.03, eave + 0.025],
      );
    }
  }
}

/** Closed smooth outline through a few points. */
function smooth(points: P2[], from: number, to: number): P2[] {
  const part = new THREE.CatmullRomCurve3(
    points.slice(from, to + 1).map((p) => new THREE.Vector3(p[0], p[1], 0)),
  ).getPoints(40);
  return [
    ...points.slice(0, from),
    ...part.map((p): P2 => [p.x, p.y]),
    ...points.slice(to + 1),
  ];
}

function kerb(kit: Kit, line: P2[], style: Style = "concrete") {
  for (let i = 0; i + 1 < line.length; i += 1) {
    const a = line[i]!,
      b = line[i + 1]!;
    const l = Math.hypot(b[0] - a[0], b[1] - a[1]);
    if (l < 1e-4) continue;
    const ex = ((b[0] - a[0]) / l) * 0.02,
      ey = ((b[1] - a[1]) / l) * 0.02;
    kit.bar(
      style,
      [a[0] - ex, a[1] - ey, 0.02],
      [b[0] + ex, b[1] + ey, 0.02],
      0.13,
      0.17,
    );
  }
}

function site(kit: Kit, around: Surroundings) {
  const street = -10.75;
  kit.box("pavers", [-0.3, street, -0.12], [16.6, 0.2, 0]);
  kit.box("drive", [0.2, 0.1, -0.1], [garage.right, garage.back, 0.015], {
    tint: 0.72,
  });
  // Lawns with curved kerbs.
  const right = smooth(
    [
      [20.5, -3.5],
      [16, -3.55],
      [12.5, -3.75],
      [9.4, -4.1],
      [7.9, -4.75],
      [7.15, -5.9],
      [6.85, -7.6],
      [6.35, -10.7],
      [20.5, -10.7],
    ],
    1,
    7,
  );
  kit.panel("grass", "xy", right, -0.1, 0.05);
  kerb(kit, right.slice(1, -1));
  const bed = smooth(
    [
      [bay.left, 0.05],
      [bay.left, -1.1],
      [6.75, -1.95],
      [7.8, -2.45],
      [9.5, -2.6],
      [9.55, -1.3],
      [9.05, -1.2],
      [9.05, 0.05],
    ],
    1,
    4,
  );
  kit.panel("soil", "xy", bed, -0.1, 0.05);
  kerb(kit, bed.slice(1, -3));
  const leftLawn: P2[] = [
    [-4.3, -10.7],
    [1.05, -10.7],
    [0.4, -6],
    [-0.05, -0.2],
    [-0.05, 12.5],
    [-4.3, 12.5],
  ];
  kit.panel("grass", "xy", leftLawn, -0.1, 0.05);
  kerb(kit, leftLawn.slice(1, 4));
  for (let i = 0; i < 5; i += 1)
    kit.box(
      "concrete",
      [-2.1, -1.6 + i * 0.75, 0],
      [-0.75, -1.05 + i * 0.75, 0.075],
      { tint: 0.95 },
    );
  kit.box("grass", [15.4, -3.6, -0.1], [20.5, 12.5, 0.045]);
  kit.box("grass", [wing.right - 0.1, 0.3, -0.1], [15.5, 12.5, 0.045]);
  kit.box("grass", [-0.1, back, -0.1], [15.5, 12.5, 0.045]);
  kit.box("drive", [-30, -12.4, -0.15], [46, street, -0.01]);
  kit.box("asphalt", [-30, -30, -0.25], [46, -12.4, -0.08]);
  kit.box("grass", [-34, street, -0.2], [-4.3, 44, -0.02], { tint: 0.85 });
  kit.box("grass", [20.5, street, -0.2], [50, 44, -0.02], { tint: 0.85 });
  kit.box("grass", [-4.3, 12.5, -0.2], [20.5, 44, -0.02], { tint: 0.85 });
  boundary(around.left.kit, [-4.2, -9.8], [-4.2, 12.4], 0, 1.75);
  boundary(around.rear.kit, [-4.2, 12.4], [20.4, 12.4], 0, 1.75);
  boundary(around.right.kit, [20.4, 12.4], [20.4, -9.8], 0, 1.75);
  fence(kit, -4.2, 1.0, street);
  fence(kit, 6.35, 20.4, street);

  car(kit, "carSilver", [1.95, 1.15, 0.015], {
    length: 4.95,
    width: 1.9,
    height: 1.5,
  });
  car(kit, "carDark", [4.55, 1.5, 0.015], {
    length: 4.95,
    width: 1.9,
    height: 1.5,
  });

  const leaves = new Leaves(4077);
  for (let i = 0; i < 11; i += 1)
    leaves.clump(
      [6.65 + i * 0.27, -0.75 - (i % 3) * 0.45, 0.05],
      leaves.next(0.6, 1.15),
      14,
      i % 2 ? "bright" : "deep",
      0.28,
    );
  hedge(leaves, [6.8, -1.55, 0.05], [9.2, -2.15, 0.05], 0.25, "bright");
  for (let i = 0; i < 8; i += 1)
    leaves.clump(
      [-3.6 + leaves.next(0, 1.2), -8.6 + i * 1.5, 0.05],
      leaves.next(0.9, 1.5),
      15,
      i % 2 ? "deep" : "bright",
      0.3,
    );
  hedge(around.left.leaves, [-3.7, -9.6, 0.05], [-3.7, 5, 0.05], 0.5);
  hedge(leaves, [-3, 6, 0.05], [-0.8, 6.6, 0.05], 0.55, "bright");
  for (let i = 0; i < 9; i += 1)
    leaves.clump(
      [16.4 + (i % 3) * 1.1, -2.2 + i * 0.75, 0.05],
      leaves.next(0.9, 1.6),
      15,
      i % 2 ? "deep" : "bright",
      0.3,
    );
  hedge(leaves, [15.7, -1.9, 0.05], [19.8, -2.2, 0.05], 0.42);
  hedge(leaves, [8.2, -10.1, 0.05], [9.4, -10.1, 0.05], 0.36, "bright");
  fanPalm(kit, leaves, [-1.9, 4.2, 0.05], 5, 0.2);
  fanPalm(kit, leaves, [17.2, 1.6, 0.05], 5, 0.15);
  frangipani(kit, leaves, [-3.2, -0.5, 0.05], 3.9);
  frangipani(kit, leaves, [18.3, -3.1, 0.05], 4.4);
  const lawn = new Leaves(4078);
  lawnBlades(
    lawn,
    [6.4, -10.6, 20, -3.8],
    0.05,
    13000,
    (x, y) => x > 8.2 - (y + 4) * 0.1 || y < -7,
  );
  lawnBlades(lawn, [-3.6, -10.6, -0.2, 5], 0.05, 7000, () => true);
  for (const [x, y, h] of [
    [-7.5, 8, 9],
    [-5.8, 13.5, 8.2],
    [-10, 14, 10],
    [-2.5, 16.5, 8],
    [2.5, 18, 7.6],
    [17, 16.5, 7.8],
    [22.5, 12, 8.6],
    [23.8, 6, 9.5],
    [27, 10, 10],
    [25, 0.5, 8],
    [9, 19, 7.2],
  ] as const) {
    const side = around[x < -4.2 ? "left" : x > 20.4 ? "right" : "rear"];
    tree(side.kit, side.leaves, [x, y, -0.05], h);
  }
  belt(around.rear.leaves, [-10, 25], [30, 25], 8);
  belt(around.rear.leaves, [-5, 14.2], [21.5, 14.2], 3);
  belt(around.left.leaves, [-6.2, -8], [-6.2, 13], 2.8);
  belt(around.left.leaves, [-17, -4], [-17, 24], 7.5);
  belt(around.right.leaves, [33, -4], [33, 24], 7.5);
  lawn.into(kit, "foliage");
  leaves.into(kit);
}

function fence(kit: Kit, from: number, to: number, y: number) {
  const posts = Math.max(1, Math.round((to - from) / 3.4));
  kit.box("fence", [from, y - 0.09, -0.1], [to, y + 0.09, 0.28]);
  for (let i = 0; i <= posts; i += 1) {
    const x = from + ((to - from) * i) / posts;
    kit.box("fence", [x - 0.17, y - 0.17, -0.1], [x + 0.17, y + 0.17, 1.06]);
    kit.box("trim", [x - 0.2, y - 0.2, 1.06], [x + 0.2, y + 0.2, 1.11], {
      tint: 0.85,
    });
  }
  for (let k = 0; k < 6; k += 1)
    kit.box(
      "black",
      [from, y - 0.02, 0.36 + k * 0.1],
      [to, y + 0.02, 0.41 + k * 0.1],
    );
}
