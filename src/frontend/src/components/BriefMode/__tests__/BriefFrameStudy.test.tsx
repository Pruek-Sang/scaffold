import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { CardPreview, FrameStudy } from "../../../services/scaffoldApi";
import { BriefConfigurator } from "../BriefConfigurator";
import { BriefFrameStudy } from "../BriefFrameStudy";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  Reflect.deleteProperty(document, "fonts");
});

// Deliberately asymmetric room positions, identical measured areas.
function side(x: number): FrameStudy["sides"]["left"] {
  return {
    outline_m: [
      [0, 0],
      [7, 0],
      [7, 6],
      [0, 6],
      [0, 0],
    ],
    rooms: [
      {
        code: "BED-01",
        type: "bedroom",
        category: "interior",
        clear_polygon_m: [
          [x, 1],
          [x + 3, 1],
          [x + 3, 4],
          [x, 4],
          [x, 1],
        ],
        net_m2: 9,
      },
    ],
    openings: [
      {
        axis_m: [
          [x, 1],
          [x + 1, 1],
        ],
        subtype: "window",
      },
    ],
    gross_m2: 42,
    interior_total_m2: 9,
    areas_m2: {
      interior: 9,
      terrace: 0,
      carport: 30,
      walls: 2,
      thresholds: 1,
      stairs: 0,
      void: 0,
      courtyard: 0,
    },
  };
}

it("keeps mirrored previews local, uses server areas and shows lot constraints", () => {
  const study: FrameStudy = {
    archetype_id: "SC-1F-HIP",
    profile: "single",
    primary_hand: "left",
    catalog_version: "1.0.1",
    status: "PRELIMINARY_HOLD",
    parking_count: 1,
    width_m: 7,
    depth_m: 6,
    wall_mm: 150,
    required_width_m: 11,
    required_depth_m: 13,
    lot: "TOO_SMALL",
    sides: { left: side(1), right: side(3) },
  };
  render(<BriefFrameStudy study={study} />);
  expect(screen.getByText(/พื้นที่ภายในสุทธิ 9.00/)).toBeTruthy();
  expect(screen.getByText(/กรอบบ้านใหญ่เกิน/)).toBeTruthy();
  expect(screen.getByText(/PRELIMINARY \/ NOT FOR CONSTRUCTION/)).toBeTruthy();
  const polygon = () =>
    screen.getByRole("img").querySelector("polygon")?.getAttribute("points");
  expect(polygon()).toContain("1,5");
  fireEvent.click(screen.getByRole("button", { name: /ห้องนอน 1/ }));
  expect(screen.getByText(/3.00 × 3.00 ม./)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "จอดขวา" }));
  expect(screen.getByRole("img", { name: /จอดขวา/ })).toBeTruthy();
  expect(polygon()).toContain("3,5");
  expect(screen.queryByRole("radio")).toBeNull();
});

it("separates the selected floor from the two-floor total", () => {
  const both = { ...side(1), upper: side(3), interior_total_m2: 18 };
  const study: FrameStudy = {
    archetype_id: "SC-2F-SHED",
    profile: "two_storey",
    primary_hand: "left",
    catalog_version: "1.0.1",
    status: "PRELIMINARY_HOLD",
    parking_count: 2,
    width_m: 7,
    depth_m: 6,
    wall_mm: 150,
    required_width_m: 11,
    required_depth_m: 13,
    lot: "NEEDS_REVIEW",
    sides: { left: both, right: both },
  };
  render(<BriefFrameStudy study={study} />);
  fireEvent.click(screen.getByRole("button", { name: "ชั้น 2" }));
  expect(screen.getByText(/พื้นที่ภายในสุทธิ 18.00/)).toBeTruthy();
  expect(screen.getByText(/พื้นที่วัดจากผังชั้น 2/)).toBeTruthy();
  expect(
    screen.getByRole("img").querySelector("polygon")?.getAttribute("points"),
  ).toContain("3,5");
});

