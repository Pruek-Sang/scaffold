import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, expect, it, vi } from "vitest";
import type { PickedElement } from "./model";
import { RoutePicker, type ViewerRoute } from "./RoutePicker";

afterEach(cleanup);

const site: ViewerRoute = {
  id: "SW-04",
  from: "SW-A",
  to: "SW-B",
  system: "supply",
  floor_id: "ground",
  length_m: 1,
  dn_mm: 25,
  points: [
    [0, 0, 0],
    [1, 0, 0],
  ],
};

function leg(circuit: string, number = 1, length = 1): ViewerRoute {
  return {
    id: `${circuit}:${number}`,
    circuit_id: circuit,
    floor_id: "floor-2",
    layer: "power",
    conductors: 3,
    shared: number === 2,
    from: "LP-1",
    to: `E-${number}`,
    dn_mm: 20,
    length_m: length,
    points: [
      [0, 0, 0],
      [0, length, 0],
    ],
  };
}

const pipe = (unit: string): ViewerRoute => ({
  ...site,
  id: unit + "-REF",
  system: "refrigerant",
  unit_id: unit,
});

const circuitList = () =>
  screen.getByRole("combobox", { name: "กรองช่วงท่อตามวงจร" });
const segmentList = () =>
  screen.getByRole<HTMLSelectElement>("combobox", { name: "เลือกช่วงท่อ" });
const ids = () => Array.from(segmentList().options, (option) => option.value);

it("keeps all 251 legs accessible and orders circuits numerically without sorting the model", () => {
  const routes = [
    leg("C-14"),
    ...Array.from({ length: 248 }, (_, i) => leg("C-2", i + 1)),
    leg("C-13"),
    leg("C-08"),
  ];
  const original = routes.map((route) => route.id);
  render(<RoutePicker routes={routes} pick={vi.fn()} />);
  expect(routes.map((route) => route.id)).toEqual(original);
  expect(ids()).toHaveLength(252);
  expect(ids().slice(-3)).toEqual(["C-08:1", "C-13:1", "C-14:1"]);
  expect(new Set(ids().slice(1))).toEqual(new Set(original));
  expect(circuitList()).toHaveDisplayValue("ทั้งหมด · 4 วงจร");
});

it("groups by exact circuit ID, counts shared legs once and preserves the picked floor", async () => {
  const user = userEvent.setup();
  const pick = vi.fn();
  const routes = [leg("C-08", 2, 1.25), leg("C-08:1"), leg("C-08", 1, 0.5)];
  render(<RoutePicker routes={routes} pick={pick} />);
  await user.selectOptions(circuitList(), "C-08 · 2 ช่วง · 1.750 ม.");
  expect(ids()).toEqual(["", "C-08:2", "C-08:1"]);
  expect(pick).not.toHaveBeenCalled();
  await user.selectOptions(segmentList(), "C-08:1");
  expect(pick).toHaveBeenCalledWith({
    id: "C-08:1",
    category: "conduits",
    floor_id: "floor-2",
  });
});

it("clears a previous pick when changing group and restores the mixed list", () => {
  const pick = vi.fn();
  const routes = [leg("C-13"), leg("C-14"), site];
  const { rerender } = render(
    <RoutePicker routes={routes} selected={routes[0]} pick={pick} />,
  );
  fireEvent.change(circuitList(), { target: { value: "site" } });
  expect(pick).toHaveBeenCalledWith(null);
  rerender(<RoutePicker routes={routes} pick={pick} />);
  expect(ids()).toEqual(["", "SW-04"]);
  fireEvent.change(segmentList(), { target: { value: "SW-04" } });
  expect(pick).toHaveBeenLastCalledWith({
    id: "SW-04",
    category: "site",
    floor_id: "ground",
  });
  fireEvent.change(circuitList(), { target: { value: "" } });
  expect(ids()).toEqual(["", "C-13:1", "C-14:1", "SW-04"]);
});

it("shows a 3D pick from another circuit even after narrowing the list", () => {
  const pick = vi.fn();
  const routes = [leg("C-01"), leg("C-14")];
  const { rerender } = render(<RoutePicker routes={routes} pick={pick} />);
  fireEvent.change(circuitList(), { target: { value: "circuit:C-01" } });
  expect(ids()).toEqual(["", "C-01:1"]);
  rerender(<RoutePicker routes={routes} selected={routes[1]} pick={pick} />);
  expect(circuitList()).toHaveValue("circuit:C-14");
  expect(segmentList()).toHaveValue("C-14:1");
  fireEvent.change(segmentList(), { target: { value: "" } });
  expect(pick).toHaveBeenCalledWith(null);
});

