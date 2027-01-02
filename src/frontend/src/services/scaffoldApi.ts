export type ApiPage<T> = {
  items: T[];
  total: number;
  offset: number;
  limit: number;
};

export type CurrentUser = {
  id: string;
  email: string;
  display_name: string;
  is_active: boolean;
  is_superuser: boolean;
  roles: string[];
};

export type ProjectRead = {
  id: string;
  owner_id: string;
  name: string;
  code: string;
  status: string;
  created_at: string;
  updated_at: string;
};

export type CatalogEntryRead = {
  display_name?: string;
  display_unit?: string;
  display_group?: string | null;
  id: string;
  kind: string;
  code: string;
  name: string;
  description: string | null;
  manufacturer: string | null;
  model: string | null;
  unit: string;
  discipline: string;
  data: Record<string, unknown>;
  is_active: boolean;
  created_at: string;
  updated_at: string;
};

export type AuthTokenResponse = {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
};

export type AiQuota = {
  quota_date: string;
  reset_at: string;
  role_name: string;
  quota_limit: number;
  used_count: number;
  remaining_count: number;
  blocked_count: number;
};

export type CommandSurfaceSnapshot = {
  source: "api";
  projectId: string | null;
  projectName: string;
  projectStatus: string;
  conversationCount: number;
  validationIssueCount: number;
  exportCount: number;
  reviewTaskCount: number;
};

export type EmbeddingMode = "none" | "deterministic" | "google";

export type RagCitation = {
  chunk_id: string;
  chunk_key: string;
  source_key: string;
  source_path: string;
  title: string;
  source_type: string;
  discipline: string | null;
  score: number;
  metadata: Record<string, unknown>;
};

export type RagSearchHit = {
  citation: RagCitation;
  content: string;
};

export type RagSearchResponse = {
  query: string;
  mode: string;
  latency_ms: number;
  hits: RagSearchHit[];
};

export type RagIngestResponse = {
  source_count: number;
  chunk_count: number;
  embedded_chunk_count: number;
  source_paths: string[];
};

export type RagStatusResponse = {
  source_count: number;
  chunk_count: number;
  embedded_chunk_count: number;
  embedding_models: Record<string, number>;
  vector_ready: boolean;
};

export type RagGoldenEvalCase = {
  id: string;
  intent: string;
  passed: boolean;
  retrieval_expected: string[];
  retrieval_matched: string[];
  mapping_expected: Record<string, string>;
  mapping_matched: Record<string, boolean>;
  must_ask_expected: string[];
  must_ask_matched: string[];
};

export type RagGoldenEvalResponse = {
  case_count: number;
  passed_count: number;
  failed_count: number;
  cases: RagGoldenEvalCase[];
};

export type BriefInputPayload = {
  type: "text" | "json" | "form" | "file_upload";
  content: string;
  explicit_tier?: "brief" | "detailed" | "structured" | null;
};

export type BriefTurnResponse = {
  draft_reference?: {
    edition: string;
    regions: Partial<
      Record<
        DraftRegion,
        {
          bearing_kpa: number;
          pile: boolean;
          material_factor: number;
          labor_factor: number;
        }
      >
    >;
    voltage_ln: number;
    voltage_ll: number;
    power_factor: number;
    branch_conductor_count_1ph: number;
    branch_conductor_count_3ph: number;
  } | null;
  project_id: string;
  conversation_id: string;
  user_message_id: string;
  assistant_message_id: string;
  mapping_run_id: string;
  mode: string;
  response_text: string;
  mapping: Record<string, unknown>;
  unresolved: string[];
  confidence: Record<string, number>;
  follow_up_questions: string[];
  follow_up_choices?: Record<string, string[]>;
  citations: RagCitation[];
  spec_generated: boolean;
  layout_pending?: boolean;
  spec_id: string | null;
  source_status: Record<
    string,
    "verified" | "inferred" | "needs_data" | "preliminary"
  >;
};

export type PackageAudience = "preview" | "owner" | "engineer" | "contractor";

export type ProjectScheduleRow = {
  room_id: string;
  room: string;
  floor: string;
  floor_number: number | null;
  discipline: "architecture" | "electrical" | "sanitary" | "civil";
  status: "ready" | "pending" | string;
  export_codes: string[];
  export_action: string | null;
};

export type ProjectScheduleResponse = {
  project_id: string;
  project_name: string;
  design_run_id: string | null;
  run_in_progress?: boolean;
  rows: ProjectScheduleRow[];
};

export type ExportRead = {
  id: string;
  batch_id?: string | null;
  document_code: string;
  document_name: string;
  file_format: string;
  file_size_bytes: number;
  exported_at: string;
};

export type ExportDownload = {
  blob: Blob;
  contentType: string;
  filename: string;
};

export type DisciplineReviewStatus = {
  discipline: "architecture" | "electrical" | "sanitary" | "civil";
  status: string;
  can_sign: boolean;
  pending_issues: Record<string, unknown>[];
  missing_export_codes: string[];
  signoff_id: string | null;
  signed_at: string | null;
  license_number: string | null;
  comment: string | null;
};

export type ProjectSpecRead = {
  id: string;
  project_id: string;
  version: number;
  status: string;
  is_latest: boolean;
  spec_json: Record<string, unknown>;
  source_type: string | null;
  source_message_id: string | null;
  created_by: string | null;
  created_at: string;
};

export type EngineerReviewResponse = {
  project_id: string;
  project_name: string;
  spec_id: string;
  spec_version: number;
  design_run_id: string | null;
  discipline_status: DisciplineReviewStatus[];
  engineer_only_props: Record<string, unknown>[];
  signoff_history: Record<string, unknown>[];
};

export type EngineerSignOffResponse = {
  signed: Record<string, unknown>[];
  revoked?: Record<string, unknown> | null;
};

export type DesignRunResponse = {
  id: string;
  spec_id?: string | null;
  project_id: string;
  status: string;
  input_snapshot: Record<string, unknown>;
  result_summary: Record<string, unknown> | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string | null;
};

type ApiRequestOptions = {
  body?: unknown;
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  signal?: AbortSignal;
  token?: string | null;
};

type AuthTokenProvider = () => string | null;

export class ApiError extends Error {
  status: number;
  code: string | null;