const quad = (
  x0: number,
  y0: number,
  x1: number,
  y1: number,
): [number, number][] => [
  [x0, y0],
  [x1, y0],
  [x1, y1],
  [x0, y1],
  [x0, y0],
];

// Display input on the 7 × 6 m test frame, not the stair of any house.
function stairAt(hand: "left" | "right") {
  const place = (x0: number, y0: number, x1: number, y1: number) =>
    hand === "left" ? quad(x0, y0, x1, y1) : quad(7 - x1, y0, 7 - x0, y1);
  return {
    level_mm: 3150,
    riser_count: 18,
    rise_mm: 175,
    going_mm: 260,
    access_width_mm: 1000,
    headroom: "needs_data",
    reservation_polygon_m: place(0, 4, 4, 6),
    slab_opening_polygon_m: place(0, 4, 3, 6),
    treads_m: [place(1, 4, 1.5, 5), place(1.5, 4, 2, 5)],
  };
}

function twoFloors(
  profile: FrameStudy["profile"],
  stairOf: (hand: "left" | "right") => FrameStudy["sides"]["left"]["stair"],
): FrameStudy {
  const tall = profile === "loft" || profile === "double_height";
  const plan = (hand: "left" | "right"): FrameStudy["sides"]["left"] => {
    const stair = stairOf(hand)!;
    const upper = side(3);
    if (tall)
      upper.rooms.push({
        code: "VOID-01",
        type: "void",
        category: "void",
        clear_polygon_m: quad(1, 0, 3, 1),
        net_m2: 2,
      });
    return {
      ...side(1),
      // The API leaves the slab opening of the lower floor empty.
      stair: { ...stair, slab_opening_polygon_m: [] },
      upper: { ...upper, stair },
    };
  };
  return {
    archetype_id: "TEST-2F",
    profile,
    primary_hand: profile === "split_wings" ? "right" : "left",
    catalog_version: "1.0.1",
    status: "PRELIMINARY_HOLD",
    parking_count: 2,
    width_m: 7,
    depth_m: 6,
    wall_mm: 150,
    required_width_m: 11,
    required_depth_m: 13,
    lot: "NEEDS_REVIEW",
    sides: { left: plan("left"), right: plan("right") },
  };
}

it.each([
  ["two_storey", false],
  ["split_wings", false],
  ["loft", true],
  ["double_height", true],
] as const)(
  "explains the dashed lines of a %s house on the floor that has them",
  (profile, tall) => {
    const { container } = render(
      <BriefFrameStudy study={twoFloors(profile, stairAt)} />,
    );
    const pressed = (name: string) =>
      screen.getByRole("button", { name }).getAttribute("aria-pressed");
    const opening = () =>
      container
        .querySelector('polygon[stroke="#bf8535"]')
        ?.getAttribute("points");
    const first = profile === "split_wings" ? "จอดขวา" : "จอดซ้าย";
    expect(pressed(first)).toBe("true");
    for (const [hand, points] of [
      ["จอดซ้าย", "0,2 3,2 3,0 0,0 0,2"],
      ["จอดขวา", "4,2 7,2 7,0 4,0 4,2"],
    ] as const) {
      fireEvent.click(screen.getByRole("button", { name: hand }));
      fireEvent.click(screen.getByRole("button", { name: "ชั้น 1" }));
      const treads = () =>
        container.querySelectorAll('polygon[stroke-width="0.035"]').length;
      expect(treads()).toBe(2);
      expect(opening()).toBeUndefined();
      expect(screen.queryByText(/เส้นประ/)).toBeNull();

      fireEvent.click(screen.getByRole("button", { name: "ชั้น 2" }));
      expect(treads()).toBe(2);
      expect(opening()).toBe(points);
      expect(screen.getByText(/เส้นประในกรอบบันได/)).toBeTruthy();
      // The tall space keeps its own number and its own line.
      const hall = screen.queryByText(/ช่องโถงสูง/)?.textContent;
      if (tall) expect(hall).toContain("เส้นประที่หมายเลข 2");
      else expect(hall).toBeUndefined();
      expect(screen.queryByText(/ความสูงใต้จั่ว/) !== null).toBe(
        profile === "loft",
      );
      expect(screen.queryByText(/ต้องทวนพื้นต่างระดับ/) !== null).toBe(
        profile === "split_wings",
      );
      expect(screen.getByText(/ยังวัดระยะเหนือศีรษะไม่ได้/)).toBeTruthy();
      expect(screen.getByText(/^HOLD/)).toBeTruthy();
      expect(
        screen.getByText(/PRELIMINARY \/ NOT FOR CONSTRUCTION/),
      ).toBeTruthy();
    }
  },
);