it("keeps the existing single segment chooser for site routes alone", () => {
  render(<RoutePicker routes={[site]} pick={vi.fn()} />);
  expect(screen.getAllByRole("combobox")).toHaveLength(1);
  expect(ids()).toEqual(["", "SW-04"]);
  expect(segmentList()).toHaveDisplayValue("ดูทุกช่วงท่อที่เปิด");
});

it("lists the pipes of an outdoor unit picked on the model until another group is chosen", () => {
  const pick = vi.fn();
  const routes = [leg("C-01"), pipe("CU-01"), pipe("CU-02")];
  const { rerender } = render(<RoutePicker routes={routes} pick={pick} />);
  rerender(<RoutePicker routes={routes} unit="CU-01" pick={pick} />);
  expect(circuitList()).toHaveValue("cooling:CU-01");
  expect(ids()).toEqual(["", "CU-01-REF"]);
  fireEvent.change(circuitList(), { target: { value: "" } });
  expect(pick).toHaveBeenCalledWith(null);
  rerender(<RoutePicker routes={routes} pick={pick} />);
  expect(ids()).toEqual(["", "C-01:1", "CU-01-REF", "CU-02-REF"]);
  // Every choice has a printed name, also far down a mixed list.
  const names = Array.from(segmentList().options, (option) => option.text);
  expect(names.filter((name) => !name.trim())).toEqual([]);
});

/** Holds the pick as the viewer does. The button stands for a click on CU-01. */
function Picking({ routes }: { routes: ViewerRoute[] }) {
  const [picked, pick] = useState<PickedElement | null>(null);
  const selected = routes.find((route) => route.id === picked?.id);
  return (
    <>
      <button onClick={() => pick({ id: "CU-01", category: "cooling" })}>
        CU-01
      </button>
      <RoutePicker
        routes={routes}
        selected={selected}
        unit={selected ? undefined : picked?.id}
        pick={pick}
      />
    </>
  );
}

it.each<[string, ViewerRoute[], string]>([
  ["outdoor units alone", [], "ทั้งหมด · ท่อแอร์"],
  ["site routes too", [site], "ทั้งหมด · ท่อนอกบ้าน และท่อแอร์"],
])("returns to every group without circuits, %s", (_, extra, all) => {
  const routes = [pipe("CU-01"), pipe("CU-02"), ...extra];
  const every = ["", "CU-01-REF", "CU-02-REF", ...extra.map((r) => r.id)];
  render(<Picking routes={routes} />);
  expect(circuitList()).toHaveDisplayValue(all);
  expect(ids()).toEqual(every);

  fireEvent.click(screen.getByRole("button", { name: "CU-01" }));
  expect(circuitList()).toHaveValue("cooling:CU-01");
  expect(segmentList()).toHaveDisplayValue("เลือกช่วงท่อ");
  expect(ids()).toEqual(["", "CU-01-REF"]);
  fireEvent.change(circuitList(), { target: { value: "" } });
  expect(ids()).toEqual(every);

  // Leaving a segment keeps its group in view, and the group list leads back.
  fireEvent.change(segmentList(), { target: { value: "CU-01-REF" } });
  expect(segmentList()).toHaveValue("CU-01-REF");
  fireEvent.change(segmentList(), { target: { value: "" } });
  expect(circuitList()).toHaveValue("cooling:CU-01");
  expect(ids()).toEqual(["", "CU-01-REF"]);
  fireEvent.change(circuitList(), { target: { value: "" } });
  expect(ids()).toEqual(every);
  expect(segmentList()).toHaveDisplayValue("ดูทุกช่วงท่อที่เปิด");
});

