import {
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

afterEach(cleanup);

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
