import type { Scene } from "../scene";
import { Kit, type P2, type P3 } from "./kit";
import {
  Leaves,
  belt,
  boundary,
  car,
  frangipani,
  hedge,
  lawnBlades,
  tree,
} from "./garden";
import {
  block,
  downlight,
  drape,
  finish,
  glazing,
  holesFor,
  on,
  panelDoor,
  rect,
  roomBehind,
  sideOpenings,
  surroundings,
  wallWith,
  type Rect,
  type Surroundings,
  type Wall,
} from "./parts";

// Proportions read from the catalogue photograph of SC-1F-MUJI by single view perspective.
// X runs from the carport to the round window, Y from the street to the back, Z from the garden.
const width = 13.15;
const house = { left: 3.12, right: width, back: 9.85 };
const deck = 0.46;
const recess = 1.85;
const porchEnd = 9.8;
const pitch = Math.tan((26 * Math.PI) / 180);
const roof = {
  left: 2.42,
  right: 13.75,
  front: -1.02,
  back: 10.87,
  eave: 3.62,
};
const ridge = {
  y: (roof.front + roof.back) / 2,
  z: roof.eave + ((roof.back - roof.front) / 2) * pitch,
};
const ceiling = 3.2;
const lot: Rect = [-1.9, -7.2, 17.2, 15];

export const mujiCamera = {
  // Eye, heading in degrees towards the house from straight ahead, tilt in degrees, half width.
  eye: [1.06, -12.15, 1.35] as P3,
  heading: 21,
  tilt: 7.3,
  spread: 672 / 1085,
};
export const mujiSize = { width, depth: house.back, height: ridge.z + 0.1 };

