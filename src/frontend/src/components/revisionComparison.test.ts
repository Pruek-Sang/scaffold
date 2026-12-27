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
