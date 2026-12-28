import { expect, it } from "vitest";
import type { EstimateEntry, EstimateReview } from "../services/scaffoldApi";
import { compareRevisions } from "./revisionComparison";

type Row = [
  ref: string,
  amount: number | null,
  status?: EstimateEntry["status"],
];

function revision(rows: Row[], conflicts?: string[]) {
  const prices = rows.map(([ref, amount, status = "VERIFIED"]) => ({
    ref,
    name: ref,
    discipline: "architecture",
    unit: "m2",
    quantity: 1,
    rate: amount,
    amount,
    status,
    vat_basis: "VAT_EXCLUDED",
  }));
  return {
    plan: null,
    review: {
      status: conflicts?.length ? "INCOMPLETE" : "PRELIMINARY",
      conflicts,
      prices: prices.filter((row) => row.status !== "UNPRICED"),
      pending: prices.filter((row) => row.status === "UNPRICED"),
      scope: [],
    } as unknown as EstimateReview,
  };
}

const amounts = (
  a: ReturnType<typeof revision>,
  b: ReturnType<typeof revision>,
) =>
  Object.fromEntries(
    compareRevisions(a, b).differences.map((row) => [
      (row.before ?? row.after)?.ref ?? "",
      row.amountChange,
    ]),
  );

it("gives no money difference for a reference in conflict on either side", () => {
  const before: Row[] = [
    ["wall", 120.2],
    ["roof", 10],
  ];
  const after: Row[] = [
    ["wall", 151.3],
    ["roof", 12.5],
  ];
  expect(amounts(revision(before, []), revision(after, []))).toEqual({
    wall: 31.1,
    roof: 2.5,
  });
  for (const [left, right] of [
    [["wall"], []],
    [[], ["wall"]],
    [["wall"], ["wall"]],
  ]) {
    const a = revision(before, left);
    const b = revision(after, right);
    // Other rows of the same review keep their difference.
    expect(amounts(a, b)).toEqual({ wall: null, roof: 2.5 });
    expect(amounts(b, a)).toEqual({ wall: null, roof: -2.5 });
    expect(compareRevisions(a, b).incomplete).toBe(true);
  }
});

it("reverses a difference and keeps zero apart from an unknown price", () => {
  const low = revision([["wall", 120.2]]);
  const high = revision([["wall", 151.3]]);
  expect(amounts(low, high)).toEqual({ wall: 31.1 });
  expect(amounts(high, low)).toEqual({ wall: -31.1 });

  const zero = revision([["wall", 0]]);
  const unknown = revision([["wall", null, "UNPRICED"]]);
  expect(amounts(zero, low)).toEqual({ wall: 120.2 });
  expect(amounts(low, zero)).toEqual({ wall: -120.2 });
  expect(amounts(zero, unknown)).toEqual({ wall: null });
  expect(amounts(unknown, zero)).toEqual({ wall: null });
  expect(amounts(zero, revision([["wall", 0]]))).toEqual({});
});

const money = {
  ref: "wall",
  name: "Wall",
  unit: "m2",
  quantity: 10,
};

function estimate(
  review: Record<string, unknown>,
  budget?: { items?: unknown[]; unmatched?: string[] },
) {
  return {
    plan: null,
    review: {
      status: "PRELIMINARY",
      prices: [],
      pending: [],
      scope: [],
      ...review,
      ...(budget && {
        boq_budget: {
          status: budget.unmatched?.length ? "INCOMPLETE" : "PROVISIONAL",
          items: [],
          unmatched: [],
          ...budget,
        },
      }),
    } as unknown as EstimateReview,
  };
}

const provisional = {
  ...money,
  code: "ARCH-WALL",
  unit_price_thb: 100,
  total_price_thb: 1000,
  vat_basis: "VAT_EXCLUDED",
};

it.each([
  [10, "UNPRICED"],
  // A measured zero is not an unknown quantity.
  [0, "UNPRICED"],
  [null, "UNMEASURED"],
])(
  "keeps work without a budget rate in the design (quantity %s)",
  (quantity, status) => {
    const priced = estimate({}, { items: [provisional] });
    const pending = { ...money, quantity, amount: null, status: "UNPRICED" };
    const unpriced = estimate({ pending: [pending] }, { unmatched: ["wall"] });
    const changes = [
      ...(quantity === 0 ? ["quantity"] : []),
      "status",
      "price",
    ];
    for (const [a, b, side] of [
      [priced, unpriced, "after"],
      [unpriced, priced, "before"],
    ] as const) {
      const result = compareRevisions(a, b);
      const rows = result.differences.filter((d) => d.section === "budget");
      expect(rows).toHaveLength(1);
      expect(rows[0]).toMatchObject({
        changes,
        amountChange: null,
        [side]: { name: "Wall", quantity, status, amount: null },
      });
      expect(result.incomplete).toBe(true);
    }
    expect(compareRevisions(unpriced, { ...unpriced }).differences).toEqual([]);
  },
);