export function buildMuji(s: Scene) {
  const kit = new Kit("muji");
  const front: Wall = { plane: "xz", face: 0, out: -1 };
  const porch: Wall = { plane: "xz", face: recess, out: -1 };
  const left: Wall = { plane: "yz", face: house.left, out: -1 };
  const right: Wall = { plane: "yz", face: house.right, out: 1 };
  const rear: Wall = { plane: "xz", face: house.back, out: 1 };
  const openings = sideOpenings(s, 0);

  // Plinth, porch deck and broad steps.
  kit.box(
    "concrete",
    [house.left - 0.02, -0.02, -0.1],
    [house.right + 0.02, house.back + 0.02, deck],
  );
  const steps: Rect = [6.5, 0, 9.88, 0];
  for (let i = 0; i < 2; i += 1)
    kit.box(
      "concrete",
      [steps[0], -0.36 * (i + 1) - 0.02, -0.1],
      [steps[2], -0.36 * i - 0.02, deck - 0.153 * (i + 1)],
      { tint: 1.03 - i * 0.02 },
    );
  kit.box(
    "concrete",
    [steps[0], -0.36 * 3 - 0.02, -0.1],
    [steps[2], -0.74, 0.04],
  );

  // Walls.
  const wallTop = roof.eave + 0.05;
  const gable: P2[] = [
    [0.02, deck],
    [house.back, deck],
    [house.back, roofUnder(house.back)],
    [ridge.y, roofUnder(ridge.y)],
    [0.02, roofUnder(0.02)],
  ];
  // The three slim windows beside the carport follow the photograph, not the plan.
  const sideHoles: Rect[] = [2.35, 5.15, 7.95].map((y) => [
    y,
    deck + 0.5,
    y + 0.72,
    deck + 2.3,
  ]);
  wallWith(kit, "white", left, gable, sideHoles);
  const rightHoles = holesFor(
    openings,
    "right",
    0,
    house.back,
    deck,
    deck + 2.3,
  );
  wallWith(kit, "white", right, gable, rightHoles);
  const rearHoles = holesFor(
    openings,
    "rear",
    house.left,
    house.right,
    deck,
    deck + 2.3,
  );
  wallWith(
    kit,
    "white",
    rear,
    rect([house.left, deck, house.right, wallTop]),
    rearHoles,
  );
  const round = { circle: [11.5, 2.03] as P2, r: 0.62 };
  wallWith(kit, "white", front, rect([porchEnd, deck, house.right, wallTop]), [
    round,
  ]);
  for (const [wall, holes] of [
    [left, sideHoles],
    [right, rightHoles],
    [rear, rearHoles],
  ] as const)
    for (const hole of holes) {
      const wide = hole[2] - hole[0];
      glazing(kit, wall, hole, {
        columns: wide > 0.75 ? 2 : 1,
        sill: wall !== left,
      });
      block(kit, "room", wall, hole, -0.5, -0.55, { tint: 0.7 });
    }

  // Round window with a deep honey coloured ring.
  ring(kit, front, round.circle, 0.6, 0.735, 0.07, -0.16);
  circleGlass(kit, round.circle, 0.6);
  roomBehind(kit, front, [10.6, 1.2, 12.5, 3], 2.2);
  drape(kit, front, [11.75, 1.25, 12.2, 2.9], 0.35);

  // Recessed porch: glazing, slatted cladding and entrance.
  const glass: Rect = [3.98, deck, 6.66, 2.96];
  const door: Rect = [8.28, deck, 9.36, 2.78];
  wallWith(kit, "white", porch, rect([house.left, deck, porchEnd, ceiling]), [
    glass,
    door,
  ]);
  glazing(kit, porch, glass, {
    columns: 2,
    casing: "timber",
    curtain: "sides",
    bar: 0.07,
    depth: 0.07,
  });
  livingRoom(kit);
  const clad: Rect = [6.78, deck, porchEnd, ceiling];
  block(kit, "timberDark", porch, [clad[0], deck, door[0], ceiling], 0.012, 0);
  block(kit, "timberDark", porch, [door[2], deck, porchEnd, ceiling], 0.012, 0);
  block(
    kit,
    "timberDark",
    porch,
    [door[0], door[3], door[2], ceiling],
    0.012,
    0,
  );
  kit.slats("timber", "xz", clad, recess - 0.012, -1, {
    holes: [door],
    pitch: 0.098,
    gap: 0.02,
    depth: 0.034,
    seed: 5,
  });
  panelDoor(kit, porch, door, "timber", "low");
  const cheek = porchEnd;
  kit.box(
    "timberDark",
    [cheek - 0.012, 0.03, deck],
    [cheek + 0.005, recess, ceiling],
  );
  kit.slats("timber", "yz", [0.0, deck, recess, ceiling], cheek - 0.012, -1, {
    pitch: 0.098,
    gap: 0.02,
    depth: 0.034,
    seed: 9,
  });
  kit.box(
    "timber",
    [cheek - 0.05, -0.03, deck],
    [cheek + 0.03, 0.02, ceiling],
    { grain: "z" },
  );

  // White posts and the beam over the porch.
  for (const [a, b] of [
    [house.left, house.left + 0.34],
    [6.52, 6.84],
  ] as const)
    kit.box("white", [a, 0, deck - 0.01], [b, 0.32, ceiling + 0.2]);
  kit.box(
    "white",
    [house.left, 0, ceiling - 0.02],
    [porchEnd + 0.1, 0.22, wallTop],
  );
  kit.box(
    "white",
    [house.left, 0.2, ceiling - 0.02],
    [house.left + 0.18, recess, wallTop],
  );
  boards(kit, [house.left + 0.16, 0.2, porchEnd, recess], ceiling - 0.03, "x");
  for (const x of [4.6, 6.2, 8.8]) downlight(kit, x, 1.0, ceiling - 0.03);

  // Open carport: a white portal with a flat timber lining.
  const car0 = { right: house.left + 0.02, back: 5.95, low: 2.95, high: 3.45 };
  for (const y of [0, car0.back - 0.3])
    kit.box("white", [0, y, -0.1], [0.3, y + 0.3, car0.low + 0.05]);
  kit.box("white", [0, 0, car0.low], [car0.right, 0.2, car0.high]);
  kit.box(
    "white",
    [0, car0.back - 0.2, car0.low],
    [car0.right, car0.back, car0.high],
  );
  kit.box("white", [0, 0, car0.low], [0.2, car0.back, car0.high]);
  kit.box(
    "trim",
    [0.1, 0.1, car0.high - 0.2],
    [car0.right, car0.back - 0.1, car0.high - 0.05],
  );
  boards(kit, [0.18, 0.18, car0.right, car0.back - 0.18], car0.low + 0.06, "y");
  for (const y of [1.6, 4.2]) downlight(kit, 1.65, y, car0.low + 0.06);

  roofing(kit);
  const around = surroundings({ left: lot[0], right: lot[2], rear: lot[3] });
  site(kit, around);
  const group = kit.build();
  group.add(...finish(around));
  return group;
}

/** Underside of the roof sheet above a point. */
function roofUnder(y: number) {
  return ridge.z - Math.abs(y - ridge.y) * pitch - 0.05;
}

