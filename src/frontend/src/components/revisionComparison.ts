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
  /** Only the reference is known, so a missing name or quantity is not a change. */
  unmeasured?: boolean;
  /** The name is the raw takeoff text, worded unlike the name of a priced row. */
  takeoffName?: boolean;
  /** The source gave no single discipline, so this row cannot be paired. */
  unpaired?: boolean;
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
  // A recorded "unconfirmed" says no more than an empty basis.
  if (key === "UNCONFIRMED") return null;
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

type EstimateRow = EstimateEntry & { discipline?: string };

// Measured work whose price row is lost. The review lists it with the scope.
const isLost = (row: EstimateRow) => row.status === "MISSING";

function items(review: EstimateReview, rows: EstimateRow[]): RevisionLine[] {
  const conflicts = new Set(review.conflicts);
  return rows.map((row) => ({
    ref: row.ref,
    discipline: row.discipline ?? "",
    name: row.name,
    code: row.code,
    status: row.status,
    unit: row.unit,
    quantity: row.quantity,
    rate: row.status === "UNPRICED" ? null : (row.rate ?? null),
    vatBasis: vatBasis(row.vat_basis),
    amount: row.status === "UNPRICED" ? null : row.amount,
    conflicted: conflicts.has(row.ref),
    takeoffName: isLost(row),
    unpaired: isLost(row) && !row.discipline,
  }));
}

function budget(review: EstimateReview): RevisionLine[] {
  const rows = (review.boq_budget?.items ?? []).map((row) => ({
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
  // Work without a rate is still in the design. Its amount is unknown, not removed.
  const source = [...review.pending, ...review.scope];
  const unpriced = [...new Set(review.boq_budget?.unmatched ?? [])].map(
    (ref) => {
      const line = source.find((row) => row.ref === ref);
      const quantity = line?.quantity ?? null;
      return {
        ref,
        name: line?.name ?? ref,
        discipline: "",
        quantity,
        unit: line?.unit ?? null,
        amount: null,
        rate: null,
        status: quantity == null ? "UNMEASURED" : "UNPRICED",
        unmeasured: quantity == null,
      };
    },
  );
  return [...rows, ...unpriced];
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

const GENERATED_ID = /[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}/i;

/** A generated measurement belongs to its own discipline and type of work. */
function idFamily(row: RevisionLine | undefined) {
  if (!row?.ref) return null;
  const { discipline, ref } = row;
  const at = ref.search(GENERATED_ID);
  return at < 0 ? null : JSON.stringify([discipline, ref.slice(0, at)]);
}

/**
 * Some IDs are derived from the spec or the run, so every revision renews them.
 * When both sides hold a family and share none of its references, a missing
 * reference proves neither an addition nor a removal.
 */
function renewedFamilies(
  left: Map<string, RevisionLine[]>,
  right: Map<string, RevisionLine[]>,
) {
  const held = new Set([...right.values()].map(([row]) => idFamily(row)));
  const renewed = new Set<string>();
  for (const [key, [row]] of left) {
    const family = idFamily(row);
    if (family === null || !held.has(family)) continue;
    if (right.has(key)) {
      held.delete(family);
      renewed.delete(family);
    } else {
      renewed.add(family);
    }
  }
  return renewed;
}

/** The code belongs to the price, so losing the price does not change the spec. */
function codeChanged(a: RevisionLine, b: RevisionLine) {
  if (hasMoney(a) !== hasMoney(b) && (hasMoney(a) ? b : a).code == null)
    return false;
  // A code left out of the response is as unknown as a null one.
  return (a.code ?? null) !== (b.code ?? null);
}

function nameChanged(a: RevisionLine, b: RevisionLine) {
  return !!a.takeoffName === !!b.takeoffName && a.name !== b.name;
}

function changesBetween(a: RevisionLine, b: RevisionLine) {
  const changes: Change[] = [];
  if (!a.unmeasured && !b.unmeasured) {
    if (nameChanged(a, b) || codeChanged(a, b) || a.unit !== b.unit)
      changes.push("spec");
    if (a.geometry !== b.geometry) changes.push("geometry");
    if (a.quantity !== b.quantity) changes.push("quantity");
  }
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
  const unpaired = new Set(
    [...before, ...after].filter((row) => row.unpaired).map((row) => row.ref),
  );
  const renewed = renewedFamilies(a, b);
  for (const key of new Set([...a.keys(), ...b.keys()])) {
    const left = a.get(key) ?? [],
      right = b.get(key) ?? [];
    const first = left[0],
      second = right[0];
    const row = first ?? second;
    const ref = row?.ref;
    if (
      !ref ||
      left.length > 1 ||
      right.length > 1 ||
      unpaired.has(ref) ||
      renewed.has(idFamily(row) ?? "")
    ) {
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

const estimateRows = (review: EstimateReview): EstimateRow[] => [
  ...review.prices,
  ...review.pending,
  ...review.scope.filter(isLost),
];
const scopeRows = (review: EstimateReview) =>
  review.scope.filter((row) => !isLost(row));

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
          items(left, estimateRows(left)),
          items(right, estimateRows(right)),
        ),
      );
      differences.push(
        ...compareLines(
          "scope",
          items(left, scopeRows(left)),
          items(right, scopeRows(right)),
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
