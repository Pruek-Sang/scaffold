import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { frameAt, startHouseShow, timeForAmount } from "./houseMotion";
import { buildHouseScene, HOUSE_NAMES } from "./houseScene";

const SVG = "http://www.w3.org/2000/svg";

function start() {
  const screen = document.createElement("div");
  const frame = document.createElement("div");
  const svg = document.createElementNS(SVG, "svg");
  Object.defineProperty(screen, "clientWidth", { value: 1280 });
  frame.append(svg);
  screen.append(frame);
  document.body.append(screen);
  const seen = { house: -1, playing: false, amount: -1 };
  const show = startHouseShow(svg, frame, screen, {
    onHouse: (index) => (seen.house = index),
    onPlaying: (playing) => (seen.playing = playing),
    onAmount: (amount) => (seen.amount = amount),
  });
  return { show, svg, seen };
}

const visibleHouses = (svg: SVGSVGElement) =>
  [...svg.querySelectorAll<SVGGElement>(".house-building")].flatMap(
    (group, index) => (group.style.display === "none" ? [] : [index]),
  );

function prefersReducedMotion(matches: boolean) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn(() => ({ matches })),
  );
}

beforeEach(() => {
  vi.useFakeTimers();
  prefersReducedMotion(false);
});

afterEach(() => {
  document.body.replaceChildren();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("draws three houses that each show structure, water, power and drains", () => {
  const svg = document.createElementNS(SVG, "svg");
  svg.innerHTML = buildHouseScene().markup;
  const houses = [...svg.querySelectorAll(".house-building")];
  expect(houses).toHaveLength(HOUSE_NAMES.length);
  for (const house of houses) {
    const parts = [...house.querySelectorAll<SVGGElement>(".house-part")].map(
      (part) => part.dataset.part,
    );
    expect(parts).toEqual(
      expect.arrayContaining(["frame", "slab", "water", "power", "drains"]),
    );
  }
  expect(svg.innerHTML).not.toContain("NaN");
});

it("starts assembled, opens fully and closes on the next house", () => {
  expect(frameAt(0)).toEqual({ amount: 0, swap: 0 });
  expect(frameAt(4.4).amount).toBe(1);
  expect(frameAt(9.6)).toEqual({ amount: 0, swap: 1 });
  for (const amount of [0, 0.25, 0.6, 1]) {
    expect(frameAt(timeForAmount(amount)).amount).toBeCloseTo(amount, 3);
  }
});

it("plays through to the next house by itself", () => {
  const { show, svg, seen } = start();
  expect(seen).toEqual({ house: 0, playing: true, amount: 0 });
  vi.advanceTimersByTime(4400);
  expect(seen.amount).toBeGreaterThan(0.95);
  vi.advanceTimersByTime(5000);
  expect(seen.house).toBe(1);
  expect(visibleHouses(svg)).toEqual([1]);
  expect(seen.playing).toBe(true);
  show.destroy();
});

it("stops on the chosen house once it is back together", () => {
  const { show, svg, seen } = start();
  show.setAmount(1);
  show.choose(2);
  vi.advanceTimersByTime(8000);
  expect(seen).toEqual({ house: 2, playing: false, amount: 0 });
  expect(visibleHouses(svg)).toEqual([2]);
  show.setAmount(0.7);
  show.choose(2);
  vi.advanceTimersByTime(8000);
  expect(seen).toEqual({ house: 2, playing: false, amount: 0 });
  show.destroy();
});

it("keeps the opening the visitor dragged to until play is pressed", () => {
  const { show, seen } = start();
  vi.advanceTimersByTime(500);
  show.setAmount(0.4);
  vi.advanceTimersByTime(3000);
  expect(seen).toEqual({ house: 0, playing: false, amount: 0.4 });
  show.toggle();
  vi.advanceTimersByTime(500);
  expect(seen.playing).toBe(true);
  expect(seen.amount).toBeGreaterThan(0.4);
  show.destroy();
});

it("does not move by itself when reduced motion is asked for", () => {
  prefersReducedMotion(true);
  const { show, svg, seen } = start();
  vi.advanceTimersByTime(5000);
  expect(seen).toEqual({ house: 0, playing: false, amount: 0 });
  show.choose(1);
  expect(seen).toEqual({ house: 1, playing: false, amount: 0 });
  expect(visibleHouses(svg)).toEqual([1]);
  show.setAmount(1);
  expect(seen.amount).toBe(1);
  show.destroy();
});

it("leaves no running frame behind after the page closes", () => {
  const { show, svg, seen } = start();
  vi.advanceTimersByTime(2500);
  show.destroy();
  const last = seen.amount;
  vi.advanceTimersByTime(2000);
  expect(vi.getTimerCount()).toBe(0);
  expect(seen.amount).toBe(last);
  expect(svg.childElementCount).toBe(0);
});