function ring(
  kit: Kit,
  wall: Wall,
  centre: P2,
  r0: number,
  r1: number,
  from: number,
  to: number,
) {
  const count = 96;
  const outline: P2[] = Array.from({ length: count }, (_, i) => {
    const a = (i / count) * Math.PI * 2;
    return [centre[0] + Math.cos(a) * r1, centre[1] + Math.sin(a) * r1];
  });
  const a = on(wall, 0, 0, from)[1],
    b = on(wall, 0, 0, to)[1];
  kit.panel(
    "timber",
    "xz",
    outline,
    Math.min(a, b),
    Math.max(a, b),
    [{ circle: centre, r: r0 }],
    {
      curve: 72,
    },
  );
}

function circleGlass(kit: Kit, centre: P2, r: number) {
  const disc: P2[] = Array.from({ length: 72 }, (_, i) => {
    const a = (i / 72) * Math.PI * 2;
    return [centre[0] + Math.cos(a) * r, centre[1] + Math.sin(a) * r];
  });
  kit.panel("glass", "xz", disc, 0.09, 0.1);
  kit.panel(
    "black",
    "xz",
    disc,
    0.06,
    0.11,
    [{ circle: centre, r: r - 0.035 }],
    { curve: 72 },
  );
}

/** Tongue and groove lining seen from below. */
function boards(kit: Kit, [a, b, c, d]: Rect, z: number, run: "x" | "y") {
  kit.box("timberDark", [a, b, z + 0.02], [c, d, z + 0.04]);
  const across = run === "x" ? d - b : c - a;
  const count = Math.round(across / 0.13);
  for (let i = 0; i < count; i += 1) {
    const s = (across * i) / count + 0.004,
      e = (across * (i + 1)) / count - 0.004;
    const tint = 0.9 + 0.16 * ((i * 7) % 5) * 0.25;
    if (run === "x")
      kit.box("timber", [a, b + s, z], [c, b + e, z + 0.02], {
        grain: "x",
        tint,
      });
    else
      kit.box("timber", [a + s, b, z], [a + e, d, z + 0.02], {
        grain: "y",
        tint,
      });
  }
}

function livingRoom(kit: Kit) {
  const inside: Wall = { plane: "xz", face: recess, out: -1 };
  roomBehind(kit, inside, [3.5, deck, 7.4, 3.05], 4.2);
  const y = recess;
  kit.box("fabric", [4.5, y + 2.6, deck], [6.5, y + 3.4, deck + 0.42]);
  kit.box("fabric", [4.5, y + 3.2, deck + 0.4], [6.5, y + 3.5, deck + 0.85]);
  kit.box("timber", [4.9, y + 1.5, deck + 0.3], [5.9, y + 2.0, deck + 0.36], {
    grain: "x",
  });
  for (const x of [4.95, 5.8])
    kit.box("timber", [x, y + 1.55, deck], [x + 0.05, y + 1.95, deck + 0.3]);
  kit.box("timber", [6.75, y + 1.4, deck + 0.1], [7.3, y + 3.2, deck + 0.5], {
    grain: "y",
  });
  kit.box("black", [7.25, y + 1.6, deck + 0.8], [7.32, y + 3, deck + 1.6]);
  kit.tube("black", [4.65, y + 1.3, 3.05], [4.65, y + 1.3, 2.62], 0.008);
  kit.tube("lamp", [4.65, y + 1.3, 2.62], [4.65, y + 1.3, 2.4], 0.12, 0.2, 20);
  kit.box("timber", [4.2, y + 4.1, deck + 1.2], [5.4, y + 4.16, deck + 2.1], {
    grain: "x",
  });
}