it("says headroom data is missing only when the server says so", () => {
  const { headroom: _, ...unstated } = stairAt("left");
  render(<BriefFrameStudy study={twoFloors("two_storey", () => unstated)} />);
  expect(screen.queryByText(/ยังวัดระยะเหนือศีรษะไม่ได้/)).toBeNull();
  // The stair itself still has to be reviewed.
  expect(screen.getByText(/ยังต้องตรวจระยะเหนือศีรษะ/)).toBeTruthy();
});

// Display input for the 11.50 × 10.50 m frame, not a recorded API response.
// test_brief_configuration.py checks the same figures on the API itself.
// Code, use and clear left, front, right and back faces with the bay on the left.
const hipRooms: [string, string, number, number, number, number][] = [
  ["PARK-01", "parking", 0.15, 0.15, 5.65, 5.65],
  ["TERR-01", "terrace", 5.8, 0.15, 8.6, 1.35],
  ["LIV-01", "living_room", 5.8, 1.5, 8.6, 5.65],
  ["BED-03", "bedroom", 8.75, 0.15, 11.35, 3.4],
  ["DIN-01", "dining_room", 8.75, 3.55, 11.35, 6.9],
  ["UTL-01", "utility", 0.15, 5.8, 1.65, 6.9],
  ["HALL-01", "hallway", 1.8, 5.8, 8.6, 6.9],
  ["BED-01", "bedroom", 0.15, 7.05, 3.1, 10.35],
  ["BED-02", "bedroom", 3.25, 7.05, 6, 10.35],
  ["BATH-01", "bathroom", 6.15, 7.05, 7.5, 10.35],
  ["BATH-02", "bathroom", 7.65, 7.05, 9, 10.35],
  ["KIT-01", "kitchen", 9.15, 7.05, 11.35, 10.35],
];

function hipSide(hand: "left" | "right"): FrameStudy["sides"]["left"] {
  return {
    outline_m: [
      [0, 0],
      [11.5, 0],
      [11.5, 10.5],
      [0, 10.5],
      [0, 0],
    ],
    rooms: hipRooms.map(([code, type, left, front, right, back]) => {
      const x0 = hand === "left" ? left : 11.5 - right;
      const x1 = hand === "left" ? right : 11.5 - left;
      return {
        code,
        type,
        category:
          type === "parking"
            ? "carport"
            : type === "terrace"
              ? "terrace"
              : "interior",
        clear_polygon_m: [
          [x0, front],
          [x1, front],
          [x1, back],
          [x0, back],
          [x0, front],
        ],
        net_m2: (right - left) * (back - front),
      };
    }),
    openings: [],
    gross_m2: 120.75,
    interior_total_m2: 72.89,
    areas_m2: {
      interior: 72.89,
      carport: 30.25,
      terrace: 3.36,
      // Only their sum, 14.25, belongs to the frame. This split is made up.
      walls: 12,
      thresholds: 2.25,
      stairs: 0,
      void: 0,
      courtyard: 0,
    },
  };
}

const hipStudy: FrameStudy = {
  archetype_id: "SC-1F-HIP",
  profile: "single",
  primary_hand: "left",
  catalog_version: "1.0.1",
  status: "PRELIMINARY_HOLD",
  parking_count: 2,
  width_m: 11.5,
  depth_m: 10.5,
  wall_mm: 150,
  required_width_m: 15.5,
  required_depth_m: 15.5,
  lot: "NEEDS_REVIEW",
  sides: { left: hipSide("left"), right: hipSide("right") },
};