it("names a budget gap by its reference when no source row describes it", () => {
  const tank = { ...provisional, ref: "septic.1", name: "Septic tank" };
  const [row] = compareRevisions(
    estimate({}, { items: [tank] }),
    estimate({}, { unmatched: ["septic.1"] }),
  ).differences;
  expect(row).toMatchObject({
    after: { name: "septic.1", quantity: null, amount: null },
    changes: ["status", "price"],
    amountChange: null,
  });
});

it("does not call a lost price a new spec, but still shows a real one", () => {
  const price = {
    ...money,
    discipline: "architecture",
    code: "ARCH-WALL",
    rate: 100,
    amount: 1000,
    status: "VERIFIED",
    vat_basis: "VAT_EXCLUDED",
  };
  const pending = {
    ...money,
    discipline: "architecture",
    amount: null,
    status: "UNPRICED",
  };
  const changes = (
    before: ReturnType<typeof estimate>,
    after: ReturnType<typeof estimate>,
  ) =>
    compareRevisions(before, after).differences.map((row) => [
      row.changes,
      row.amountChange,
    ]);
  const priced = estimate({ prices: [price] });
  expect(changes(priced, estimate({ pending: [pending] }))).toEqual([
    [["status", "price"], null],
  ]);
  expect(changes(estimate({ pending: [pending] }), priced)).toEqual([
    [["status", "price"], null],
  ]);
  const thicker = { ...pending, name: "Thicker wall" };
  expect(changes(priced, estimate({ pending: [thicker] }))).toEqual([
    [["spec", "status", "price"], null],
  ]);
  const other = { ...price, code: "ARCH-WALL-2" };
  expect(changes(priced, estimate({ prices: [other] }))).toEqual([
    [["spec"], null],
  ]);
});

it("reads a missing and an unconfirmed VAT basis as the same unknown", () => {
  const review = (vat_basis: string | null, total_price_thb = 1000) =>
    estimate({}, { items: [{ ...provisional, vat_basis, total_price_thb }] });
  expect(
    compareRevisions(review(null), review("UNCONFIRMED")).differences,
  ).toEqual([]);
  expect(
    compareRevisions(review("UNCONFIRMED"), review(null, 1070)).differences[0],
  ).toMatchObject({ changes: ["price"], amountChange: null });
  // An assumed basis is not a confirmed one.
  expect(
    compareRevisions(review("ASSUMED_EXCLUDED"), review("VAT_EXCLUDED"))
      .differences[0],
  ).toMatchObject({ changes: ["vat"], amountChange: null });
});

const lostRow = {
  ...money,
  name: "raw takeoff text",
  amount: null,
  status: "MISSING",
};
const pricedRow = {
  ...money,
  discipline: "architecture",
  code: "ARCH-WALL",
  rate: 100,
  amount: 1000,
  status: "VERIFIED",
  vat_basis: "VAT_EXCLUDED",
};
const summary = (
  a: ReturnType<typeof estimate>,
  b: ReturnType<typeof estimate>,
) =>
  compareRevisions(a, b).differences.map((row) => [
    row.section,
    row.before?.status,
    row.after?.status,
    row.changes,
    row.amountChange,
  ]);

it("pairs a lost price row once, by the discipline of its source", () => {
  const priced = estimate({ prices: [pricedRow] });
  const lost = estimate({
    scope: [{ ...lostRow, discipline: "architecture" }],
  });
  const changes = ["status", "price"];
  expect(summary(priced, lost)).toEqual([
    ["items", "VERIFIED", "MISSING", changes, null],
  ]);
  expect(summary(lost, priced)).toEqual([
    ["items", "MISSING", "VERIFIED", changes, null],
  ]);
  // The API sends an unpriced row without a code. A null code says the same.
  const unpriced = {
    ...money,
    discipline: "architecture",
    amount: null,
    status: "UNPRICED",
  };
  for (const row of [unpriced, { ...unpriced, code: null }]) {
    const pending = estimate({ pending: [row] });
    // Neither side has a price, so the price did not change.
    expect(summary(pending, lost)).toEqual([
      ["items", "UNPRICED", "MISSING", ["status"], null],
    ]);
    expect(summary(lost, pending)).toEqual([
      ["items", "MISSING", "UNPRICED", ["status"], null],
    ]);
  }
  // Work that is measured in another unit is still a new spec.
  const other = estimate({ pending: [{ ...unpriced, unit: "m" }] });
  expect(summary(other, lost)).toEqual([
    ["items", "UNPRICED", "MISSING", ["spec", "status"], null],
  ]);
  expect(summary(lost, { ...lost })).toEqual([]);
  const larger = estimate({
    scope: [{ ...lostRow, discipline: "architecture", quantity: 12 }],
  });
  expect(summary(lost, larger)).toEqual([
    ["items", "MISSING", "MISSING", ["quantity"], null],
  ]);
});

