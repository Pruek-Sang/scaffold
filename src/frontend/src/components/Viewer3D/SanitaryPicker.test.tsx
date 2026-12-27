import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { HousePipe, Scene } from "./scene";
import Viewer from "./Viewer";

// jsdom has no WebGL. The pipe list is plain HTML beside the canvas.
vi.mock("@react-three/fiber", () => ({
  Canvas: () => null,
  useThree: vi.fn(),
}));

const methods = ["showModal", "close"] as const;
const saved = methods.map((name) =>
  Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, name),
);
beforeEach(() => {
  methods.forEach((name) =>
    Object.defineProperty(HTMLDialogElement.prototype, name, {
      configurable: true,
      value(this: HTMLDialogElement) {
        this.toggleAttribute("open", name === "showModal");
      },
    }),
  );
});
afterEach(() => {
  cleanup();
  methods.forEach((name, i) => {
    const own = saved[i];
    if (own) Object.defineProperty(HTMLDialogElement.prototype, name, own);
    else Reflect.deleteProperty(HTMLDialogElement.prototype, name);
  });
});

function route(id: string, index: number, mark?: string, dn = 50): HousePipe {
  return {
    id,
    floor_id: "f",
    dn_mm: dn,
    system: "vent",
    length_m: 1,
    ...(mark ? { mark } : {}),
    points: [
      [index, 0, 0],
      [index, 1, 0],
    ],
  };
}

// The last six routes of a two-storey run, with their printed marks.
const tail = [
  ["VENT-12", "L02-VT-07"],
  ["VENT-13", "L02-VT-03"],
  ["VENT-MAIN-01", "L01-VT-01"],
  ["VENT-MAIN-02", "L02-VT-01"],
  ["VENT-RISER-F01-F02", "R01-02-VT-01"],
  ["VENT-ROOF-OFFSET", "L02-VT-02"],
] as const;

/** 45 routes, as in the run where a reader reported the last six as blank. */
const pipes = [
  ...Array.from({ length: 39 }, (_, i) =>
    route(`PIPE-${i + 1}`, i, `L01-CW-${i + 1}`, i % 2 ? 100 : 32),
  ),
  ...tail.map(([id, mark], i) => route(id, 39 + i, mark)),
];

function open(xyz: HousePipe[]) {
  const scene: Scene = {
    project_id: "p",
    lineage: { design_run_id: "run", spec_id: "s" },
    schema: "scaffold.bim_3d_scene/1",
    units: "m",
    walls: [],
    storeys: [{ id: "f", floor_number: 1, elevation_m: 0 }],
    foundations: [],
    pedestals: [],
    surfaces: { wall_ext: [0, 0, 0, 1, 0, 0, 1, 1, 1] },
    layers: {
      power: [],
      lighting: [],
      fixtures: [],
      schematic_ids: [],
      missing_z: 0,
      xy: [],
      xyz,
    },
  };
  const { container } = render(<Viewer scene={scene} onClose={vi.fn()} />);
  fireEvent.click(container.querySelector('[data-layer="sanitary"]')!);
  const list = screen.getByRole<HTMLSelectElement>("combobox", {
    name: "เลือกท่อในบ้าน",
  });
  return { list, note: container.querySelector<HTMLElement>(".bim-note")! };
}

it("labels every house pipe with its printed mark and size, up to the last vent", () => {
  const { list } = open(pipes);
  const options = Array.from(list.options);
  expect(options).toHaveLength(46);
  expect(options.map((o) => [o.value, o.textContent])).toEqual([
    ["", "ดูท่อในบ้านทุกแนว"],
    ...pipes.map((p) => [p.id, `${p.mark} · DN ${p.dn_mm}`]),
  ]);
  expect(options.slice(-6).map((o) => [o.value, o.textContent])).toEqual(
    tail.map(([id, mark]) => [id, `${mark} · DN 50`]),
  );
});

it.each(tail)("picks %s by its own ID and shows %s", (id, mark) => {
  const { list, note } = open(pipes);
  fireEvent.change(list, { target: { value: id } });
  expect(list).toHaveValue(id);
  expect(list).toHaveDisplayValue(`${mark} · DN 50`);
  expect(note).toHaveAttribute("data-element", id);
  expect(note).toHaveTextContent(`${mark} (${id})`);
  expect(screen.getByTestId("pipe-source")).toHaveTextContent(`รหัส ${mark}`);
  fireEvent.change(list, { target: { value: "" } });
  expect(list).toHaveValue("");
  expect(note).not.toHaveAttribute("data-element");
  expect(screen.queryByTestId("pipe-source")).toBeNull();
});

it("labels the pipes of an older run without printed marks by ID", () => {
  const { list } = open(tail.map(([id], i) => route(id, i)));
  expect(
    within(list)
      .getAllByRole("option")
      .slice(1)
      .map((o) => o.textContent),
  ).toEqual(tail.map(([id]) => `${id} · DN 50`));
});