it("shows the whole 11.50 × 10.50 m frame with its two-car bay on either hand", () => {
  const { container } = render(<BriefFrameStudy study={hipStudy} />);
  const text = () => container.textContent!.replace(/\s+/g, " ");
  const bayLeft = () => {
    const points = screen
      .getByRole("img")
      .querySelector("polygon")!
      .getAttribute("points")!;
    return Math.min(...points.split(" ").map((p) => Number(p.split(",")[0])));
  };
  fireEvent.click(screen.getByRole("button", { name: /โรงรถ/ }));
  for (const [hand, left] of [
    ["จอดซ้าย", 0.15],
    ["จอดขวา", 5.85],
    ["จอดซ้าย", 0.15],
  ] as const) {
    fireEvent.click(screen.getByRole("button", { name: hand }));
    const plan = screen.getByRole("img", {
      name: `ผังร่าง${hand} กว้าง 11.5 ลึก 10.5 เมตร`,
    });
    expect(plan.getAttribute("viewBox")).toBe("0 0 11.5 10.5");
    expect(bayLeft()).toBeCloseTo(left);
    // The measured figures stay the same when the bay changes side.
    for (const shown of [
      "พื้นที่ภายในสุทธิ 72.89 ตร.ม.",
      "กรอบชั้นล่าง 11.5 × 10.5 ม.",
      "โรงรถ · 5.50 × 5.50 ม.",
      "ภายในรวมทางเดิน 72.89 · โรงรถ 2 คัน 30.25 · เฉลียงและระเบียง 3.36",
      "กรอบชั้น 1 รวม 120.75 ตร.ม.",
      "สมมติผนัง 150 มม.",
    ])
      expect(text()).toContain(shown);
    expect(screen.getAllByRole("button", { name: /ห้องนอน/ })).toHaveLength(3);
    expect(screen.getAllByRole("button", { name: /ห้องน้ำ/ })).toHaveLength(2);
    // One floor has no stair, so nothing here may speak of one.
    expect(text()).not.toMatch(/เส้นประ|บันได|เหนือศีรษะ|ช่องโถงสูง/);
  }
});

const hipNames = [
  "โรงรถ",
  "เฉลียง 1",
  "รับแขก",
  "ห้องนอน 3",
  "รับประทานอาหาร",
  "ซักล้าง",
  "ทางเดิน",
  "ห้องนอน 1",
  "ห้องนอน 2",
  "ห้องน้ำ 1",
  "ห้องน้ำ 2",
  "ครัว",
];

// jsdom has no layout, so the plan width is given here in screen pixels.
function measuredPlan() {
  let report = (_width: number) => {};
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(callback: ResizeObserverCallback) {
        report = (width) =>
          callback(
            [{ contentRect: { width } } as ResizeObserverEntry],
            this as unknown as ResizeObserver,
          );
      }
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
  return (width: number) => act(() => report(width));
}

function keyRows() {
  const rows = document.querySelectorAll(".brief-study figure li");
  return [...rows].map((li) => li.textContent);
}

