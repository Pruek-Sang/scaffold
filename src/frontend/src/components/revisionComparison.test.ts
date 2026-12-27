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
  const pending = estimate({
    pending: [
      {
        ...pricedRow,
        code: null,
        rate: null,
        amount: null,
        status: "UNPRICED",
      },
    ],
  });
  // Neither side has a price, so the price did not change.
  expect(summary(pending, lost)).toEqual([
    ["items", "UNPRICED", "MISSING", ["status"], null],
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