it("never pairs a lost row whose discipline is missing or different", () => {
  const priced = estimate({ prices: [pricedRow] });
  const unnamed = estimate({ scope: [lostRow] });
  // The same reference is on both sides, so neither row is added or removed.
  expect(summary(priced, unnamed)).toEqual([
    ["items", "VERIFIED", undefined, ["review"], null],
    ["items", undefined, "MISSING", ["review"], null],
  ]);
  const civil = estimate({ scope: [{ ...lostRow, discipline: "civil" }] });
  expect(summary(priced, civil)).toEqual([
    ["items", "VERIFIED", undefined, ["removed"], null],
    ["items", undefined, "MISSING", ["added"], null],
  ]);
  // Other work keeps its own result.
  const roof = (amount: number) => ({ ...pricedRow, ref: "roof", amount });
  expect(
    summary(
      estimate({ prices: [pricedRow, roof(1000)] }),
      estimate({ prices: [roof(1200)], scope: [lostRow] }),
    ),
  ).toContainEqual(["items", "VERIFIED", "VERIFIED", ["price"], 200]);
});

it("leaves other scope rows in the scope section", () => {
  const review = (status: string) =>
    estimate({ scope: [{ ...money, amount: null, status }] });
  expect(summary(review("UNMEASURED"), review("REVIEW"))).toEqual([
    ["scope", "UNMEASURED", "REVIEW", ["status"], null],
  ]);
});

// Bedrooms 2 and 3 trade places in V2 and back in V3, as in the six HIP runs.
const bedroom = (number: number) => ({
  ref: `boq.floor_finish.bedroom-${number}`,
  name: `วัสดุปูพื้น FL1 · กระเบื้อง SPC ลายไม้ · ห้องนอน ${number} (ชั้น 2)`,
  unit: "m2",
});
type Floor = ReturnType<typeof bedroom> & { quantity: number };

const floors = (rows: Floor[]) =>
  estimate(
    {
      pending: rows.map((row) => ({
        ...row,
        discipline: "architecture",
        amount: null,
        status: "UNPRICED",
      })),
    },
    {
      items: rows.map((row) => ({
        ...row,
        code: "FLOOR-SPC-5MM",
        unit_price_thb: 613,
        total_price_thb: Math.round(row.quantity * 61300) / 100,
        vat_basis: "ASSUMED_EXCLUDED",
      })),
    },
  );

it("names the room behind each unpriced floor that swaps its quantity and back", () => {
  const two = bedroom(2);
  const three = bedroom(3);
  const v1 = floors([
    { ...two, quantity: 9.32 },
    { ...three, quantity: 9.72 },
  ]);
  // The rows also change order. Only the reference may pair them.
  const v2 = floors([
    { ...three, quantity: 9.32 },
    { ...two, quantity: 9.72 },
  ]);
  const v3 = floors([
    { ...two, quantity: 9.32 },
    { ...three, quantity: 9.72 },
  ]);
  const total = (review: typeof v1) =>
    review.review.boq_budget?.items
      .map((row) => Math.round(row.total_price_thb * 100))
      .reduce((sum, amount) => sum + amount, 0);
  expect(total(v1)).toBe(1167152);
  expect(total(v2)).toBe(1167152);

  const moves = (a: typeof v1, b: typeof v1) =>
    compareRevisions(a, b)
      .differences.map((row) => [
        row.section,
        row.before?.name,
        row.after?.name,
        row.before?.quantity,
        row.after?.quantity,
        row.changes,
        row.amountChange,
      ])
      .sort();
  const expected = (from: number, to: number) => [
    // The provisional budget rests on an assumed VAT basis, so it proves no sum.
    ["budget", two.name, two.name, from, to, ["quantity", "price"], null],
    ["budget", three.name, three.name, to, from, ["quantity", "price"], null],
    ["items", two.name, two.name, from, to, ["quantity"], null],
    ["items", three.name, three.name, to, from, ["quantity"], null],
  ];
  expect(moves(v1, v2)).toEqual(expected(9.32, 9.72));
  expect(moves(v2, v3)).toEqual(expected(9.72, 9.32));
  expect(moves(v1, v3)).toEqual([]);
});

