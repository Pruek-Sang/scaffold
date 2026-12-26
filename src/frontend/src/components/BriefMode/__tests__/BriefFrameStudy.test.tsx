import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import type { FrameStudy } from "../../../services/scaffoldApi";
import { BriefFrameStudy } from "../BriefFrameStudy";

afterEach(cleanup);

// Deliberately asymmetric room positions, identical measured areas.
function side(x: number): FrameStudy["sides"]["left"] {
  return {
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
    areas_m2: { interior: 9, terrace: 0, carport: 30, walls: 2, thresholds: 1 },
  };
}

it("keeps mirrored previews local, uses server areas and shows lot constraints", () => {
  const study: FrameStudy = {
    archetype_id: "SC-1F-HIP",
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
