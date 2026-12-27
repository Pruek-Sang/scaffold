import type {
  CanvasDataDTO,
  EstimateEntry,
  EstimateReview,
} from "../services/scaffoldApi";
import type { RevisionSnapshot } from "../services/runHistory";

export type ComparisonSection = "plan" | "items" | "scope" | "budget";
export type Change =
  | "added"
  | "removed"
  | "quantity"
  | "spec"
  | "price"
  | "vat"
  | "status"
  | "geometry"
  | "review";

export interface RevisionLine {
  ref: string;
  discipline: string;
  name: string;
  code?: string | null;
  unit: string | null;
  quantity: number | null;
  status: string;
  amount: number | null;
  rate?: number | null;
  vatBasis?: string | null;
  geometry?: string;
  /** The row disagrees with its own source, so its amount proves no difference. */
  conflicted?: boolean;
}

const VAT_SYNONYMS: Record<string, string> = {
  INC_VAT_7: "VAT_INCLUDED",
  EXCL_VAT: "VAT_EXCLUDED",
};
const STATED_VAT = new Set([
  "VAT_INCLUDED",
  "VAT_INCLUDED_EQUIPMENT",
  "VAT_INCLUDED_TURNKEY_EQUIPMENT",
  "VAT_EXCLUDED",
  "DIRECT_COST_BEFORE_FACTOR_F",
]);

function vatBasis(value?: string | null): string | null {
  const key = value?.trim().toUpperCase();
  return key ? (VAT_SYNONYMS[key] ?? key) : null;
}

const hasMoney = (row: RevisionLine) => row.amount != null || row.rate != null;

export type Difference = {
  section: ComparisonSection;
  before?: RevisionLine;
  after?: RevisionLine;
  changes: Change[];
  amountChange: number | null;
};

function rooms(plan: CanvasDataDTO): RevisionLine[] {
  return plan.floors.flatMap((floor) =>
    floor.rooms.map((room) => ({
      ref: room.room_code ? `L${floor.floor_number} · ${room.room_code}` : "",
      discipline: floor.floor_name,
      name: room.name,
      code: room.room_type,
      quantity: room.area_m2,
      unit: "m²",
      geometry: `(${room.x}, ${room.y}) · ${room.width} × ${room.length} m`,
      status: room.source_status,
      amount: null,
    })),
  );
}

function items(
  review: EstimateReview,
  rows: (EstimateEntry & { discipline?: string })[],
): RevisionLine[] {
  const conflicts = new Set(review.conflicts);
  return rows.map((row) => ({
    ref: row.ref,
    discipline: row.discipline ?? "",
    name: row.name,
    code: row.code,
    status: row.status,
    unit: row.unit,
    quantity: row.quantity,
    rate: row.status === "UNPRICED" ? null : row.rate,
    vatBasis: vatBasis(row.vat_basis),
    amount: row.status === "UNPRICED" ? null : row.amount,
    conflicted: conflicts.has(row.ref),
  }));
}

function budget(review: EstimateReview): RevisionLine[] {
  return (review.boq_budget?.items ?? []).map((row) => ({
    ref: row.ref,
    name: row.name,
    code: row.code,
    discipline: "",
    quantity: row.quantity,
    unit: row.unit,
    amount: row.total_price_thb,
    rate: row.unit_price_thb,
    vatBasis: vatBasis(row.vat_basis),
    status: "PROVISIONAL",
  }));
}

// The evidence reference identifies a measurement, not a database row ID.
// Never fall back to the description, room UUID or position in the response.
function index(rows: RevisionLine[]) {
  const result = new Map<string, RevisionLine[]>();
  for (const row of rows) {
    const key = JSON.stringify([row.discipline, row.ref]);
    const group = result.get(key) ?? [];
    group.push(row);
    result.set(key, group);
  }
  return result;
}

function changesBetween(a: RevisionLine, b: RevisionLine) {
  const changes: Change[] = [];
  if (a.name !== b.name || a.code !== b.code || a.unit !== b.unit)
    changes.push("spec");
  if (a.geometry !== b.geometry) changes.push("geometry");
  if (a.quantity !== b.quantity) changes.push("quantity");
  if (a.status !== b.status) changes.push("status");
  if (a.amount !== b.amount || a.rate !== b.rate) changes.push("price");
  // The same figure with another tax basis is a different price.
  if (
    hasMoney(a) &&
    hasMoney(b) &&
    vatBasis(a.vatBasis) !== vatBasis(b.vatBasis)
  )
    changes.push("vat");
  return changes;
}

export function compareLines(
  section: ComparisonSection,
  before: RevisionLine[],
  after: RevisionLine[],
): Difference[] {
  const differences: Difference[] = [];
  const a = index(before),
    b = index(after);
  for (const key of new Set([...a.keys(), ...b.keys()])) {
    const left = a.get(key) ?? [],
      right = b.get(key) ?? [];
    const first = left[0],
      second = right[0];
    if (!(first ?? second)?.ref || left.length > 1 || right.length > 1) {
      // Preserve all ambiguous lines without making up pairings or amounts.
      for (const row of left)
        differences.push({
          section,
          before: row,
          changes: ["review"],
          amountChange: null,
        });
      for (const row of right)
        differences.push({
          section,
          after: row,
          changes: ["review"],
          amountChange: null,
        });
      continue;
    }
    const changes: Change[] = !first
      ? ["added"]
      : !second
        ? ["removed"]
        : changesBetween(first, second);
    if (!changes.length) continue;
    const comparable =
      first &&
      second &&
      first.status === "VERIFIED" &&
      second.status === "VERIFIED" &&
      !first.conflicted &&
      !second.conflicted &&
      !!first.unit &&
      first.unit === second.unit &&
      first.code === second.code &&
      STATED_VAT.has(vatBasis(first.vatBasis) ?? "") &&
      vatBasis(first.vatBasis) === vatBasis(second.vatBasis);
    const amountChange =
      comparable && first?.amount != null && second?.amount != null
        ? (Math.round(second.amount * 100) - Math.round(first.amount * 100)) /
          100
        : null;
    differences.push({
      section,
      before: first,
      after: second,
      changes,
      amountChange,
    });
  }
  return differences;
}

export function compareRevisions(a: RevisionSnapshot, b: RevisionSnapshot) {
  const unavailable: ComparisonSection[] = [];
  const differences: Difference[] = [];
  const same = a === b;
  if (!a.plan?.floors.length || !b.plan?.floors.length)
    unavailable.push("plan");
  else if (!same)
    differences.push(...compareLines("plan", rooms(a.plan), rooms(b.plan)));
  if (!a.review || !b.review) unavailable.push("items", "scope", "budget");
  else {
    const left = a.review,
      right = b.review;
    if (!same) {
      differences.push(
        ...compareLines(
          "items",
          items(left, [...left.prices, ...left.pending]),
          items(right, [...right.prices, ...right.pending]),
        ),
      );
      differences.push(
        ...compareLines(
          "scope",
          items(left, left.scope),
          items(right, right.scope),
        ),
      );
    }
    if (!left.boq_budget || !right.boq_budget) unavailable.push("budget");
    else if (!same)
      differences.push(...compareLines("budget", budget(left), budget(right)));
  }
  return {
    differences,
    unavailable,
    incomplete: [a, b].some(
      ({ review }) =>
        review?.status === "INCOMPLETE" ||
        review?.boq_budget?.status === "INCOMPLETE",
    ),
  };
}
