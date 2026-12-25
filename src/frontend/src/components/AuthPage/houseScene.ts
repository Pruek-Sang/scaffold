/**
 * Isometric drawing of the three sample houses on the sign-in page.
 *
 * Decoration only. The shapes and sizes are drawing units, not project data,
 * and nothing here reads or feeds a Run, the BIM services or the 3D viewer.
 * All markup is built from the constants in this file.
 */

type Point = readonly [x: number, y: number, z: number];
/** Light, middle and dark face of one matte material. */
type Tone = readonly [string, string, string];

/** A roof slope that folds open around its ridge. */
export interface RoofHinge {
  /** Corner points of each polygon inside the hinge group, in order. */
  shapes: Point[][];
  ridgeX: number;
  ridgeZ: number;
  angle: number;
}

export interface HouseScene {
  markup: string;
  hinges: RoofHinge[];
}

export const HOUSE_NAMES = [
  "บ้านจั่วดินเผา",
  "บ้านสวนลอยฟ้า",
  "บ้านจั่วคู่",
] as const;

const INK = "#2938398c";
const CLAY: Tone = ["#db896d", "#c06850", "#974734"];
const PLASTER: Tone = ["#fffcf3", "#eee9de", "#cfc8b9"];
const CONCRETE: Tone = ["#c0c9bd", "#939f97", "#65776f"];
const TYRE: Tone = ["#456064", "#36494a", "#263638"];
const GLASS: Tone = ["#c1e7e5", "#8cb9b8", "#517779"];
const WOOD: Tone = ["#dcb89c", "#c39877", "#987259"];
const SAGE: Tone = ["#a4b79e", "#87a28a", "#607f6e"];
const DUSK: Tone = ["#b6c3d3", "#94a9c1", "#71849e"];
const FRAME: Tone = ["#526362", "#3b504f", "#293c3c"];
const INDIGO: Tone = ["#465876", "#354660", "#243146"];
const COPPER: Tone = ["#cf795f", "#af5946", "#814332"];
const OAK: Tone = ["#dfbca0", "#c49971", "#976c4d"];
const STONE: Tone = ["#fdf7ea", "#eae0d1", "#c2b29e"];
const SLATE: Tone = ["#8092ac", "#536681", "#414f67"];

/** Projects a model point to the drawing plane. */
export function project([x, y, z]: Point): string {
  return `${+(x - y).toFixed(2)},${+((x + y) * 0.46 - z).toFixed(2)}`;
}

/** Points of one hinged polygon after the roof has opened by `amount` (0 to 1). */
export function openHinge(
  hinge: RoofHinge,
  shape: Point[],
  amount: number,
): string {
  const cos = Math.cos(hinge.angle * amount);
  const sin = Math.sin(hinge.angle * amount);
  return shape
    .map(([x, y, z]) => {
      const dx = x - hinge.ridgeX;
      const dz = z - hinge.ridgeZ;
      return project([
        hinge.ridgeX + cos * dx + sin * dz,
        y,
        hinge.ridgeZ - sin * dx + cos * dz,
      ]);
    })
    .join(" ");
}