it("names every room at a readable size on narrow and wide screens", () => {
  const resize = measuredPlan();
  render(<BriefFrameStudy study={hipStudy} />);
  const inPlan: number[] = [];
  for (const planPx of [277, 344, 407]) {
    resize(planPx);
    const metre = planPx / 11.5;
    let named = 0;
    for (const hand of ["left", "right"] as const) {
      fireEvent.click(
        screen.getByRole("button", {
          name: hand === "left" ? "จอดซ้าย" : "จอดขวา",
        }),
      );
      const plan = screen.getByRole("img");
      expect(plan.getAttribute("viewBox")).toBe("0 0 11.5 10.5");
      const groups = [...plan.querySelectorAll("g")];
      expect(groups).toHaveLength(12);
      const key = keyRows();
      named = 0;
      groups.forEach((group, index) => {
        const name = hipNames[index]!;
        const texts = [...group.querySelectorAll("text")];
        const lines = texts.map((text) => text.textContent!);
        const number = String(index + 1);
        const shown = lines.join("").includes(name);
        if (shown) named += 1;
        // A room suffix must never satisfy the independent index check.
        if (lines.length > 1) {
          expect(lines[0]).toBe(`#${number}`);
          expect(lines.slice(1).join("")).toBe(name);
        } else {
          expect(lines).toEqual([shown ? `${number} · ${name}` : number]);
        }
        expect(key.includes(`${number} · ${name}`)).toBe(!shown);

        const corners = hipSide(hand).rooms[index]!.clear_polygon_m;
        const xs = corners.map(([x]) => x);
        const ys = corners.map(([, y]) => 10.5 - y);
        for (const text of texts) {
          const size = Number(text.getAttribute("font-size"));
          expect(size * metre).toBeGreaterThanOrEqual(13.99);
          // Clear of the walls, where every window and doorway is drawn.
          const half = size / 2;
          const x = Number(text.getAttribute("x"));
          const y = Number(text.getAttribute("y"));
          expect(x - half).toBeGreaterThan(Math.min(...xs));
          expect(x + half).toBeLessThan(Math.max(...xs));
          expect(y - half).toBeGreaterThan(Math.min(...ys));
          expect(y + half).toBeLessThan(Math.max(...ys));
        }
        const rows = texts.map((text) => Number(text.getAttribute("y")));
        const pitch = 1.4 * Number(texts[0]!.getAttribute("font-size"));
        rows.slice(1).forEach((y, i) => {
          expect(y - rows[i]!).toBeGreaterThan(pitch);
        });
      });
    }
    inPlan.push(named);
  }
  // A wider plan has room for more names, never fewer.
  expect(inPlan[0]).toBeGreaterThan(0);
  expect(inPlan[1]).toBeGreaterThan(inPlan[0]!);
  expect(inPlan[2]).toBeGreaterThanOrEqual(inPlan[1]!);
  // The 1.35 m bathrooms stay in the key instead of shrinking.
  expect(keyRows()).toContain("10 · ห้องน้ำ 1");
  // Closing the study reports no width and must not lose the labels.
  const before = screen.getByRole("img").innerHTML;
  resize(0);
  expect(screen.getByRole("img").innerHTML).toBe(before);
});

it("puts a wrapped index above the name without changing its bedroom number", () => {
  const resize = measuredPlan();
  render(<BriefFrameStudy study={hipStudy} />);
  resize(344);
  for (const name of ["จอดซ้าย", "จอดขวา"]) {
    fireEvent.click(screen.getByRole("button", { name }));
    const rooms = screen.getByRole("img").querySelectorAll("g");
    const lines = (index: number) =>
      [...rooms[index]!.querySelectorAll("text")].map((t) => t.textContent);
    expect(lines(0)).toEqual(["1 · โรงรถ"]);
    expect(lines(7)).toEqual(["#8", "ห้องนอน 1"]);
    expect(lines(9)).toEqual(["10"]);
    expect(keyRows()).toContain("10 · ห้องน้ำ 1");
  }
});

it("keeps the names readable before the plan is measured", () => {
  vi.stubGlobal("ResizeObserver", undefined);
  render(<BriefFrameStudy study={hipStudy} />);
  const texts = [...screen.getByRole("img").querySelectorAll("text")];
  for (const text of texts)
    expect(
      (Number(text.getAttribute("font-size")) * 277) / 11.5,
    ).toBeGreaterThanOrEqual(13.99);
  expect(keyRows()).toContain("5 · รับประทานอาหาร");
});