  constructor(
    message: string,
    status: number,
    code: string | null = null,
    readonly lockReason?: string,
    readonly retryAfterSeconds?: number,
    /** The input the server refused, when it names one. */
    readonly fieldPath?: string,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

const API_BASE_URL =
  import.meta.env.VITE_SCAFFOLD_API_BASE_URL?.replace(/\/$/, "") ?? "";
let authTokenProvider: AuthTokenProvider = () => null;

export function configureAuthTokenProvider(provider: AuthTokenProvider) {
  authTokenProvider = provider;
}

/** Stores the new token. False when the session changed while it was fetched. */
type AuthTokenRenewal = (expired: string, renewed: string) => boolean;
let storeRenewedToken: AuthTokenRenewal | null = null;
type TokenRenewal = { expired: string; token: Promise<string | null> };
let renewal: TokenRenewal | null = null;

export function configureAuthTokenRenewal(store: AuthTokenRenewal | null) {
  storeRenewedToken = store;
  renewal = null;
}

/**
 * Renews an expired token once, however many requests found it expired.
 * The server limits renewals and ends every session when a cookie is reused.
 */
function renewToken(expired: string): Promise<string | null> {
  if (renewal?.expired === expired) return renewal.token;
  const store = storeRenewedToken;
  if (!store || authTokenProvider() !== expired || explicitlySignedOut()) {
    return Promise.resolve(null);
  }
  const attempt: TokenRenewal = {
    expired,
    token: refreshSession().then(
      ({ access_token }) =>
        store(expired, access_token) ? access_token : null,
      (error: unknown) => {
        // A lost connection may be tried again. A refusal is final.
        if (!(error instanceof ApiError) && renewal === attempt) renewal = null;
        return null;
      },
    ),
  };
  renewal = attempt;
  return attempt.token;
}

async function reportsExpiredToken(response: Response): Promise<boolean> {
  if (response.status !== 401) return false;
  return (await toApiError(response.clone())).code === "E401001";
}

/** Sends a request, and repeats it once after renewing an expired token. */
async function sendRequest(
  path: string,
  init: RequestInit & { headers: Headers },
  explicitToken?: string | null,
): Promise<Response> {
  const token =
    explicitToken === undefined ? authTokenProvider() : explicitToken;
  if (token) init.headers.set("Authorization", `Bearer ${token}`);
  const url = `${API_BASE_URL}/api/v1${path}`;
  const response = await fetch(url, init);
  if (
    explicitToken !== undefined ||
    !token ||
    !(await reportsExpiredToken(response))
  ) {
    return response;
  }
  const renewed = await renewToken(token);
  if (!renewed || authTokenProvider() !== renewed) return response;
  // The server refused the token before it did any work, so nothing runs twice.
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${renewed}`);
  return fetch(url, { ...init, headers });
}

// A negative hint prevents a post-logout visit from rotating a deleted cookie.
// It never grants access. Only the server can authenticate a session.
const signedOutKey = "scaffold.signedOut";

export function explicitlySignedOut(): boolean {
  try {
    return localStorage.getItem(signedOutKey) === "1";
  } catch {
    return false;
  }
}

function markSignedOut(value: boolean) {
  try {
    if (value) localStorage.setItem(signedOutKey, "1");
    else localStorage.removeItem(signedOutKey);
  } catch {
    // Storage may be disabled. Server cookie revocation still applies.
  }
}

export async function loginUser(payload: {
  email: string;
  password: string;
  totp_code?: string;
}): Promise<AuthTokenResponse> {
  const result = await apiRequest<AuthTokenResponse>("/auth/login", {
    body: payload,
    method: "POST",
    token: null,
  });
  markSignedOut(false);
  return result;
}

export async function registerUser(payload: {
  display_name: string;
  email: string;
  password: string;
}): Promise<{
  id: string;
  email: string;
  display_name: string;
  message: string;
}> {
  return apiRequest("/auth/register", {
    body: payload,
    method: "POST",
    token: null,
  });
}

export async function refreshSession(): Promise<AuthTokenResponse> {
  const refresh = () =>
    apiRequest<AuthTokenResponse>("/auth/refresh", {
      method: "POST",
      token: null,
    });
  // Tabs share one cookie, so they take turns to rotate it.
  return "locks" in navigator
    ? navigator.locks.request("scaffold.session", refresh)
    : refresh();
}

export async function logoutUser(): Promise<void> {
  try {
    await apiRequest<{ message: string }>("/auth/logout", {
      method: "POST",
    });
  } finally {
    markSignedOut(true);
  }
}

export async function fetchCurrentUser(): Promise<CurrentUser> {
  return apiRequest<CurrentUser>("/me");
}

export async function createProject(payload: {
  owner_id: string;
  code: string;
  name: string;
  status?: string;
}): Promise<ProjectRead> {
  return apiRequest<ProjectRead>("/projects", {
    body: { ...payload, status: payload.status ?? "draft" },
    method: "POST",
  });
}

export async function fetchProjects(
  signal?: AbortSignal,
): Promise<ApiPage<ProjectRead>> {
  return apiRequest<ApiPage<ProjectRead>>(
    "/projects?limit=20&sort_by=updated_at&order=desc",
    {
      signal,
    },
  );
}

export async function fetchProject(
  projectId: string,
  signal?: AbortSignal,
): Promise<ProjectRead> {
  return apiRequest<ProjectRead>(`/projects/${projectId}`, { signal });
}

export async function archiveProject(projectId: string): Promise<void> {
  await apiRequest<void>(`/projects/${projectId}`, {
    method: "DELETE",
  });
}

// UX #5 (Option A): resolve a project by its human-readable `code` so a
// friendly URL (/p/:code) can redirect to the canonical UUID route. Returns
// null when no project matches.
export async function fetchProjectByCode(
  code: string,
  signal?: AbortSignal,
): Promise<ProjectRead | null> {
  const page = await apiRequest<ApiPage<ProjectRead>>(
    `/projects?code=${encodeURIComponent(code)}&limit=1`,
    { signal },
  );
  return page.items[0] ?? null;
}

export async function fetchCatalogEntries(
  signal?: AbortSignal,
  code?: string,
): Promise<ApiPage<CatalogEntryRead>> {
  const filter = code ? `&code=${encodeURIComponent(code)}` : "";
  return apiRequest<ApiPage<CatalogEntryRead>>(
    `/catalog?limit=100&sort_by=name&order=asc&is_active=true${filter}`,
    { signal },
  );
}

export type SanitaryProduct = {
  name: string;
  code: string;
  model: string;
  origin: "bim.catalog_entries" | "bundled_file";
  boq_price_is_for_this_model: boolean;
  data: {
    values: Record<
      string,
      {
        value: number | string | boolean | number[];
        unit: string;
        source: string | null;
        status: "PUBLISHED" | "ASSUMED";
      }
    >;
    conflicts: string[];
    gaps: string[];
    reference_price: {
      amount_thb: number;
      source: string;
      read_from_copy_of: string;
    } | null;
    sources: Record<string, { url: string; title: string; publisher: string }>;
  };
};
export async function fetchSanitaryProduct(
  code: string,
  signal?: AbortSignal,
): Promise<SanitaryProduct> {
  return apiRequest<SanitaryProduct>(
    `/catalog/sanitary-products/${encodeURIComponent(code)}`,
    { signal },
  );
}

export async function fetchAiQuota(signal?: AbortSignal): Promise<AiQuota> {
  return apiRequest<AiQuota>("/ai/quota", { signal });
}

export async function fetchRagStatus(
  signal?: AbortSignal,
): Promise<RagStatusResponse> {
  return apiRequest<RagStatusResponse>("/rag/status", { signal });
}

export async function ingestRagKnowledge(
  payload: {
    embedding_mode?: EmbeddingMode;
    knowledge_root?: string | null;
  } = {},
): Promise<RagIngestResponse> {
  return apiRequest<RagIngestResponse>("/rag/ingest", {
    body: payload,
    method: "POST",
  });
}

export async function searchRagKnowledge(payload: {
  query: string;
  top_k?: number;
  intent?: string | null;
  source_type?: string | null;
  discipline?: string | null;
  project_id?: string | null;
  embedding_mode?: EmbeddingMode;
}): Promise<RagSearchResponse> {
  return apiRequest<RagSearchResponse>("/rag/search", {
    body: payload,
    method: "POST",
  });
}

export async function runRagGoldenEval(
  payload: {
    top_k?: number;
    max_cases?: number | null;
    embedding_mode?: EmbeddingMode;
  } = {},
): Promise<RagGoldenEvalResponse> {
  return apiRequest<RagGoldenEvalResponse>("/rag/eval/golden", {
    body: payload,
    method: "POST",
  });
}

export type CardValue = number | boolean | string | string[] | null;
export type PilotLayoutRequest = {
  archetype_id: "SC-1F-MUJI" | "SC-2F-HIP";
  catalog_version: "1.0.1";
  area_policy: "measured_preliminary";
  mirror_x: boolean;
  // The server names the frame that a later room swap needs.
  frame_study?: "fixed-frame-1217-v1";
  footprint_width_m?: number;
  footprint_depth_m?: number;
};
export type CardEdits = {
  fields: Record<string, CardValue>;
  resolved: string[];
};
export type CardRow = {
  required: boolean;
  group: string;
  path: string;
  label: string;
  unit: string;
  options: [CardValue, string][];
  value: CardValue;
  saved: CardValue;
  text: CardValue;
  conflict: boolean;
};
export type HouseReferencePayload = {
  archetype_id: string;
  catalog_version: string;
  selected_view_id?: string;
};
export type StudyRoom = {
  code: string;
  type: string;
  category: string;
  clear_polygon_m: [number, number][];
  net_m2: number;
};
export type StudyFloor = {
  outline_m: [number, number][];
  rooms: StudyRoom[];
  openings: {
    axis_m: [[number, number], [number, number]];
    subtype: string;
  }[];
  stair?: {
    level_mm: number;
    riser_count: number;
    rise_mm: number;
    going_mm: number;
    access_width_mm: number;
    reservation_polygon_m: [number, number][];
    slab_opening_polygon_m: [number, number][];
    treads_m: [number, number][][];
  };
  gross_m2: number;
  areas_m2: {
    interior: number;
    carport: number;
    terrace: number;
    thresholds: number;
    walls: number;
    stairs: number;
    void: number;
    courtyard: number;
  };
};
export type FrameStudy = {
  archetype_id: string;
  primary_hand: "left" | "right";
  profile:
    | "single"
    | "courtyard"
    | "two_storey"
    | "loft"
    | "double_height"
    | "split_wings";
  catalog_version: string;
  status: "PRELIMINARY_HOLD";
  parking_count: 1 | 2;
  width_m: number;
  depth_m: number;
  wall_mm: number;
  required_width_m: number;
  required_depth_m: number;
  lot: "NEEDS_REVIEW" | "TOO_SMALL" | "CHECKED_RECTANGLE";
  sides: Record<
    "left" | "right",
    StudyFloor & { upper?: StudyFloor; interior_total_m2: number }
  >;
};
export type CardPreview = {
  rows: CardRow[];
  review: {
    reference?: {
      archetype_id: string;
      catalog_version: string;
      status: string;
      pilot_layout_supported: boolean;
      selected_view_id?: string;
      selected_view_role?: string;
      selected_view_label_th?: string;
      selected_view_sha256?: string;
      view_count?: number;
      views_manifest_sha256?: string;
      assumptions_status?: string;
    };
    frame_study?: FrameStudy;
    pilot?: Omit<PilotLayoutRequest, "area_policy" | "mirror_x">;
    interior?: {
      archetype_id: string;
      basis: "CATALOG_INTERIOR_BEFORE_WALLS";
      catalog_target_m2: number;
      carport_m2: number;
      assumed_open_terrace_m2: number;
      interior_ceiling_m2: number;
      minimum_shortfall_m2: number;
      requires_plan_measurement: true;
    };
    required: number;
    confirmed: string[];
    draft: string[];
    missing: string[];
    effects: string[];
    questions: string[];
    preliminary: boolean;
  };
  conflicts: string[];
  unresolved: string[];
  area: number | null;
};
export async function previewBrief(
  projectId: string,
  body: CardEdits & {
    content: string;
    conversation_id: string | null;
    reference: HouseReferencePayload | null;
  },
  signal?: AbortSignal,
) {
  return apiRequest<CardPreview>(
    `/brief/projects/${projectId}/configuration-preview`,
    {
      method: "POST",
      body,
      signal,
    },
  );
}

export async function submitBriefTurn(
  projectId: string,
  payload: {
    conversation_id?: string | null;
    previous_assistant_id?: string | null;
    preliminary?: boolean;
    input: BriefInputPayload;
    configuration?: CardEdits;
    pilot_layout?: PilotLayoutRequest;
    reference?: HouseReferencePayload | null;
  },
): Promise<BriefTurnResponse> {
  return apiRequest<BriefTurnResponse>(`/brief/projects/${projectId}/turns`, {
    body: payload,
    method: "POST",
  });
}

export async function reviseSpec(
  projectId: string,
  specId: string,
  edits: Record<string, unknown>,
): Promise<ProjectSpecRead> {
  return apiRequest<ProjectSpecRead>(
    `/projects/${projectId}/specs/${specId}/revise`,
    {
      body: { edits },
      method: "POST",
    },
  );
}

export interface LayoutSwapRequest {
  swap: [string, string];
  source_run_id: string;
}

export interface LayoutPreviewResponse {
  status: "FEASIBLE" | "INFEASIBLE" | "UNPROVEN";
  draft_id: string;
  source_fingerprint: string;
  warnings: string[];
  infeasibility_reasons: string[];
}

export interface LayoutPromotion {
  spec_id: string;
  source_spec_id: string;
  design_run_id: string | null;
  /** Only `promoted` replaces the active design. Every other status keeps the source. */
  status: "calculating" | "checking" | "held" | "superseded" | "promoted";
  gate_status: "GATE_FAILED" | "GATE_INCOMPLETE" | "GATE_COMPLETE" | null;
  gates: {
    code: string;
    status: "PASS" | "FAIL" | "OPEN" | "NOT_REGISTERED";
    problems: string[];
  }[];
}

export interface LayoutCommitResponse {
  spec_id: string;
  version: number;
  source_spec_id: string;
  design_run_id: string | null;
  run_status: string;
  run_error?: unknown;
  promotion: LayoutPromotion;
}

/** A swapped layout that is not the active design. */
export interface LayoutDraftSummary {
  spec_id: string;
  version: number;
  source_spec_id: string;
  design_run_id: string | null;
  run_status: string | null;
  status: "calculating" | "checking" | "held" | "superseded";
  gate_status: LayoutPromotion["gate_status"];
  created_at: string;
}

export async function fetchLayoutDrafts(
  projectId: string,
  signal?: AbortSignal,
): Promise<LayoutDraftSummary[]> {
  return apiRequest<LayoutDraftSummary[]>(
    `/projects/${projectId}/specs/layout-drafts`,
    { signal },
  );
}

export async function fetchLayoutPromotion(
  projectId: string,
  specId: string,
  signal?: AbortSignal,
): Promise<LayoutPromotion | null> {
  return apiRequest<LayoutPromotion | null>(
    `/projects/${projectId}/specs/${specId}/layout-promotion`,
    { signal },
  );
}

export async function previewBoundedLayout(
  projectId: string,
  specId: string,
  request: LayoutSwapRequest,
): Promise<LayoutPreviewResponse> {
  return apiRequest<LayoutPreviewResponse>(
    `/projects/${projectId}/specs/${specId}/layout-preview`,
    { body: request, method: "POST" },
  );
}

export async function commitBoundedLayout(
  projectId: string,
  specId: string,
  request: LayoutSwapRequest & {
    draft_id: string;
    source_fingerprint: string;
  },
): Promise<LayoutCommitResponse> {
  return apiRequest<LayoutCommitResponse>(
    `/projects/${projectId}/specs/${specId}/layout-commit`,
    { body: request, method: "POST" },
  );
}

export async function fetchDesignRunIdentity(
  runId: string,
  signal: AbortSignal,
): Promise<{ id: string; project_id: string; status?: string }> {
  const { id, project_id, status } = await apiRequest<DesignRunResponse>(
    `/design-runs/${encodeURIComponent(runId)}`,
    { signal },
  );
  return { id, project_id, status };
}

export type InputRecord = {
  code: string;
  target: { floor_number?: number; room_code?: string; mark?: string };
  values?: Record<string, { value: string | number; unit?: string }>;
  not_applicable?: string;
  source: Record<string, string> & {
    document: string;
    issued_by: string;
    issued_on: string;
    basis: string;
  };
  missing?: string[];
};

export type InputGroup = {
  code: string;
  section: string;
  title: string;
  provider: string;
  scope: "project" | "room" | "mark";
  target_hint: string;
  used_by: string | null;
  status: "MISSING" | "PARTIAL" | "RECEIVED" | "NOT_APPLICABLE";
  fields: {
    key: string;
    label: string;
    unit?: string;
    low?: number;
    high?: number;
    choices?: string[];
  }[];
  records: InputRecord[];
};

export type ProfessionalInputs = {
  spec_id: string;
  version: number;
  is_latest: boolean;
  bases: Record<string, string>;
  groups: InputGroup[];
  rooms: { floor_number: number; room_code: string; name: string }[];
};

export type RunSource = {
  specId: string;
  /** "none" when no region was chosen, "invalid" when that cannot be confirmed. */
  region: DraftRegion | "none" | "invalid";
};

/** The region that a run used for its draft prices and soil, never a default. */
function regionOfRun(snapshot: Record<string, unknown>): RunSource["region"] {
  const basis = snapshot?.preliminary_basis as
    | { region?: { region_code?: unknown } | null }
    | null
    | undefined;
  const code = basis?.region?.region_code;
  // The server saves auto_panel, true or false, only with a basis set for the run.
  if (snapshot && Object.hasOwn(snapshot, "auto_panel"))
    return typeof code === "string" && Object.hasOwn(draftRegions, code)
      ? (code as DraftRegion)
      : "invalid";
  // Without it, the server can only have added its own central reference.
  return snapshot && (basis === undefined || code === "central_bkk")
    ? "none"
    : "invalid";
}

/** The Spec version and region that one run was calculated from. */
export async function fetchRunSource(
  runId: string,
  signal: AbortSignal,
): Promise<RunSource> {
  const { spec_id, input_snapshot } = await apiRequest<DesignRunResponse>(
    `/design-runs/${encodeURIComponent(runId)}`,
    { signal },
  );
  if (!spec_id) throw new Error("รุ่นแบบนี้ไม่มีรุ่นข้อมูลที่เชื่อมไว้");
  return { specId: spec_id, region: regionOfRun(input_snapshot) };
}

export interface DesignChecks {
  run_id: string;
  limit_bases: Record<string, string>;
  checks: {
    code: string;
    title: string;
    options: string;
    measured: number | null;
    rows: {
      floor_number: number;
      place: string;
      element_ids: string[];
      at_mm: [number, number] | null;
      value: number;
      unit: string;
      limit: number | null;
      limit_basis: string | null;
      note: string;
    }[];
  }[];
}

export async function fetchDesignChecks(
  runId: string,
  signal?: AbortSignal,
): Promise<DesignChecks> {
  return apiRequest<DesignChecks>(
    `/design-runs/${encodeURIComponent(runId)}/design-checks`,
    { signal },
  );
}

export async function fetchProfessionalInputs(
  projectId: string,
  specId: string,
  signal?: AbortSignal,
): Promise<ProfessionalInputs> {
  return apiRequest<ProfessionalInputs>(
    `/projects/${projectId}/specs/${specId}/professional-inputs`,
    { signal },
  );
}

export async function saveProfessionalInputs(
  projectId: string,
  specId: string,
  records: InputRecord[],
): Promise<ProjectSpecRead> {
  return apiRequest<ProjectSpecRead>(
    `/projects/${projectId}/specs/${specId}/professional-inputs`,
    { body: { records }, method: "POST" },
  );
}

export async function fetchProjectSchedule(
  projectId: string,
  signal?: AbortSignal,
): Promise<ProjectScheduleResponse> {
  return apiRequest<ProjectScheduleResponse>(
    `/projects/${projectId}/schedule`,
    { signal },
  );
}

export const draftRegions = {
  central_bkk: "กลาง / กรุงเทพฯ",
  north: "เหนือ",
  northeast: "อีสาน",
  east: "ตะวันออก",
  west: "ตะวันตก",
  south: "ใต้",
} as const;
export type DraftRegion = keyof typeof draftRegions;

export type PreliminaryCatalog = {
  version: string;
  status: "PRELIMINARY";
  origin: "bundled" | "database";
  vat_basis: "VAT_EXCLUDED";
  region_code: DraftRegion;
  material_factor: number;
  labor_factor: number;
  items: {
    code: string;
    name: string;
    unit: string;
    display_unit: string;
    source: string;
    material_thb: number;
    labor_thb: number;
    total_thb: number;
    addendum: boolean;
  }[];
};

export async function fetchPreliminaryPrices(
  region: DraftRegion,
  signal?: AbortSignal,
): Promise<PreliminaryCatalog> {
  const catalog = await apiRequest<PreliminaryCatalog>(
    `/catalog/preliminary-prices?region_code=${encodeURIComponent(region)}`,
    { signal },
  );
  if (
    catalog.region_code !== region ||
    catalog.status !== "PRELIMINARY" ||
    catalog.vat_basis !== "VAT_EXCLUDED" ||
    !Array.isArray(catalog.items)
  ) {
    throw new Error("Invalid regional price reference");
  }
  return catalog;
}

export async function createDesignRun(
  projectId: string,
  specId: string,
  region?: DraftRegion,
  requestId?: string,
): Promise<DesignRunResponse> {
  return apiRequest<DesignRunResponse>(`/projects/${projectId}/design-runs`, {
    body: {
      spec_id: specId,
      ...(requestId && { request_id: requestId }),
      ...(region && { region_code: region }),
    },
    method: "POST",
  });
}

export type EstimateEntry = {
  regional_reference?: {
    status: "PRELIMINARY" | "REFERENCE_ONLY";
    code: string;
    unit: string;
    material: number;
    labour: number;
    source: string;
    note: string;
    totals?: Record<string, number>;
    amount?: number;
    edition?: string;
  };
  comparison?: {
    edition: string;
    amount: number;
    material: number;
    labour: number | null;
    quantity?: number;
    url?: string;
    catalog_url?: string;
    source: string;
    limit: string;
    unit: string;
  };
  code?: string | null;
  unit_label?: string | null;
  region_label?: string | null;
  source_unit_label?: string | null;
  vat_label?: string | null;
  vat_basis?: string | null;
  ref: string;
  name: string;
  status: string;
  quantity: number | null;
  unit: string | null;
  amount: number | null;
  rate?: number;
  supplier?: string | null;
  region?: string | null;
  date?: string | null;
  book?: string | null;
  source_unit?: string | null;
  reason?: string;
};

export type OptionalContext = {
  project_id: string;
  spec_id: string;
  run_id: string;
  edition: string;
  solar: string;
  ev: string;
  scopes: { code: string; label: string; unit: string; hint: string }[];
};

export interface EstimateReview {
  optional_scope?: OptionalContext | null;
  boq_budget?: {
    run: string;
    status: "PROVISIONAL" | "INCOMPLETE";
    payable: false;
    project_total_thb: number;
    subtotal_thb: number;
    vat_thb: number;
    budget_total_thb: number;
    unmatched: string[];
    items: {
      ref: string;
      name: string;
      code: string;
      unit: string;
      quantity: number;
      unit_price_thb: number;
      total_price_thb: number;
      source: string;
      version: string;
      basis: string;
      vat_basis: string;
    }[];
  };
  public_comparison?: {
    status: "REFERENCE_ONLY";
    origin: "database" | "bundled";
    version: string;
    matches: Record<string, string[]>;
    rebar_comparison_thb?: number | null;
    rates: Record<
      string,
      {
        name: string;
        price: number;
        unit: string;
        material: number | null;
        labor: number | null;
        basis:
          | "MATERIAL_ONLY"
          | "LABOR_ONLY"
          | "MATERIAL_AND_LABOR"
          | "PACKAGE";
        vat: string;
        source: string;
        url: string;
        date: string;
        note: string;
      }
    >;
  };
  supplemental_references?: Record<
    string,
    NonNullable<EstimateEntry["regional_reference"]>
  >;
  draft_region?: string | null;
  run: string;
  edition: string;
  status: "INCOMPLETE" | "PRELIMINARY";
  subtotal_thb: number;
  included_thb: number;
  vat_thb: number;
  priced_total_thb: number;
  pending_count: number;
  priced_count: number;
  scope_open_count: number;
  /** References whose price row disagrees with its source quantity, rate or total. */
  conflicts?: string[];
  prices: EstimateEntry[];
  pending: EstimateEntry[];
  scope: EstimateEntry[];
}

export async function fetchEstimateReview(
  designRunId: string,
): Promise<EstimateReview> {
  const result = await apiRequest<{ review?: EstimateReview | null }>(
    `/design-runs/${encodeURIComponent(designRunId)}/boq?include_review=true`,
  );
  if (!result.review || result.review.run !== designRunId) {
    throw new Error("ไม่พบประมาณการที่ตรงกับรอบแบบ");
  }
  return result.review;
}

function runExportsPath(designRunId: string) {
  return `/design-runs/${designRunId}/exports`;
}

export async function fetchDesignRunExports(
  designRunId: string,
  signal?: AbortSignal,
  batchId?: string,
): Promise<ExportRead[]> {
  const query = batchId ? `?batch_id=${encodeURIComponent(batchId)}` : "";
  return apiRequest<ExportRead[]>(`${runExportsPath(designRunId)}${query}`, {
    signal,
  });
}

export interface RunExportBatch {
  batch_id: string;
  status: string;
  document_count: number;
  failed_codes: string[];
  reason?: string | null;
}

/** The batch of a run. A completed run starts one without a request from this page. */
export async function fetchRunExportBatches(
  designRunId: string,
  signal?: AbortSignal,
): Promise<RunExportBatch[]> {
  return apiRequest<RunExportBatch[]>(
    `${runExportsPath(designRunId)}/batches`,
    signal ? { signal } : undefined,
  );
}

export async function fetchExportBatchStatus(
  designRunId: string,
  batchId: string,
  signal?: AbortSignal,
): Promise<{ status: string; failed_codes: string[]; reason?: string | null }> {
  return apiRequest(
    `${runExportsPath(designRunId)}/batches/${encodeURIComponent(batchId)}`,
    signal ? { signal } : undefined,
  );
}

const EXPORT_POLL_FIRST_MS = 500;
const EXPORT_POLL_MAX_MS = 4000;
const EXPORT_POLL_LIMIT_MS = 45 * 60 * 1000;
const EXPORT_POLL_FAILURES = 5;

function pause(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const stop = () => {
      window.clearTimeout(timer);
      reject(new DOMException("Tracking cancelled", "AbortError"));
    };
    const timer = window.setTimeout(() => {
      signal?.removeEventListener("abort", stop);
      resolve();
    }, ms);
    if (signal?.aborted) stop();
    else signal?.addEventListener("abort", stop, { once: true });
  });
}

/** Ask until the document is stored, or until the server says why it is not. */
async function waitForExport(
  designRunId: string,
  documentCode: string,
  batchId: string,
  signal?: AbortSignal,
): Promise<ExportRead> {
  const end = Date.now() + EXPORT_POLL_LIMIT_MS;
  let delay = EXPORT_POLL_FIRST_MS;
  let failures = 0;
  while (Date.now() < end) {
    await pause(delay, signal);
    delay = Math.min(delay * 1.5, EXPORT_POLL_MAX_MS);
    let state: Awaited<ReturnType<typeof fetchExportBatchStatus>>;
    let rows: ExportRead[];
    try {
      // The files are read last, so a batch that has ended shows all of them.
      state = await fetchExportBatchStatus(designRunId, batchId, signal);
      rows = await fetchDesignRunExports(designRunId, signal, batchId);
      failures = 0;
    } catch (error) {
      const temporary =
        error instanceof TypeError ||
        (error instanceof ApiError &&
          (error.status >= 500 || [408, 429].includes(error.status)));
      failures += 1;
      if (!temporary || failures >= EXPORT_POLL_FAILURES) throw error;
      continue;
    }
    const issued = rows.find((row) => row.document_code === documentCode);
    if (issued) return issued;
    if (
      state.status !== "processing" ||
      state.failed_codes.includes(documentCode)
    ) {
      throw new Error(
        state.reason || `Document generation failed: ${documentCode}.`,
      );
    }
  }
  throw new Error(
    "Document generation did not complete before the waiting limit.",
  );
}

export async function generateDesignRunExport(
  designRunId: string,
  documentCode: string,
  signal?: AbortSignal,
): Promise<ExportRead> {
  // A drawing can take longer than a proxy waits, so the server answers at once.
  const answer = await apiRequest<ExportRead | { batch_id: string }>(
    `${runExportsPath(designRunId)}/${documentCode}?wait=false`,
    {
      method: "POST",
      signal,
    },
  );
  // An older server makes the document first and returns it.
  if ("id" in answer) return answer;
  return waitForExport(designRunId, documentCode, answer.batch_id, signal);
}

export async function generateAllDesignRunExports(
  designRunId: string,
): Promise<{
  design_run_id: string;
  batch_id?: string;
  document_count: number;
  message: string;
  status: string;
}> {
  return apiRequest(runExportsPath(designRunId), {
    method: "POST",
  });
}

export async function fetchEngineerReview(
  projectId: string,
  signal?: AbortSignal,
): Promise<EngineerReviewResponse> {
  return apiRequest<EngineerReviewResponse>(
    `/projects/${projectId}/engineer/review`,
    {
      signal,
    },
  );
}

export async function signOffDisciplines(
  projectId: string,
  payload: {
    disciplines: string[];
    design_run_id?: string;
    license_number: string;
    comment: string;
  },
): Promise<EngineerSignOffResponse> {
  return apiRequest<EngineerSignOffResponse>(
    `/projects/${projectId}/engineer/signoff`,
    {
      body: payload,
      method: "POST",
    },
  );
}

export async function revokeSignOff(
  projectId: string,
  signOffId: string,
  comment: string,
): Promise<EngineerSignOffResponse> {
  return apiRequest<EngineerSignOffResponse>(
    `/projects/${projectId}/engineer/revoke-signoff/${signOffId}`,
    {
      body: { comment },
      method: "POST",
    },
  );
}

export async function downloadProjectPackage(
  projectId: string,
  audience: PackageAudience,
  runId: string,
  signal?: AbortSignal,
): Promise<Blob> {
  // Name the open run. Without it the server sends the active design instead.
  return apiBlobRequest(
    `/projects/${projectId}/packages/${audience}.zip?run_id=${encodeURIComponent(runId)}`,
    { projectId, audience, runId },
    signal,
  );
}

export async function downloadLapin3dPackage(
  designRunId: string,
  signal?: AbortSignal,
): Promise<Blob> {
  return apiBlobRequest(
    `/design-runs/${designRunId}/bim/lapin-package.zip`,
    {
      audience: "lapin",
      runId: designRunId,
    },
    signal,
  );
}

/** How a stored document was made, such as the page of each stair in A-11. */
export async function fetchExportMetadata(
  exportId: string,
  signal?: AbortSignal,
): Promise<{ metadata: Record<string, unknown> }> {
  return apiRequest(`/exports/${exportId}/metadata`, { signal });
}

export async function downloadExportFile(
  exportId: string,
  signal?: AbortSignal,
): Promise<ExportDownload> {
  return apiBinaryRequest(`/exports/${exportId}/download`, "*/*", { signal });
}

export async function fetchCommandSurfaceSnapshot(
  signal?: AbortSignal,
): Promise<CommandSurfaceSnapshot | null> {
  const projects = await apiRequest<ApiPage<ProjectRead>>("/projects?limit=1", {
    signal,
  });
  const project = projects.items[0];

  if (!project) {
    return {
      source: "api",
      projectId: null,
      projectName: "ยังไม่มีโปรเจกต์",
      projectStatus: "empty",
      conversationCount: 0,
      validationIssueCount: 0,
      exportCount: 0,
      reviewTaskCount: 0,
    };
  }

  const [conversations, validation, exports, reviewTasks] = await Promise.all([
    apiRequest<ApiPage<unknown>>(
      `/projects/${project.id}/conversations?limit=1`,
      { signal },
    ),
    apiRequest<ApiPage<unknown>>(`/projects/${project.id}/validation?limit=1`, {
      signal,
    }),
    apiRequest<ApiPage<unknown>>(`/projects/${project.id}/exports?limit=1`, {
      signal,
    }),
    apiRequest<ApiPage<unknown>>(
      `/projects/${project.id}/review-tasks?limit=1`,
      { signal },
    ),
  ]);

  return {
    source: "api",
    projectId: project.id,
    projectName: project.name,
    projectStatus: project.status,
    conversationCount: conversations.total,
    validationIssueCount: validation.total,
    exportCount: exports.total,
    reviewTaskCount: reviewTasks.total,
  };
}

export interface CanvasDataDTO {
  project_id: string;
  project_name: string;
  floors: {
    floor_id: string;
    floor_name: string;
    floor_number: number;
    rooms: {
      room_id: string;
      room_code?: string;
      name: string;
      x: number;
      y: number;
      width: number;
      length: number;
      area_m2: number;
      room_type: string;
      source_spec_id: string;
      design_run_id: string | null;
      source_status: string;
      geometry_lineage_status: string;
      dimension_source:
        | "persisted_room"
        | "persisted_boundary"
        | "run_calculation";
    }[];
    wall_segments: {
      wall_segment_id: string;
      room_id: string;
      start_x: number;
      start_y: number;
      end_x: number;
      end_y: number;
      thickness_m: number;
      height_m: number;
      wall_type_code: string | null;
      is_exterior: boolean;
      is_structural: boolean;
      adjacent_wall_segment_id: string | null;
      source: string;
      status: string;
      confidence: number | null;
      source_spec_id: string;
      design_run_id: string | null;
    }[];
    openings: {
      opening_id: string;
      wall_segment_id: string;
      room_id: string;
      opening_type: "door" | "window" | "opening";
      opening_subtype: string | null;
      width_m: number;
      height_m: number;
      sill_height_m: number;
      position_along_wall_m: number;
      swing_direction: string | null;
      swing_side: string | null;
      connects_to_room_id: string | null;
      source: string;
      status: string;
      confidence: number | null;
      source_spec_id: string;
      design_run_id: string | null;
    }[];
    total_width: number;
    total_length: number;
    origin_x: number;
    origin_y: number;
    stair?: import("../components/Canvas2D/types").StairPlanDTO;
    layout_variant: string;
    layout_source_status: string;
    geometry_lineage_status:
      | "run_scoped"
      | "baseline_room_units"
      | "mixed_atomic_room_units"
      | "incomplete"
      | "empty";
    circulation_status: "complete" | "incomplete" | "empty" | "needs_data";
    public_access_status?: "complete" | "incomplete" | "empty" | "needs_data";
    public_access_blocked_room_ids?: string[];
    circulation_room_count: number;
    circulation_connected_room_count: number;
    circulation_component_count: number;
  }[];
  spec_version: number;
  run_id: string | null;
}

export async function fetchCanvasData(
  projectId: string,
  runId?: string,
  signal?: AbortSignal,
): Promise<CanvasDataDTO> {
  const query = runId ? `?run_id=${encodeURIComponent(runId)}` : "";
  return apiRequest<CanvasDataDTO>(
    `/projects/${projectId}/canvas-data${query}`,
    { signal },
  );
}

export async function fetchProjectSurfaceSnapshot(
  project: ProjectRead,
  signal?: AbortSignal,
): Promise<CommandSurfaceSnapshot> {
  const [conversations, validation, exports, reviewTasks] = await Promise.all([
    apiRequest<ApiPage<unknown>>(
      `/projects/${project.id}/conversations?limit=1`,
      { signal },
    ),
    apiRequest<ApiPage<unknown>>(`/projects/${project.id}/validation?limit=1`, {
      signal,
    }),
    apiRequest<ApiPage<unknown>>(`/projects/${project.id}/exports?limit=1`, {
      signal,
    }),
    apiRequest<ApiPage<unknown>>(
      `/projects/${project.id}/review-tasks?limit=1`,
      { signal },
    ),
  ]);

  return {
    source: "api",
    projectId: project.id,
    projectName: project.name,
    projectStatus: project.status,
    conversationCount: conversations.total,
    validationIssueCount: validation.total,
    exportCount: exports.total,
    reviewTaskCount: reviewTasks.total,
  };
}

export async function apiRequest<T>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  const headers = new Headers({
    Accept: "application/json",
  });

  if (options.body !== undefined) {
    headers.set("Content-Type", "application/json");
  }

  const response = await sendRequest(
    path,
    {
      body:
        options.body === undefined ? undefined : JSON.stringify(options.body),
      credentials: "include",
      headers,
      method: options.method ?? "GET",
      signal: options.signal,
    },
    options.token,
  );

  if (!response.ok) {
    throw await toApiError(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

type PackageScope =
  | { audience: PackageAudience; projectId: string; runId: string }
  | { audience: "lapin"; runId: string };

export function packageDownloadError(error: unknown): string {
  if (error instanceof ApiError) {
    // The request already tried to renew the session, so pressing again cannot help.
    if (error.status === 401)
      return "เซสชันหมดอายุหรือยืนยันตัวตนไม่ได้ จึงยังไม่ได้ดาวน์โหลด กรุณาโหลดหน้านี้ใหม่เพื่อเข้าสู่ระบบอีกครั้ง แล้วกดดาวน์โหลด";
    if (error.status === 403) return "ไม่มีสิทธิ์ดาวน์โหลดเอกสารชุดนี้";
    switch (error.code) {
      case "server_busy":
        return "ระบบกำลังทำเอกสารชุดอื่นอยู่ กรุณารอสักครู่แล้วกดดาวน์โหลดอีกครั้ง";
      case "contractor_pack_locked":
        if (error.status === 409 && error.lockReason === "preliminary_basis") {
          return "รอบนี้ใช้ค่าร่าง จึงออกชุดผู้รับเหมาไม่ได้แม้ลงนามครบแล้ว กรุณาใช้ข้อมูลที่ยืนยันแล้วคำนวณรอบใหม่ในโครงการเดิม แล้วให้วิศวกรตรวจและลงนามครบทุกสาขา";
        }
        return "ยังดาวน์โหลดชุดผู้รับเหมาไม่ได้ กรุณาตรวจผลและเอกสารรอบล่าสุดให้ครบ แล้วให้วิศวกรลงนามครบทุกสาขา";
      case "draft_not_promoted":
        return "รุ่นนี้ยังเป็นผังร่าง จึงดาวน์โหลดได้เฉพาะแบบตัวอย่าง (ZIP) ชุดอื่นต้องเปิดจากแบบหลัก";
      case "run_not_found":
        return "ไม่พบรุ่นแบบนี้ในโครงการ กรุณาเปิดเอกสารจากโครงการอีกครั้ง";
      case "run_not_completed":
        return "รุ่นแบบนี้ยังคำนวณไม่เสร็จ จึงยังไม่มีชุดเอกสาร";
      case "preview_empty":
        return "ยังไม่มีไฟล์ตัวอย่าง กด Generate all หรือสร้างแปลน PDF ก่อน แล้วดาวน์โหลดได้ทันทีเมื่อมีไฟล์พร้อม";
      case "package_incomplete":
        return "เอกสารยังไม่ครบ กรุณาสร้างรายการที่ขาดแล้วลองใหม่";
      case "package_scope_mismatch":
        return "ชุดเอกสารไม่ตรงกับโครงการ รอบแบบ หรือผู้รับ กรุณาโหลดหน้าใหม่";
      case "invalid_package_zip":
        return "ไฟล์ ZIP ไม่สมบูรณ์ กรุณาลองดาวน์โหลดใหม่";
    }
  }
  return "ดาวน์โหลดไม่สำเร็จ กรุณาลองใหม่";
}

async function apiBlobRequest(
  path: string,
  scope: PackageScope,
  signal?: AbortSignal,
): Promise<Blob> {
  const headers = new Headers({ Accept: "application/zip" });
  const response = await sendRequest(path, {
    credentials: "include",
    headers,
    method: "GET",
    signal,
  });
  if (!response.ok) throw await toApiError(response);

  const invalid = () =>
    new ApiError("Incomplete ZIP package", 502, "invalid_package_zip");
  const mismatch = () =>
    new ApiError("Package scope mismatch", 409, "package_scope_mismatch");
  if (
    response.headers
      .get("Content-Type")
      ?.split(";")[0]
      ?.trim()
      .toLowerCase() !== "application/zip"
  ) {
    throw invalid();
  }
  // Only inflate the index. Preserve original package bytes for the download.
  const bytes = await response.arrayBuffer();
  const { unzipSync } = await import("fflate");
  const index =
    scope.audience === "lapin" ? "LAPIN-INTENT.json" : "manifest.json";
  const sizes = new Map<string, number>();
  let record: Record<string, unknown>;
  try {
    const files = unzipSync(new Uint8Array(bytes), {
      filter({ name, originalSize }) {
        if (sizes.has(name)) throw invalid();
        sizes.set(name, originalSize);
        return name === index;
      },
    });
    const data = files[index];
    if (!data) throw invalid();
    record = JSON.parse(new TextDecoder().decode(data));
    if (!record || typeof record !== "object" || Array.isArray(record))
      throw invalid();
  } catch {
    throw invalid();
  }
  if (scope.audience === "lapin") {
    const lineage = record.lineage;
    if (!sizes.get("BIM-MODEL.ifc") || !sizes.get("README-LAPIN.md"))
      throw invalid();
    if (
      !lineage ||
      typeof lineage !== "object" ||
      !("design_run_id" in lineage) ||
      lineage.design_run_id !== scope.runId
    )
      throw mismatch();
  } else {
    if (
      record.project_id !== scope.projectId ||
      record.audience !== scope.audience ||
      record.design_run_id !== scope.runId
    )
      throw mismatch();
    if (
      scope.audience === "preview" &&
      (record.status !== "PRELIMINARY" ||
        record.construction_release !== false ||
        !sizes.get("README-PRELIMINARY.txt") ||
        !sizes.get("cover.pdf"))
    )
      throw invalid();
    const docs = record.documents;
    if (
      !Array.isArray(docs) ||
      !docs.length ||
      docs.length !== record.document_count
    )
      throw invalid();
    const seen = new Set<string>();
    for (const entry of docs) {
      if (
        !entry ||
        typeof entry.filename !== "string" ||
        seen.has(entry.filename) ||
        !sizes.get(entry.filename) ||
        sizes.get(entry.filename) !== entry.bytes
      )
        throw invalid();
      if (
        !entry.filename.startsWith(scope.audience + "/") ||
        entry.design_run_id !== scope.runId
      )
        throw mismatch();
      seen.add(entry.filename);
    }
  }
  return new Blob([bytes], { type: "application/zip" });
}

export async function downloadOptionalBoq(
  runId: string,
  body: unknown,
): Promise<ExportDownload> {
  const media =
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
  const file = await apiBinaryRequest(
    `/design-runs/${encodeURIComponent(runId)}/boq/optional?workbook=true`,
    media,
    { method: "POST", body },
  );
  if (
    !file.contentType.startsWith(media) ||
    file.filename !== `BOQ-optional-${runId}.xlsx` ||
    file.blob.size === 0
  )
    throw new Error("เอกสารงานเพิ่มไม่ตรงกับรุ่น");
  return file;
}

async function apiBinaryRequest(
  path: string,
  accept: string,
  options: ApiRequestOptions = {},
): Promise<ExportDownload> {
  const headers = new Headers({ Accept: accept });
  if (options.body !== undefined)
    headers.set("Content-Type", "application/json");
  const response = await sendRequest(
    path,
    {
      credentials: "include",
      headers,
      body:
        options.body === undefined ? undefined : JSON.stringify(options.body),
      method: options.method ?? "GET",
      signal: options.signal,
    },
    options.token,
  );

  if (!response.ok) {
    throw await toApiError(response);
  }

  const contentType =
    response.headers.get("Content-Type") ?? "application/octet-stream";
  const filename = parseContentDispositionFilename(
    response.headers.get("Content-Disposition"),
  );

  return {
    blob: await response.blob(),
    contentType,
    filename: filename ?? "export.bin",
  };
}

function parseContentDispositionFilename(value: string | null): string | null {
  if (!value) {
    return null;
  }

  const utf8Match = /filename\*=UTF-8''([^;]+)/i.exec(value);
  if (utf8Match?.[1]) {
    return decodeURIComponent(utf8Match[1].trim().replace(/^"|"$/g, ""));
  }

  const filenameMatch = /filename="?([^";]+)"?/i.exec(value);
  if (filenameMatch?.[1]) {
    return filenameMatch[1].trim();
  }

  return null;
}

async function toApiError(response: Response): Promise<ApiError> {
  const seconds = Number(response.headers.get("Retry-After"));
  const retryAfter = seconds > 0 ? seconds : undefined;
  try {
    const payload = (await response.json()) as {
      detail?:
        | string
        | {
            code?: string;
            message?: string;
            lock_reason?: string;
            field_path?: string;
          };
    };
    if (typeof payload.detail === "object" && payload.detail !== null) {
      return new ApiError(
        payload.detail.message ??
          `SCAFFOLD API request failed: ${response.status}`,
        response.status,
        payload.detail.code ?? null,
        payload.detail.lock_reason,
        retryAfter,
        payload.detail.field_path,
      );
    }
    if (typeof payload.detail === "string") {
      return new ApiError(
        payload.detail,
        response.status,
        null,
        undefined,
        retryAfter,
      );
    }
  } catch {
    return new ApiError(
      `SCAFFOLD API request failed: ${response.status}`,
      response.status,
    );
  }

  return new ApiError(
    `SCAFFOLD API request failed: ${response.status}`,
    response.status,
  );
}