it.each([
  ["repeated", "boq.floor_finish.bedroom-2"],
  ["missing", ""],
])("never pairs two unpriced floors with a %s reference", (_, ref) => {
  const rows = (first: number, second: number) =>
    estimate({
      pending: [
        { ...bedroom(2), ref, quantity: first },
        { ...bedroom(3), ref, quantity: second },
      ].map((row) => ({
        ...row,
        discipline: "architecture",
        amount: null,
        status: "UNPRICED",
      })),
    });
  const { differences } = compareRevisions(rows(9.32, 9.72), rows(9.72, 9.32));
  expect(
    differences.map((row) => [
      row.before?.quantity,
      row.after?.quantity,
      row.changes,
      row.amountChange,
    ]),
  ).toEqual([
    [9.32, undefined, ["review"], null],
    [9.72, undefined, ["review"], null],
    [undefined, 9.72, ["review"], null],
    [undefined, 9.32, ["review"], null],
  ]);
  // Every row keeps its own room name for the reviewer.
  expect(differences.map((row) => (row.before ?? row.after)?.name)).toEqual([
    bedroom(2).name,
    bedroom(3).name,
    bedroom(2).name,
    bedroom(3).name,
  ]);
});

const generated = (n: number) =>
  `${String(n).padStart(8, "0")}-0000-5000-8000-000000000000`;

const verified = (ref: string, amount: number) => ({
  ref,
  name: ref.replace(/[0-9a-f-]{36}/, "1"),
  discipline: "civil",
  unit: "m3",
  quantity: 1,
  rate: amount,
  amount,
  status: "VERIFIED",
  vat_basis: "VAT_EXCLUDED",
});

const both = (refs: string[], amount: number) =>
  estimate(
    { prices: refs.map((ref) => verified(ref, amount)) },
    {
      items: refs.map((ref) => ({
        ...provisional,
        ref,
        name: verified(ref, amount).name,
        unit_price_thb: amount,
        total_price_thb: amount,
      })),
    },
  );

const outcome = (
  a: ReturnType<typeof both>,
  b: ReturnType<typeof both>,
  section: string,
) =>
  compareRevisions(a, b)
    .differences.filter((row) => row.section === section)
    .map((row) => [
      row.before?.ref,
      row.after?.ref,
      row.changes,
      row.amountChange,
    ]);

it("checks renewed references independently for each discipline", () => {
  const device = (n: number) => `device.${generated(n)}`;
  const revisionWithDevices = (n: number) =>
    estimate({
      prices: [
        { ...verified(device(1), 100), discipline: "electrical" },
        { ...verified(device(n), 100), discipline: "sanitary" },
      ],
    });
  expect(
    outcome(revisionWithDevices(2), revisionWithDevices(3), "items"),
  ).toEqual([
    [device(2), undefined, ["review"], null],
    [undefined, device(3), ["review"], null],
  ]);
});

it.each(["items", "budget"])(
  "leaves %s for review when a revision renews every ID of their kind",
  (section) => {
    const beam = (n: number) => `boq.grade_beam_concrete.${generated(n)}`;
    const ceiling = (n: number) => `boq.ceiling.${generated(n)}`;
    const v1 = [beam(1), beam(2), ceiling(3)];
    // The same words and amounts come back under other IDs, with one more beam.
    const v2 = [beam(4), beam(5), beam(6), ceiling(7)];
    const review = (before: string[], after: string[]) => [
      ...before.map((ref) => [ref, undefined, ["review"], null]),
      ...after.map((ref) => [undefined, ref, ["review"], null]),
    ];
    expect(outcome(both(v1, 100), both(v2, 100), section)).toEqual(
      review(v1, v2),
    );
    // Another amount is no price difference either, in both directions.
    expect(outcome(both(v2, 120), both(v1, 100), section)).toEqual(
      review(v2, v1),
    );
  },
);

it.each(["items", "budget"])(
  "keeps proven additions and removals in %s",
  (section) => {
    const floor = (n: number) => `boq.floor_finish.${generated(n)}`;
    const ceiling = `boq.ceiling.${generated(8)}`;
    // Room 1 keeps its ID, so rooms 2 and 3 really differ. Only B has a
    // ceiling, and a plain reference means the same in every revision.
    const v1 = both([floor(1), floor(2), "site_valve.V1"], 100);
    const v2 = both([floor(1), floor(3), ceiling, "site_valve.V2"], 100);
    expect(outcome(v1, v2, section)).toEqual([
      [floor(2), undefined, ["removed"], null],
      ["site_valve.V1", undefined, ["removed"], null],
      [undefined, floor(3), ["added"], null],
      [undefined, ceiling, ["added"], null],
      [undefined, "site_valve.V2", ["added"], null],
    ]);
  },
);
