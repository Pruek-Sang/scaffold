import { describe, expect, it } from "vitest";

import {
  calculateFitTransform,
  calculateWheelTransform,
  stabilizeViewportSize,
} from "./canvasViewportMath";

describe("canvas viewport math", () => {
  it("reuses the previous size for observer jitter within one pixel", () => {
    const previous = { width: 900, height: 600 };

    expect(
      stabilizeViewportSize(previous, { width: 900.4, height: 600.6 }),
    ).toBe(previous);
    expect(
      stabilizeViewportSize(previous, { width: 904, height: 600 }),
    ).toEqual({
      width: 904,
      height: 600,
    });
  });

  it("fits the full plan and anchors it to a stable top datum", () => {
    const transform = calculateFitTransform(
      { width: 500, height: 400, minX: 0, minY: 0 },
      { width: 1_000, height: 800 },
      32,
    );

    expect(transform.scale).toBeCloseTo(1.84);
    expect(transform.x).toBeCloseTo(40);
    expect(transform.y).toBe(32);
  });

  it("uses the clamped scale when calculating wheel position", () => {
    const transform = calculateWheelTransform(
      { scale: 2.99, x: 10, y: 20 },
      { x: 200, y: 150 },
      -1,
    );

    expect(transform.scale).toBe(3);
    expect(transform.x).toBeCloseTo(200 - ((200 - 10) / 2.99) * 3);
    expect(transform.y).toBeCloseTo(150 - ((150 - 20) / 2.99) * 3);
  });
});