function roofing(kit: Kit) {
  const { left, right, front, back, eave } = roof;
  const thick = 0.055;
  const rise = (y: number) => ridge.z - Math.abs(y - ridge.y) * pitch;
  for (const edge of [front, back]) {
    const out = edge === front ? -1 : 1;
    const normal: P3 = [
      0,
      (out * pitch) / Math.hypot(1, pitch),
      1 / Math.hypot(1, pitch),
    ];
    const mid: [P3, P3] = [
      [(left + right) / 2, edge, eave + thick / 2],
      [(left + right) / 2, ridge.y, ridge.z + thick / 2],
    ];
    kit.bar("metal", mid[0], mid[1], right - left, thick, { up: normal });
    const count = 27;
    for (let i = 0; i <= count; i += 1) {
      const x = left + 0.02 + ((right - left - 0.04) * i) / count;
      kit.bar(
        "metal",
        [x, edge, eave + thick + 0.024],
        [x, ridge.y, ridge.z + thick + 0.024],
        0.03,
        0.055,
        {
          up: normal,
          tint: 1.12,
        },
      );
    }
    // Deep timber edge under a thin metal drip.
    kit.box(
      "fascia",
      [left - 0.02, edge - 0.03, eave + 0.0],
      [right + 0.02, edge + 0.03, eave + 0.08],
    );
    kit.box(
      "timber",
      [left, Math.min(edge, edge - out * 0.045), eave - 0.2],
      [right, Math.max(edge, edge - out * 0.045), eave + 0.0],
      {
        grain: "x",
        tint: 1.15,
      },
    );
  }
  kit.bar(
    "metal",
    [left - 0.03, ridge.y, ridge.z + 0.1],
    [right + 0.03, ridge.y, ridge.z + 0.1],
    0.34,
    0.035,
    { tint: 1.05 },
  );
  for (const x of [left, right]) {
    const inward = x === left ? 1 : -1;
    for (const edge of [front, back]) {
      const at = (y: number, z: number, shift = 0): P3 => [
        x + inward * shift,
        y,
        rise(y) + z,
      ];
      kit.bar(
        "fascia",
        at(edge, 0.045, -0.01),
        at(ridge.y, 0.045, -0.01),
        0.05,
        0.1,
      );
      kit.bar(
        "timber",
        at(edge, -0.1, 0.02),
        at(ridge.y, -0.1, 0.02),
        0.045,
        0.2,
        { grain: "y", tint: 1.15 },
      );
      // Verge lining between the edge and the gable wall.
      const from = x === left ? left + 0.04 : house.right - 0.02,
        to = x === left ? house.left + 0.02 : right - 0.04;
      const rows = 42;
      for (let i = 0; i < rows; i += 1) {
        const a = edge + ((ridge.y - edge) * (i + 0.04)) / rows,
          b = edge + ((ridge.y - edge) * (i + 0.96)) / rows;
        kit.bar(
          "timber",
          [(from + to) / 2, a, rise(a) - 0.1],
          [(from + to) / 2, b, rise(b) - 0.1],
          to - from,
          0.02,
          { grain: "x", tint: 0.92 + 0.14 * (((i * 5) % 7) / 6) },
        );
      }
      kit.bar(
        "timberDark",
        [(from + to) / 2, edge, rise(edge) - 0.075],
        [(from + to) / 2, ridge.y, ridge.z - 0.075],
        to - from,
        0.015,
      );
    }
  }
  // Level eaves lining between the gables, closed at both ends.
  for (const [y0, y1] of [
    [front + 0.04, 0.02],
    [house.back - 0.02, back - 0.04],
  ] as const) {
    boards(kit, [house.left, y0, house.right, y1], eave - 0.2, "x");
    for (const x of [house.left, house.right - 0.03])
      kit.panel(
        "timber",
        "yz",
        [
          [y0, eave - 0.2],
          [y1, eave - 0.2],
          [y1, rise(y1) - 0.1],
          [y0, rise(y0) - 0.1],
        ],
        x,
        x + 0.03,
      );
  }
  for (const x of [4.2, 7.7, 10.4, 12.6]) downlight(kit, x, -0.5, eave - 0.2);
}

