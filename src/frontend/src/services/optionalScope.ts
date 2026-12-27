import { apiRequest, type OptionalContext } from "./scaffoldApi";

export type OptionRow = {
  code: string;
  decision: "PENDING" | "SKIP" | "ADD";
  refs: string;
  detail: string;
  quantity: string | null;
  rate: string | null;
  source: string;
  checked: boolean;
  pv_stage: "ready" | "installed" | null;
};

export type ScopeReview = {
  run_id: string;
  project_id: string;
  spec_id: string;
  edition: string;
  status: "PROVISIONAL" | "INCOMPLETE";
  payable: false;
  rows: (OptionRow & {
    label: string;
    status: string;
    reason: string;
    amount_thb: number | null;
  })[];
  base_total_thb: number;
  additional_before_vat_thb: number;
  additional_vat_thb: number;
  combined_total_thb: number;
};

export function newOption(code: string): OptionRow {
  return {
    code,
    decision: "PENDING",
    refs: "",
    detail: "",
    quantity: null,
    rate: null,
    source: "",
    checked: false,
    pv_stage: null,
  };
}

export function scenario(context: OptionalContext, rows: OptionRow[]) {
  const { project_id, spec_id, run_id, edition } = context;
  return { project_id, spec_id, run_id, edition, rows };
}

function sameEdition(data: ReturnType<typeof scenario>, ctx: OptionalContext) {
  return (
    data.project_id === ctx.project_id &&
    data.spec_id === ctx.spec_id &&
    data.run_id === ctx.run_id &&
    data.edition === ctx.edition
  );
}

// Accept only a single-run file from this editor. Never restore a price decision
// or a checked box from the old multi-run register or from a different edition.
export function importOptions(
  json: string,
  context: OptionalContext,
): OptionRow[] {
  const file = JSON.parse(json) as ReturnType<typeof scenario>;
  if (
    !file ||
    !sameEdition(file, context) ||
    !Array.isArray(file.rows) ||
    file.rows.length !== context.scopes.length
  )
    throw new Error("scope");
  return context.scopes.map(({ code }, index) => {
    const row = file.rows[index];
    if (
      !row ||
      row.code !== code ||
      !["PENDING", "SKIP", "ADD"].includes(row.decision) ||
      typeof row.refs !== "string" ||
      row.refs.length > 512 ||
      typeof row.detail !== "string" ||
      row.detail.length > 280 ||
      typeof row.source !== "string" ||
      row.source.length > 200 ||
      !(
        row.pv_stage === null ||
        (code === "PV" &&
          (row.pv_stage === "ready" || row.pv_stage === "installed"))
      ) ||
      (row.quantity !== null &&
        (typeof row.quantity !== "string" ||
          !/^\d{1,6}(?:\.\d{1,3})?$/.test(row.quantity))) ||
      (row.rate !== null &&
        (typeof row.rate !== "string" ||
          !/^\d{1,8}(?:\.\d{1,2})?$/.test(row.rate)))
    )
      throw new Error("row");
    const base = { ...newOption(code), decision: row.decision };
    if (row.decision !== "ADD") return base;
    return {
      ...base,
      refs: row.refs,
      detail: row.detail,
      quantity: row.quantity,
      rate: row.rate,
      source: row.source,
      pv_stage: row.pv_stage,
    };
  });
}

export async function reviewOptions(
  context: OptionalContext,
  rows: OptionRow[],
) {
  const result = await apiRequest<ScopeReview>(
    `/design-runs/${encodeURIComponent(context.run_id)}/boq/optional`,
    { method: "POST", body: scenario(context, rows) },
  );
  if (
    !sameEdition(result, context) ||
    result.payable !== false ||
    result.rows.length !== rows.length ||
    !result.rows.every(
      (row, i) =>
        row.code === rows[i]?.code &&
        (row.amount_thb === null || Number.isFinite(row.amount_thb)),
    ) ||
    ![
      result.combined_total_thb,
      result.base_total_thb,
      result.additional_before_vat_thb,
      result.additional_vat_thb,
    ].every(Number.isFinite)
  )
    throw new Error("edition");
  return result;
}