it("prints every name in a full HIP list and picks back by value past the 40th entry", () => {
  // Conduit legs per circuit, C-01 to C-23, and two pipes per outdoor unit.
  const legs = [
    30, 26, 38, 18, 15, 15, 15, 13, 17, 17, 16, 5, 12, 1, 3, 3, 1, 3, 3, 3, 1,
    3, 5,
  ];
  const routes: ViewerRoute[] = [
    ...legs.flatMap((count, i) =>
      Array.from({ length: count }, (_, n) =>
        leg(`C-${String(i + 1).padStart(2, "0")}`, n + 1),
      ),
    ),
    ...["CU-01", "CU-02", "CU-03", "CU-04"].flatMap((unit) => [
      { ...pipe(unit), id: `${unit}:RF` },
      { ...pipe(unit), id: `${unit}:CD` },
    ]),
  ];
  const all: [string, string][] = [
    ["", "ดูทุกช่วงท่อที่เปิด"],
    ...routes.map((r): [string, string] => [
      r.id,
      `${r.id} · ${r.from} → ${r.to}`,
    ]),
  ];
  const printed = () =>
    Array.from(segmentList().options, (o) => [o.value, o.textContent]);
  render(<Picking routes={routes} />);
  expect(all).toHaveLength(272);
  expect(printed()).toEqual(all);
  const groups = Array.from(
    segmentList().querySelectorAll("optgroup"),
    (group) => group.label,
  );
  expect(groups).toHaveLength(27);
  expect(groups.slice(0, 2)).toEqual([
    "C-01 · 30 ช่วง · 30.000 ม.",
    "C-02 · 26 ช่วง · 26.000 ม.",
  ]);
  expect(groups.at(-1)).toBe("ท่อแอร์ CU-04 · 2 ช่วง · 2.000 ม.");

  // Entries 39, 41, 140 and the last of each kind, across separate groups.
  for (const index of [38, 40, 139, 263, 271]) {
    const [value, name] = all[index]!;
    fireEvent.change(segmentList(), { target: { value } });
    expect(segmentList()).toHaveValue(value);
    expect(segmentList()).toHaveDisplayValue(name);
    fireEvent.change(circuitList(), { target: { value: "" } });
    expect(segmentList()).toHaveValue("");
    expect(printed()).toEqual(all);
  }
});

it("prints every name after filtering a long MUJI list, going back to all and changing Run", () => {
  // The size of the list in W395: 120 conduit legs, 4 pipes and 9 site routes.
  // Entry 38 is C-02:10, as on the page. The split after C-02 is made up.
  const legs = [28, 18, 9, 8, 8, 7, 7, 7, 6, 6, 6, 5, 5];
  const before: ViewerRoute[] = [
    ...legs.flatMap((count, i) =>
      Array.from({ length: count }, (_, n) =>
        leg(`C-${String(i + 1).padStart(2, "0")}`, n + 1),
      ),
    ),
    ...["CU-01", "CU-02"].flatMap((unit) => [
      { ...pipe(unit), id: `${unit}:RF` },
      { ...pipe(unit), id: `${unit}:CD` },
    ]),
    ...Array.from({ length: 9 }, (_, n) => ({ ...site, id: `SW-0${n + 1}` })),
  ];
  // The other Run keeps the segment IDs, but its segments end somewhere else.
  const after = before.map((route) => ({ ...route, to: `${route.to}-V2` }));
  const names = (routes: ViewerRoute[], first = "ดูทุกช่วงท่อที่เปิด") => [
    ["", first],
    ...routes.map((r) => [r.id, `${r.id} · ${r.from} → ${r.to}`]),
  ];
  const printed = () =>
    Array.from(segmentList().options, (o) => [o.value, o.textContent]);
  const choose = (value: string) =>
    fireEvent.change(circuitList(), { target: { value } });
  const filterAndReturn = (routes: ViewerRoute[]) => {
    expect(printed()).toEqual(names(routes));
    for (const [group, prefix, count] of [
      ["circuit:C-02", "C-02:", 18],
      ["cooling:CU-01", "CU-01:", 2],
      ["site", "SW-", 9],
    ] as const) {
      const own = routes.filter((route) => route.id.startsWith(prefix));
      expect(own).toHaveLength(count);
      choose(group);
      expect(circuitList()).toHaveValue(group);
      expect(printed()).toEqual(names(own, "เลือกช่วงท่อ"));
      choose("");
      expect(circuitList()).toHaveValue("");
      expect(printed()).toEqual(names(routes));
    }
  };

  // A Run has its own key, as in the viewer.
  const { rerender } = render(<Picking key="run-1" routes={before} />);
  expect(before).toHaveLength(133);
  expect(ids()[38]).toBe("C-02:10");
  filterAndReturn(before);
  // Leave each Run with a filter on. The next one opens with its own full list.
  choose("circuit:C-02");
  rerender(<Picking key="run-2" routes={after} />);
  filterAndReturn(after);
  choose("cooling:CU-01");
  rerender(<Picking key="run-1" routes={before} />);
  filterAndReturn(before);
});