function site(kit: Kit, around: Surroundings) {
  const drive: Rect = [-0.05, -7.2, 3.1, 6.2];
  // Lawn with a concrete drive cut cleanly into it.
  kit.box("grass", [drive[2], lot[1], -0.12], [lot[2], lot[3], 0]);
  kit.box("grass", [lot[0], lot[1], -0.12], [drive[0], lot[3], 0]);
  kit.box("grass", [drive[0], drive[3], -0.12], [drive[2], lot[3], 0]);
  const xs = [drive[0], (drive[0] + drive[2]) / 2, drive[2]];
  const ys = [-7.2, -4.4, -1.6, 1.2, 4.0, 6.2];
  kit.box("joint", [drive[0], drive[1], -0.12], [drive[2], drive[3], 0.005]);
  for (let i = 0; i < 2; i += 1)
    for (let j = 0; j + 1 < ys.length; j += 1)
      kit.box(
        "drive",
        [xs[i]! + 0.008, ys[j]! + 0.008, -0.1],
        [xs[i + 1]! - 0.008, ys[j + 1]! - 0.008, 0.022],
        { tint: 0.96 + 0.06 * ((i * 3 + j * 2) % 3) * 0.5 },
      );
  // Garden path.
  kit.box("drive", [6.5, -2.75, -0.1], [10.6, -1.14, 0.045], { tint: 1.04 });
  for (let i = 0; i < 3; i += 1)
    kit.box(
      "drive",
      [3.45 + i * 1.02, -2.7, -0.1],
      [4.32 + i * 1.02, -1.45, 0.04],
      {
        tint: 1.02 - i * 0.02,
      },
    );
  kit.box("drive", [-3, -8.6, -0.12], [18.5, -7.2, 0.0], { tint: 0.95 });
  kit.box("asphalt", [-12, -16, -0.2], [28, -8.6, -0.1]);
  kit.box("grass", [-30, 15, -0.2], [46, 40, -0.05], { tint: 0.8 });
  kit.box("grass", [-30, -8.6, -0.2], [lot[0], 15, -0.05], { tint: 0.85 });
  kit.box("grass", [lot[2], -8.6, -0.2], [46, 15, -0.05], { tint: 0.85 });
  boundary(around.left.kit, [lot[0], -6.8], [lot[0], lot[3]], 0, 1.65);
  boundary(around.rear.kit, [lot[0], lot[3]], [lot[2], lot[3]], 0, 1.65);
  boundary(around.right.kit, [lot[2], lot[3]], [lot[2], -6.8], 0, 1.65);

  car(kit, "carWhite", [1.62, 1.35, 0.022], {
    length: 4.06,
    width: 1.7,
    height: 1.49,
    hatch: true,
  });

  const leaves = new Leaves(2024);
  frangipani(kit, leaves, [4.35, -0.95, 0], 2.5);
  kit.box("soil", [3.2, -1.3, -0.1], [6.45, -0.03, 0.015]);
  for (let i = 0; i < 34; i += 1)
    leaves.tuft(
      [leaves.next(3.3, 6.35), leaves.next(-1.15, -0.2), 0],
      leaves.next(0.24, 0.42),
      22,
      0.08,
    );
  for (let i = 0; i < 34; i += 1)
    leaves.tuft(
      [leaves.next(10.05, 13.3), leaves.next(-0.75, -0.2), 0],
      leaves.next(0.42, 0.62),
      24,
      0.1,
      true,
    );
  for (let i = 0; i < 26; i += 1)
    leaves.tuft(
      [leaves.next(-1.7, -0.75), leaves.next(-6.4, 6), 0],
      leaves.next(0.3, 0.5),
      20,
      0.1,
    );
  hedge(around.left.leaves, [-1.45, -6.6, 0], [-1.45, -1.2, 0], 0.5, "bright");
  hedge(leaves, [-1.3, 7.2, 0], [2.6, 7.6, 0], 0.5);
  hedge(leaves, [14.6, 3.8, 0], [16.6, 2.6, 0], 0.55);
  hedge(leaves, [14.9, -6.2, 0], [16.6, -3.4, 0], 0.62);
  hedge(leaves, [11.6, -7, 0], [13.8, -6.6, 0], 0.5, "bright");
  const lawn = new Leaves(2025);
  lawnBlades(lawn, [3.2, -7.1, 17, 3], 0, 15000, (x, y) => {
    const path = y > -2.8 && y < -1.1 && x < 10.65;
    const bed = y > -1.35 && x < 13.6;
    return !path && !bed;
  });
  lawnBlades(lawn, [-1.8, -7, -0.1, 7], 0, 2600, () => true);
  for (const [x, y, h] of [
    [-4.6, 9.5, 7.6],
    [-7.5, 14, 8.6],
    [-3.2, 17.5, 6.4],
    [1.2, 18.5, 5.6],
    [17.8, 19, 6.8],
    [20.5, 12, 7.2],
    [21.5, 6.5, 6],
    [25, 15, 8],
    [10, 20, 5.4],
    [-10, 8, 7.4],
  ] as const) {
    const side = around[x < lot[0] ? "left" : x > lot[2] ? "right" : "rear"];
    tree(side.kit, side.leaves, [x, y, -0.05], h);
  }
  tree(kit, leaves, [15.6, 10.5, 0], 4.6, "bright", 0.8);
  belt(around.rear.leaves, [-9, 25], [26, 25], 6.5);
  belt(around.rear.leaves, [-3, 17], [18.5, 17], 2.9);
  belt(around.left.leaves, [-4, -5], [-4, 16], 2.6);
  belt(around.left.leaves, [-13, -3], [-13, 24], 6);
  belt(around.right.leaves, [29, -3], [29, 24], 6);
  lawn.into(kit, "foliage");
  leaves.into(kit);
}