// jsdom has no fonts. Every letter gets one width here, for a font size of 1.
function loadedFont(letter: number) {
  const font = { letter, used: "" };
  const width = (text: string) =>
    text.replace(/[\u0e31\u0e34-\u0e3a\u0e47-\u0e4e]/g, "").length *
    font.letter;
  const context = {
    set font(value: string) {
      font.used = value;
    },
    get font() {
      return font.used;
    },
    measureText: (text: string) => ({ width: width(text) * 100 }),
  };
  const getContext = vi
    .spyOn(HTMLCanvasElement.prototype, "getContext")
    .mockReturnValue(context as unknown as null);
  const fonts = Object.assign(new EventTarget(), { ready: Promise.resolve() });
  Object.defineProperty(document, "fonts", {
    configurable: true,
    value: fonts,
  });
  return {
    font,
    width,
    getContext,
    ready: () => act(async () => void (await fonts.ready)),
    load: (next: number) =>
      act(() => {
        font.letter = next;
        fonts.dispatchEvent(new Event("loadingdone"));
      }),
  };
}

/** Check the whole width and height of every label, then count the names. */
function checkLabels(
  hand: "left" | "right",
  planPx: number,
  width: (text: string) => number,
) {
  const key = keyRows();
  const seen = { named: 0, upright: 0, numbers: 0 };
  const groups = [...screen.getByRole("img").querySelectorAll("g")];
  expect(groups).toHaveLength(12);
  groups.forEach((group, index) => {
    const texts = [...group.querySelectorAll("text")];
    const shown = texts.map((text) => text.textContent).join("");
    const named = shown.includes(hipNames[index]!);
    if (named) seen.named += 1;
    if (texts.length > 0) seen.numbers += 1;
    expect(key.includes(`${index + 1} · ${hipNames[index]}`)).toBe(!named);
    const corners = hipSide(hand).rooms[index]!.clear_polygon_m;
    const xs = corners.map(([x]) => x);
    const ys = corners.map(([, y]) => 10.5 - y);
    for (const text of texts) {
      const size = Number(text.getAttribute("font-size"));
      const px = (size * planPx) / 11.5;
      expect(px).toBeGreaterThanOrEqual(13.99);
      expect(px).toBeLessThanOrEqual(16.01);
      const x = Number(text.getAttribute("x"));
      const y = Number(text.getAttribute("y"));
      const turn = text.getAttribute("transform");
      if (turn) {
        seen.upright += 1;
        expect(turn).toBe(`rotate(-90 ${x} ${y})`);
      }
      const half = [(width(text.textContent!) * size) / 2, size / 2];
      const halfX = turn ? half[1]! : half[0]!;
      const halfY = turn ? half[0]! : half[1]!;
      expect(x - halfX).toBeGreaterThan(Math.min(...xs));
      expect(x + halfX).toBeLessThan(Math.max(...xs));
      expect(y - halfY).toBeGreaterThan(Math.min(...ys));
      expect(y + halfY).toBeLessThan(Math.max(...ys));
    }
  });
  return seen;
}

it("places the names by the font that is really shown", async () => {
  const resize = measuredPlan();
  const { font, width, ready, load } = loadedFont(0.5);
  render(<BriefFrameStudy study={hipStudy} />);
  const estimated = 12 - keyRows().length;
  await ready();
  expect(font.used).toMatch(/^700 100px/);
  // A narrower font than the estimate leaves room for more names.
  const narrow = checkLabels("left", 277, width);
  expect(narrow.named).toBeGreaterThan(estimated);
  expect(narrow.numbers).toBe(12);

  // Another part of the font arrives later and is wider.
  load(0.8);
  const wide = checkLabels("left", 277, width);
  expect(wide.named).toBeLessThan(narrow.named);
  resize(407);
  expect(checkLabels("left", 407, width).named).toBeGreaterThan(wide.named);
});

