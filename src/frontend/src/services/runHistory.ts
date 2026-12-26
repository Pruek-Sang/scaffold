import {
  apiRequest,
  fetchCanvasData,
  type CanvasDataDTO,
  type EstimateReview,
} from "./scaffoldApi";

export type Revision = {
  id: string;
  project_id: string;
  spec_id: string;
  version: number;
  status: string;
  created_at: string;
  draft_status: string | null;
  is_current: boolean;
};

type HistoryPage = {
  project_id: string;
  runs: Revision[];
  has_more: boolean;
};

export type RevisionSnapshot = {
  plan: CanvasDataDTO | null;
  review: EstimateReview | null;
};

export const PAGE_SIZE = 10;

export async function fetchRevisionPage(
  projectId: string,
  signal: AbortSignal,
  options: { page: number } | { run: string; compare?: string },
): Promise<HistoryPage> {
  const params = new URLSearchParams();
  if ("page" in options) {
    params.set("offset", String(options.page * PAGE_SIZE));
    params.set("limit", String(PAGE_SIZE));
  } else {
    params.set("run_id", options.run);
    if (options.compare) params.set("compare_id", options.compare);
  }
  const result = await apiRequest<HistoryPage>(
    `/projects/${encodeURIComponent(projectId)}/run-history?${params}`,
    { signal },
  );
  if (
    result.project_id !== projectId ||
    !Array.isArray(result.runs) ||
    result.runs.some(
      (r) => r.project_id !== projectId || !r.id || !r.spec_id,
    ) ||
    ("run" in options &&
      [options.run, options.compare].some(
        (id) => id && !result.runs.some((r) => r.id === id),
      ))
  )
    throw new Error("Invalid project revision");
  return result;
}

async function readSnapshot(
  revision: Revision,
  signal: AbortSignal,
): Promise<RevisionSnapshot> {
  const { id, project_id } = revision;
  const [canvas, budget] = await Promise.allSettled([
    fetchCanvasData(project_id, id, signal),
    apiRequest<{ review?: EstimateReview | null }>(
      `/design-runs/${encodeURIComponent(id)}/boq?include_review=true`,
      { signal },
    ),
  ]);
  if (signal.aborted) throw new DOMException("Cancelled", "AbortError");
  const plan = canvas.status === "fulfilled" ? canvas.value : null;
  const review =
    budget.status === "fulfilled" ? (budget.value.review ?? null) : null;
  if (
    (plan &&
      (plan.run_id !== id ||
        plan.project_id !== project_id ||
        plan.spec_version !== revision.version)) ||
    (review &&
      (review.run !== id ||
        (review.boq_budget && review.boq_budget.run !== id)))
  )
    throw new Error("Revision lineage mismatch");
  return { plan, review };
}

export async function fetchRevisionPair(
  projectId: string,
  run: string,
  compare: string,
  signal: AbortSignal,
): Promise<[RevisionSnapshot, RevisionSnapshot]> {
  // Authorize the two IDs together before reading any plan or estimate.
  const { runs } = await fetchRevisionPage(projectId, signal, { run, compare });
  const a = runs.find((r) => r.id === run);
  const b = runs.find((r) => r.id === compare);
  if (!a || !b || a.status !== "completed" || b.status !== "completed")
    throw new Error("Revision unavailable");
  const first = readSnapshot(a, signal);
  return Promise.all([
    first,
    run === compare ? first : readSnapshot(b, signal),
  ]);
}