export function buildHouseScene(): HouseScene {
  const out: string[] = [];
  const hinges: RoofHinge[] = [];
  let hingeShapes: Point[][] | null = null;

  // --- Drawing primitives -------------------------------------------------

  const open = (className: string, attributes = "") =>
    out.push(`<g class="${className}" ${attributes}>`);
  const close = () => out.push("</g>");

  function poly(points: Point[], fill: string, stroke = INK, width = 0.8) {
    hingeShapes?.push(points);
    out.push(
      `<polygon points="${points.map(project).join(" ")}" fill="${fill}" stroke="${stroke}" stroke-width="${width}"/>`,
    );
  }

  function line(points: Point[], color = INK, width = 0.9, attributes = "") {
    out.push(
      `<polyline points="${points.map(project).join(" ")}" stroke="${color}" stroke-width="${width}" fill="none" ${attributes}/>`,
    );
  }

  function dot([x, y, z]: Point, r: number, fill: string, edge = INK) {
    out.push(
      `<circle cx="${+(x - y).toFixed(2)}" cy="${+((x + y) * 0.46 - z).toFixed(2)}" r="${+r.toFixed(2)}" fill="${fill}" stroke="${edge}" stroke-width=".6"/>`,
    );
  }

  function flat(
    x: number,
    y: number,
    z: number,
    w: number,
    d: number,
    fill: string,
    stroke = INK,
    width = 0.65,
  ) {
    poly(
      [
        [x, y, z],
        [x + w, y, z],
        [x + w, y + d, z],
        [x, y + d, z],
      ],
      fill,
      stroke,
      width,
    );
  }

  function box(
    x: number,
    y: number,
    z: number,
    w: number,
    d: number,
    h: number,
    tone: Tone = PLASTER,
    width = 0.7,
  ) {
    poly(
      [
        [x, y + d, z],
        [x + w, y + d, z],
        [x + w, y + d, z + h],
        [x, y + d, z + h],
      ],
      tone[2],
      INK,
      width,
    );
    poly(
      [
        [x + w, y, z],
        [x + w, y + d, z],
        [x + w, y + d, z + h],
        [x + w, y, z + h],
      ],
      tone[1],
      INK,
      width,
    );
    flat(x, y, z + h, w, d, tone[0], INK, width);
  }

  // --- Site ---------------------------------------------------------------

  function person(x: number, y: number, z: number, shirt: string) {
    line(
      [
        [x - 1, y, z],
        [x, y, z + 5],
        [x + 2, y, z],
      ],
      INK,
      1.4,
    );
    line(
      [
        [x, y, z + 5],
        [x, y, z + 9],
      ],
      shirt,
      3.7,
    );
    dot([x, y, z + 11], 1.9, "#f1b783");
    dot([x, y, z + 12], 1.6, "#dfad60");
  }

  function car(x: number, y: number, z: number) {
    flat(x - 1, y - 2, z, 14, 24, "#4b342859", "none");
    for (const j of [2, 16]) box(x + 1, y + j, z, 11, 3, 3, TYRE);
    box(x, y, z + 2, 12, 21, 4, CLAY);
    box(x + 1, y + 4, z + 6, 10, 12, 3, GLASS);
    box(x + 0.6, y + 5, z + 9, 10.8, 10, 0.9, CLAY);
    for (const j of [1, 8]) box(x + j, y + 21, z + 3, 3, 0.5, 1, PLASTER, 0.35);
  }

  function tree(x: number, y: number, z: number, r: number, autumn = false) {
    flat(x - r * 0.6, y - r * 0.6, z, r * 2.1, r * 1.6, "#172e2933", "none");
    box(x - 1, y - 1, z, 2.1, 2.2, r * 2.5, WOOD, 0.4);
    for (let i = 0; i < 4; i++)
      line(
        [
          [x, y, z + r * 0.9],
          [
            x + Math.sin(i * 5) * r * 0.75,
            y + Math.cos(i * 5) * r * 0.6,
            z + r * 2.5,
          ],
        ],
        "#604b35",
        1.4,
      );
    const leaves = autumn
      ? ["#606a50", "#7b8565", "#99a177", "#b1ac7e", "#d1c99c"]
      : ["#50685e", "#657f6d", "#84977c", "#a3b295", "#bdc7a5"];
    const leaf = (n: number) => leaves[Math.min(4, n)] ?? INK;
    for (let i = 0; i < 18; i++) {
      const turn = i * 2.4;
      const ring = Math.floor(i / 4);
      const reach = (1 - 0.11 * ring) * r * 0.7;
      const u = x + Math.cos(turn) * reach;
      const v = y + Math.sin(turn) * reach;
      const w = z + (1.55 + ring * 0.41) * r;
      dot(
        [u, v, w],
        r * (0.48 + 0.12 * Math.sin(7 * i)),
        leaf(ring),
        "#33422720",
      );
      dot([u - 1, v - 1, w + 1], r * 0.27, leaf(ring + 1), "none");
    }
  }

  function hedge(x: number, y: number, z: number, count: number) {
    for (let i = 0; i < count; i++) {
      dot(
        [x + 4 * i, y, z + 3],
        4.7,
        i % 3 ? "#819671" : "#5d745a",
        "#39472c22",
      );
      dot([x + 4 * i, y, z + 5.6], 2.8, i % 2 ? "#95a783" : "#abb595", "none");
    }
  }

  function site() {
    const guide = 'class="house-guide"';
    for (const x of [-35, 0, 82, 164, 215])
      line(
        [
          [x, -76, -6],
          [x, 248, -6],
        ],
        "#38544b69",
        0.6,
        guide,
      );
    for (const y of [-28, 0, 63, 126, 180])
      line(
        [
          [-97, y, -6],
          [260, y, -6],
        ],
        "#38544b69",
        0.6,
        guide,
      );
    for (const y of [0, 126])
      for (const x of [0, 164])
        line(
          [
            [x, y, -4],
            [x, y, 222],
          ],
          "#566b6688",
          0.7,
          `stroke-dasharray="3 5" ${guide}`,
        );
    for (let i = 1; i < 6; i++)
      flat(-30 + i, -25 + i, -11 - 2 * i, 248, 207, "#3148360c", "none");
    box(-33, -26, -9, 247, 206, 8, PLASTER);
    box(-31, -24, -1, 243, 202, 2, ["#bcc6a9", "#929f87", "#828c77"]);
    flat(171, -23, 1.5, 39, 199, "#ded8cb");
    for (let y = -22; y < 176; y += 12)
      line(
        [
          [171, y, 1.6],
          [210, y, 1.6],
        ],
        "#b2aa9e",
        0.42,
      );
    for (let i = 0; i < 11; i++)
      flat(65, 128 + 4.6 * i, 1.7, 31, 4, "#f3eee1", "#a29c8f", 0.4);
    for (let i = 0; i < 7; i++)
      flat(101 + 10 * i, 157, 1.8, 9, 10, "#e7e0cc", "#adad90", 0.4);
    box(-17, -11, 1, 190, 153, 4, CONCRETE);
    box(-14, -8, 5, 185, 149, 4, PLASTER);
    for (const x of [-2, 78, 160])
      for (const y of [0, 60, 121]) box(x - 2, y - 2, 9, 10, 10, 6, SLATE);
    open("house-car", 'transform="translate(7 87) scale(1.48)"');
    car(55, -14, 2);
    close();
    tree(-20, 12, 1, 8);
    tree(-19, 51, 1, 11, true);
    tree(136, -14, 1, 13);
    hedge(-22, 93, 1, 4);
    hedge(169, -15, 1, 9);
    hedge(13, -17, 1, 9);
    for (const i of [0, 1, 2])
      box(59, 142 + 4 * i, 1, 43, 4, 10 - 3 * i, PLASTER);
  }

  function garden() {
    box(110, 137, 1, 50, 18, 5, STONE);
    hedge(114, 143, 6, 11);
    hedge(114, 150, 6, 11);
    tree(-15, 134, 1, 14);
    tree(21, 157, 1, 10, true);
    hedge(29, 159, 1, 7);
    tree(163, 150, 1, 11);
    tree(200, 5, 1, 10, true);
    person(78, 165, 2, "#c46b49");
    person(89, 162, 2, "#567988");
  }

  // --- Building parts -----------------------------------------------------

  /** Glazed opening with frame, mullions and reflections. `side` faces east. */
  function glazing(
    x: number,
    y: number,
    z: number,
    w: number,
    h: number,
    side: boolean,
    tone: Tone = FRAME,
    panels = 3,
  ) {
    const at = (along: number, up: number, out = 0): Point =>
      side ? [x + out, y + along, z + up] : [x + along, y + out, z + up];
    const face = (
      a: number,
      b: number,
      c: number,
      d: number,
      fill: string,
      out = 0,
    ) =>
      poly(
        [at(a, b, out), at(c, b, out), at(c, d, out), at(a, d, out)],
        fill,
        INK,
        0.55,
      );
    face(0, 0, w, h, side ? "#729190" : "#47656a");
    const t = w / panels;
    for (let j = 0; j < panels; j++) {
      const s = t * j;
      poly(
        [
          at(s + 1, h * 0.42),
          at(s + t - 1, h * 0.62),
          at(s + t - 1, h - 1),
          at(s + 1, h - 1),
        ],
        side ? "#98acab" : "#6e8a8b",
        "none",
      );
      poly(
        [
          at(s + 1, 1),
          at(s + 1, h * 0.54),
          at(s + t - 1, h * 0.28),
          at(s + t - 1, 1),
        ],
        "#1c393933",
        "none",
      );
      line(
        [at(s + t * 0.18, h * 0.66), at(s + t * 0.53, h * 0.83)],
        "#e6f2e95c",
        1.1,
      );
      face(s, 0, s + 1.5, h, tone[2], 0.5);
    }
    face(w - 1.5, 0, w, h, tone[2], 0.5);
    face(0, h - 2, w, h, tone[1], 0.8);
    face(0, 0, w, 1.8, tone[2], 0.8);
    if (h > 38) face(0, h * 0.76, w, h * 0.76 + 1.2, tone[1], 1);
  }

  /** Wall panel with vertical battens. */
  function battens(
    x: number,
    y: number,
    z: number,
    w: number,
    d: number,
    h: number,
    tone: Tone,
    side = false,
  ) {
    box(x, y, z, w, d, h, tone);
    for (let i = 2; i < (side ? d : w); i += 3.6)
      line(
        side
          ? [
              [x + w, y + i, z],
              [x + w, y + i, z + h],
            ]
          : [
              [x + i, y + d, z],
              [x + i, y + d, z + h],
            ],
        "#50332961",
        0.6,
      );
  }

  function upperRoom(
    x: number,
    y: number,
    z: number,
    w: number,
    d: number,
    h: number,
    frame: Tone,
  ) {
    box(x, y, z, w, d, h, SAGE);
    glazing(x + 4, y + d + 0.4, z + 2, w - 10, h - 6, false, frame, 4);
    glazing(x + w + 0.3, y + 5, z + 5, d - 11, h - 10, true, frame, 3);
    for (let i = 0; i < 5; i++)
      box(x + w - 13 + i * 3, y + d + 1, z, 1.25, 2, h, OAK, 0.4);
  }

  function pergola(
    x: number,
    y: number,
    z: number,
    w: number,
    d: number,
    h: number,
  ) {
    for (const a of [x, x + w - 2])
      for (const b of [y, y + d - 2]) box(a, b, z, 2, 2, h, INDIGO);
    for (const b of [y, y + d - 2]) box(x, b, z + h, w, 2, 2, INDIGO);
    for (let i = 0; i <= w; i += 6)
      box(x + i, y - 1, z + h + 2, 2, d + 2, 1.8, OAK);
  }

  /** One plain matte slope of a gable roof. The west slope opens on a hinge. */
  function roofSlope(
    x: number,
    z: number,
    w: number,
    rise: number,
    tone: Tone,
    slope: "west" | "east",
    overhang: number,
    angle: number,
  ) {
    const east = slope === "east";
    const front = -overhang;
    const back = 126 + overhang;
    const ridge = x + w / 2;
    const left = east ? ridge : x - overhang;
    const right = east ? x + w + overhang : ridge;
    const leftZ = east ? z + rise : z;
    const rightZ = east ? z : z + rise;
    const at = (n: number, y: number): Point => [
      left + (right - left) * n,
      y,
      leftZ + (rightZ - leftZ) * n,
    ];
    if (!east) {
      hingeShapes = [];
      hinges.push({
        shapes: hingeShapes,
        ridgeX: right,
        ridgeZ: rightZ,
        angle,
      });
      open("house-hinge");
    }
    poly(
      [
        [left, back, leftZ - 4],
        [right, back, rightZ - 4],
        at(1, back),
        at(0, back),
      ],
      tone[2],
    );
    poly(
      [
        [right, back, rightZ - 4],
        [right, front, rightZ - 4],
        at(1, front),
        at(1, back),
      ],
      tone[1],
    );
    poly(
      [at(0, front), at(1, front), at(1, back), at(0, back)],
      tone[east ? 0 : 1],
    );
    if (!east) {
      close();
      hingeShapes = null;
      return;
    }
    line([at(0, front), at(0, back)], tone[2], 3);
    line([at(0, front), at(0, back)], tone[0], 1.35);
    // Skylight
    const from = front + 126 * 0.26;
    const to = front + 126 * 0.54;
    poly(
      [at(0.27, from), at(0.69, from), at(0.69, to), at(0.27, to)],
      "#405561",
      INK,
      2.4,
    );
    for (let i = 1; i < 4; i++) {
      const y = from + ((to - from) * i) / 4;
      line([at(0.27, y), at(0.69, y)], "#a6b9be", 0.6);
    }
    line([at(0.48, from), at(0.48, to)], "#a0b2b5", 0.8);
  }

  function gableEnd(x: number, w: number, h: number, tone: Tone) {
    const y = 126;
    const z = 76;
    poly(
      [
        [x, y, z],
        [x + w, y, z],
        [x + w / 2, y, z + h],
      ],
      tone[2],
    );
    for (let j = 4; j < w; j += 4)
      line(
        [
          [x + j, y, z],
          [x + j, y, z + 2 * h * Math.min(j / w, 1 - j / w)],
        ],
        "#52382d55",
        0.65,
      );
    poly(
      [
        [x + w * 0.29, y, z + 1],
        [x + w * 0.71, y, z + 1],
        [x + w / 2, y, z + h * 0.76],
      ],
      "#557073",
      INK,
      1.3,
    );
    line(
      [
        [x + w * 0.5, y, z],
        [x + w * 0.5, y, z + h * 0.76],
      ],
      INK,
      1.5,
    );
  }

  /** Pipe or conduit run with a moving highlight. */
  function run(points: Point[], color: string, width: number) {
    line(points, INK, width + 1.7);
    line(points, color, width);
    line(points, "#fff8d3", 2.15, 'class="house-flow" stroke-dasharray="9 22"');
    for (const end of [points[0], points[points.length - 1]])
      if (end) dot(end, width * 0.84, color);
  }

  function floorSlab(house: number) {
    box(-5, -3, 15, 174, 134, 5, PLASTER);
    flat(0, 0, 20, 164, 126, house === 1 ? "#e9e7db" : "#e5ccb1");
    for (let x = 7; x < 164; x += 7)
      line(
        [
          [x, 1, 20],
          [x, 125, 20],
        ],
        "#917e6766",
        0.5,
      );
    box(-9, 130, 11, 180, 11, 4, WOOD);
    for (let x = -8; x < 170; x += 6)
      line(
        [
          [x, 130, 15],
          [x, 141, 15],
        ],
        "#6d5231",
        0.5,
      );
  }

  function furniture(house: number) {
    const bed = house === 1 ? 80 : 12;
    box(bed, 15, 20, 49, 48, 6, WOOD);
    box(bed, 14, 26, 49, 48, 5, PLASTER);
    for (const i of [3, 26]) box(bed + i, 17, 31, 19, 10, 3, PLASTER);
    box(bed, 33, 31, 49, 29, 4, house === 2 ? SLATE : CLAY);
    box(bed, 33, 35, 49, 4, 0.9, STONE);
    box(bed - 4, 15, 20, 3, 48, 12, OAK);

    const table = house === 1 ? 15 : 97;
    box(table, 20, 20, 41, 24, 14, OAK);
    box(table - 1, 19, 34, 43, 26, 2, PLASTER);
    flat(table + 6, 23, 36, 18, 14, "#80b7bb");
    for (const i of [10, 31]) box(table + i, 48, 20, 9, 9, 10, INDIGO);

    const sofa = house === 2 ? 20 : 79;
    flat(sofa - 6, 74, 20, 74, 41, house === 0 ? "#99b7aa" : "#ccac8e");
    box(sofa, 96, 20, 60, 18, 7, PLASTER);
    box(sofa, 111, 26, 60, 4, 10, WOOD);
    for (let i = 0; i < 3; i++)
      box(sofa + 1 + i * 20, 96, 27, 18, 14, 3, STONE);
    box(sofa + 13, 77, 20, 29, 11, 7, WOOD);
    box(sofa + 12, 76, 27, 31, 13, 1, PLASTER);
    dot([sofa + 19, 83, 29], 2.8, "#71865a");

    const bath = house === 2 ? 113 : 18;
    box(bath, 78, 20, 30, 24, 12, PLASTER);
    flat(bath + 2, 80, 32, 26, 20, "#93c6c8");
    dot([bath + 12, 87, 32], 1.6, "#fff");
  }

  function waterSupply(house: number) {
    const sink = house === 1 ? 29 : 111;
    const tub = house === 2 ? 125 : 30;
    run(
      [
        [sink, 28, 35],
        [sink, 28, 71],
        [153, 28, 71],
        [153, 110, 71],
        [153, 110, 20],
      ],
      "#227d99",
      3,
    );
    run(
      [
        [tub, 87, 33],
        [tub, 87, 70],
        [10, 87, 70],
        [10, 14, 70],
        [sink, 14, 70],
        [sink, 28, 70],
      ],
      "#65b1c8",
      3,
    );
  }

  function drainage(house: number) {
    const tub = house === 2 ? 125 : 30;
    const sink = house === 1 ? 29 : 111;
    run(
      [
        [sink, 28, 20],
        [sink, 28, 11],
        [sink, 84, 11],
        [tub, 84, 11],
        [tub, 87, 20],
      ],
      "#459ab0",
      4,
    );
    run(
      [
        [tub, 84, 11],
        [tub, 125, 11],
        [169, 125, 11],
        [169, 140, 2],
      ],
      "#2c8090",
      4,
    );
  }

  function lighting(house: number) {
    const lamp = house === 2 ? 50 : 110;
    run(
      [
        [151, 5, 25],
        [151, 5, 74],
        [66, 5, 74],
        [66, 64, 74],
        [lamp, 64, 74],
        [lamp, 88, 74],
      ],
      "#cc6535",
      2.7,
    );
    run(
      [
        [66, 64, 74],
        [36, 64, 74],
        [36, 26, 74],
      ],
      "#e4a54c",
      2.7,
    );
    const lamps: [number, number][] = [
      [36, 26],
      [66, 64],
      [lamp, 88],
    ];
    for (const [x, y] of lamps) {
      line(
        [
          [x, y, 74],
          [x, y, 66],
        ],
        INK,
        1,
      );
      dot([x, y, 65], 9, "#f9b02444", "none");
      dot([x, y, 65], 4.7, "#fff6bb");
      dot([x, y, 65], 2.5, "#ffbd36", "none");
    }
  }

  // --- Houses -------------------------------------------------------------

  /**
   * One separable piece. `x` and `y` are its travel on the drawing plane,
   * `start` is when it begins to move, `depth` is its pointer parallax.
   */
  function part(
    name: string,
    x: number,
    y: number,
    start: number,
    draw: () => void,
    depth = 1,
  ) {
    open(
      `house-part house-${name}`,
      `data-part="${name}" data-shift="${x} ${y} ${start} ${depth}"`,
    );
    draw();
    close();
  }

  function house(k: number) {
    /** Picks the value for this house: clay gable, sky garden, twin gable. */
    const pick = <T>(clay: T, sky: T, twin: T): T =>
      k === 0 ? clay : k === 1 ? sky : twin;
    open("house-building");

    part("drains", 23, 11, 0.44, () => drainage(k));
    part("slab", -8, -57, 0.38, () => floorSlab(k));
    part("rear", -33, -90, 0.28, () => {
      box(0, 0, 20, 164, 4, 56, PLASTER);
      box(0, 4, 20, 4, 122, 56, STONE);
      glazing(11, 4.1, 32, 49, 36, false, INDIGO);
      glazing(98, 4.1, 32, 56, 36, false, INDIGO);
      glazing(4.1, 20, 32, 40, 36, true, INDIGO);
      for (const x of [0, 79, 160]) box(x, 0, 20, 4, 4, 56, INDIGO);
    });
    part("dividers", 12, -75, 0.31, () => {
      box(pick(73, 68, 73), 4, 20, 3, 50, 43, PLASTER);
      box(4, 66, 20, 48, 3, 42, PLASTER);
      if (k === 2) box(109, 71, 20, 3, 28, 33, OAK);
      if (k === 1) box(74, 66, 20, 51, 3, 40, STONE);
    });
    part("inside", -5, -67, 0.33, () => furniture(k));
    part("frame", 5, -51, 0.34, () => {
      for (const x of [0, 81, 160])
        box(x, 122, 20, 4, 4, 56, pick(WOOD, PLASTER, WOOD));
      box(160, 59, 20, 4, 4, 56, SLATE);
    });
    part("side", 121, 51, 0.12, () => {
      box(160, 0, 20, 4, 126, 56, pick(PLASTER, SAGE, DUSK));
      glazing(164.2, 7, 24, 48, 47, true);
      glazing(164.2, 72, 22, 50, 49, true);
      battens(164, 56, 21, 3, 15, 54, pick(OAK, SAGE, INDIGO), true);
      box(164, 2, 70, 2, 122, 5, pick(COPPER, SAGE, INDIGO));
    });
    part(
      "facade",
      -160,
      14,
      0.1,
      () => {
        battens(0, 122, 20, 63, 4, 56, pick(OAK, SAGE, INDIGO));
        glazing(6, 126, 28, 49, 39, false);
        for (let x = 6; x < 26; x += 3.5)
          box(x, 127, 23, 1.4, 2, 47, pick(OAK, SAGE, SLATE), 0.4);
        box(62, 122, 20, 37, 4, 56, PLASTER);
        battens(67, 126, 20, 24, 1, 43, pick(OAK, INDIGO, OAK));
        line(
          [
            [86, 128, 32],
            [86, 128, 44],
          ],
          "#fff5d2",
          1.6,
        );
        box(99, 122, 20, 65, 4, 56, pick(PLASTER, PLASTER, DUSK));
        glazing(101, 126, 21, 60, 49, false, FRAME, 4);
        box(0, 123, 71, 164, 4, 5, pick(PLASTER, PLASTER, INDIGO));
        if (k === 0) gableEnd(0, 164, 44, WOOD);
        if (k === 2) {
          gableEnd(0, 78, 49, INDIGO);
          gableEnd(78, 86, 31, SLATE);
        }
      },
      2,
    );
    part(
      "canopy",
      -202,
      74,
      0.15,
      () => {
        box(54, 126, 63, 52, 17, 3, pick(WOOD, SAGE, INDIGO));
        for (const x of [55, 102]) box(x, 140, 14, 2, 2, 49, INDIGO);
        for (let x = 56; x < 105; x += 4)
          box(x, 126, 66, 1.2, 17, 1.1, OAK, 0.4);
        box(55, 130, 15, 50, 11, 5, SLATE);
      },
      2,
    );
    part("water", 5, -107, 0.19, () => waterSupply(k));
    part("power", -9, -144, 0.18, () => lighting(k));

    if (k === 0) {
      const slope = (side: "west" | "east") => () =>
        roofSlope(0, 79, 164, 45, COPPER, side, 7, 0.38);
      part("west", -140, -78, 0.05, slope("west"), 2);
      part("east", 112, -126, 0, slope("east"), 2);
    } else if (k === 1) {
      part(
        "west",
        -109,
        -105,
        0.06,
        () => {
          box(-7, -6, 76, 179, 140, 6, PLASTER);
          flat(-4, -4, 82, 172, 134, "#a0b4a0");
          box(-6, 131, 82, 178, 3, 5, PLASTER);
          box(169, -5, 82, 3, 136, 5, PLASTER);
          box(10, 107, 82, 50, 13, 4, OAK);
          hedge(15, 114, 86, 11);
          pergola(12, 14, 82, 48, 62, 26);
          box(13, 84, 82, 32, 15, 5, PLASTER);
        },
        2,
      );
      part(
        "east",
        104,
        -122,
        0,
        () => {
          upperRoom(72, 4, 82, 90, 84, 42, INDIGO);
          box(67, 1, 124, 103, 97, 5, PLASTER);
          flat(71, 6, 129, 94, 88, "#a7bba5");
          box(84, 19, 129, 65, 46, 3, INDIGO);
          for (const x of [86, 107, 128])
            for (const y of [21, 43])
              flat(x, y, 132, 19, 20, "#506a6f", "#bed0c6", 0.65);
        },
        2,
      );
    } else {
      const tall = (side: "west" | "east") => () =>
        roofSlope(0, 79, 78, 47, INDIGO, side, 4, 0.77);
      const low = (side: "west" | "east") => () =>
        roofSlope(78, 79, 86, 30, SLATE, side, 4, 0.77);
      part("west", -150, -55, 0, tall("west"), 2);
      part("west-ridge", -108, -116, 0.06, tall("east"), 2);
      part("east-ridge", 51, -112, 0.05, low("west"), 2);
      part("east", 107, -115, 0, low("east"), 2);
    }
    close();
  }

  open("house-camera", 'stroke-linejoin="round" stroke-linecap="round"');
  site();
  open("house-garden");
  garden();
  close();
  for (let k = 0; k < HOUSE_NAMES.length; k++) house(k);
  close();

  return { markup: out.join(""), hinges };
}