it("keeps every label inside its room with a very wide font", async () => {
  const resize = measuredPlan();
  const { width, ready, load } = loadedFont(1.3);
  render(<BriefFrameStudy study={hipStudy} />);
  await ready();
  for (const hand of ["left", "right"] as const) {
    fireEvent.click(
      screen.getByRole("button", {
        name: hand === "left" ? "จอดซ้าย" : "จอดขวา",
      }),
    );
    for (const planPx of [277, 344, 407]) {
      resize(planPx);
      const { numbers, upright } = checkLabels(hand, planPx, width);
      expect(numbers).toBe(12);
      // Numbers 10 and 11 stand along the 1.35 m bathrooms on a phone.
      if (planPx === 277) expect(upright).toBe(2);
    }
  }
  // Nothing fits any more. No line is crossed and every name is in the key.
  load(20);
  expect(checkLabels("right", 407, width).numbers).toBe(0);
  expect(keyRows()).toHaveLength(12);
});

it("falls back to the estimate when the font cannot be measured", async () => {
  const { getContext, ready } = loadedFont(0.5);
  getContext.mockReturnValue(null);
  render(<BriefFrameStudy study={hipStudy} />);
  const before = screen.getByRole("img").innerHTML;
  await ready();
  expect(getContext).toHaveBeenCalled();
  expect(screen.getByRole("img").innerHTML).toBe(before);
});

it("gives a screen reader each room name once", () => {
  render(<BriefFrameStudy study={hipStudy} />);
  expect(keyRows().length).toBeGreaterThan(0);
  expect(screen.queryByRole("list")).toBeNull();
  hipNames.forEach((name, index) => {
    const rows = screen.getAllByRole("button", {
      name: new RegExp(`^${index + 1} · ${name}`),
    });
    expect(rows).toHaveLength(1);
  });
});

it("does not guess where a name fits in a room that is not a rectangle", () => {
  const study = structuredClone(hipStudy);
  // The bay is a plain rectangle until its measured area says otherwise.
  study.sides.left.rooms[0]!.net_m2 -= 4;
  render(<BriefFrameStudy study={study} />);
  const bay = screen.getByRole("img").querySelector("g")!;
  expect([...bay.querySelectorAll("text")].map((t) => t.textContent)).toEqual([
    "1",
  ]);
  expect(keyRows()).toContain("1 · โรงรถ");
});

it("never sends the hand being viewed with the Brief", async () => {
  const proto = HTMLDialogElement.prototype;
  const original = { showModal: proto.showModal, close: proto.close };
  proto.showModal = function () {
    this.open = true;
  };
  proto.close = function () {
    this.open = false;
  };
  try {
    const preview: CardPreview = {
      rows: [],
      area: null,
      conflicts: [],
      unresolved: [],
      review: {
        required: 0,
        confirmed: [],
        missing: [],
        draft: [],
        questions: [],
        effects: [],
        preliminary: true,
        frame_study: hipStudy,
      },
    };
    const previewCards = vi.fn(async () => preview);
    const submit = vi.fn();
    render(
      <BriefConfigurator
        inputValue="test"
        isPending={false}
        previewCards={previewCards}
        submitCards={submit}
      />,
    );
    const button = (name: string) =>
      screen.getByRole<HTMLButtonElement>("button", { name });
    fireEvent.click(button("ปรับแบบด้วยการ์ด"));
    await waitFor(() => expect(button("ทวนผลกระทบ").disabled).toBe(false));
    fireEvent.click(button("จอดขวา"));
    fireEvent.click(button("ทวนผลกระทบ"));
    // The study is still on screen, without a choice that would accept a layout.
    expect(screen.getByRole("img", { name: /จอดขวา/ })).toBeTruthy();
    expect(screen.queryByRole("radio")).toBeNull();
    expect(submit).not.toHaveBeenCalled();
    fireEvent.click(button("ยืนยันส่งร่าง"));
    expect(submit).toHaveBeenCalledOnce();
    const [text, cards, , , layout] = submit.mock.calls[0]!;
    expect(text).toBe("test");
    expect(cards).toEqual({ fields: {}, resolved: [] });
    expect(layout).toBeUndefined();
    // Changing the hand asked the server for nothing.
    expect(previewCards).toHaveBeenCalledOnce();
  } finally {
    cleanup();
    Object.assign(proto, original);
  }
});
