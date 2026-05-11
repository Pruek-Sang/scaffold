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

export type BriefInputPayload = {
  type: "text" | "json" | "form" | "file_upload";
  content: string;
  explicit_tier?: "brief" | "detailed" | "structured" | null;
};

export type BriefTurnResponse = {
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
  citations: RagCitation[];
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

  constructor(message: string, status: number, code: string | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

const API_BASE_URL = import.meta.env.VITE_SCAFFOLD_API_BASE_URL?.replace(/\/$/, "") ?? "";
let authTokenProvider: AuthTokenProvider = () => null;

export function configureAuthTokenProvider(provider: AuthTokenProvider) {
  authTokenProvider = provider;
}

export async function loginUser(payload: {
  email: string;
  password: string;
  totp_code?: string;
}): Promise<AuthTokenResponse> {
  return apiRequest<AuthTokenResponse>("/auth/login", {
    body: payload,
    method: "POST",
    token: null,
  });
}

export async function registerUser(payload: {
  display_name: string;
  email: string;
  password: string;
}): Promise<{ id: string; email: string; display_name: string; message: string }> {
  return apiRequest("/auth/register", {
    body: payload,
    method: "POST",
    token: null,
  });
}

export async function refreshSession(): Promise<AuthTokenResponse> {
  return apiRequest<AuthTokenResponse>("/auth/refresh", {
    method: "POST",
    token: null,
  });
}

export async function logoutUser(): Promise<void> {
  await apiRequest<{ message: string }>("/auth/logout", {
    method: "POST",
  });
}

export async function fetchCurrentUser(): Promise<CurrentUser> {
  return apiRequest<CurrentUser>("/me");
}

export async function fetchProjects(signal?: AbortSignal): Promise<ApiPage<ProjectRead>> {
  return apiRequest<ApiPage<ProjectRead>>("/projects?limit=20&sort_by=updated_at&order=desc", {
    signal,
  });
}

export async function fetchProject(projectId: string, signal?: AbortSignal): Promise<ProjectRead> {
  return apiRequest<ProjectRead>(`/projects/${projectId}`, { signal });
}

export async function fetchCatalogEntries(
  signal?: AbortSignal,
): Promise<ApiPage<CatalogEntryRead>> {
  return apiRequest<ApiPage<CatalogEntryRead>>(
    "/catalog?limit=100&sort_by=name&order=asc&is_active=true",
    { signal },
  );
}

export async function fetchAiQuota(signal?: AbortSignal): Promise<AiQuota> {
  return apiRequest<AiQuota>("/ai/quota", { signal });
}

export async function ingestRagKnowledge(payload: {
  embedding_mode?: EmbeddingMode;
  knowledge_root?: string | null;
} = {}): Promise<RagIngestResponse> {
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

export async function submitBriefTurn(
  projectId: string,
  payload: {
    conversation_id?: string | null;
    input: BriefInputPayload;
  },
): Promise<BriefTurnResponse> {
  return apiRequest<BriefTurnResponse>(`/brief/projects/${projectId}/turns`, {
    body: payload,
    method: "POST",
  });
}

export async function fetchCommandSurfaceSnapshot(
  signal?: AbortSignal,
): Promise<CommandSurfaceSnapshot | null> {
  const projects = await apiRequest<ApiPage<ProjectRead>>("/projects?limit=1", { signal });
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
    apiRequest<ApiPage<unknown>>(`/projects/${project.id}/conversations?limit=1`, { signal }),
    apiRequest<ApiPage<unknown>>(`/projects/${project.id}/validation?limit=1`, { signal }),
    apiRequest<ApiPage<unknown>>(`/projects/${project.id}/exports?limit=1`, { signal }),
    apiRequest<ApiPage<unknown>>(`/projects/${project.id}/review-tasks?limit=1`, { signal }),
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
      name: string;
      x: number;
      y: number;
      width: number;
      length: number;
      area_m2: number;
      room_type: string;
    }[];
    total_width: number;
    total_length: number;
  }[];
  spec_version: number;
  run_id: string | null;
}

export async function fetchCanvasData(
  projectId: string,
  runId?: string,
  signal?: AbortSignal,
): Promise<CanvasDataDTO> {
  const query = runId
    ? `?run_id=${runId}`
    : "";
  return apiRequest<CanvasDataDTO>(`/projects/${projectId}/canvas-data${query}`, { signal });
}

export async function fetchProjectSurfaceSnapshot(
  project: ProjectRead,
  signal?: AbortSignal,
): Promise<CommandSurfaceSnapshot> {
  const [conversations, validation, exports, reviewTasks] = await Promise.all([
    apiRequest<ApiPage<unknown>>(`/projects/${project.id}/conversations?limit=1`, { signal }),
    apiRequest<ApiPage<unknown>>(`/projects/${project.id}/validation?limit=1`, { signal }),
    apiRequest<ApiPage<unknown>>(`/projects/${project.id}/exports?limit=1`, { signal }),
    apiRequest<ApiPage<unknown>>(`/projects/${project.id}/review-tasks?limit=1`, { signal }),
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
  const token = options.token === undefined ? authTokenProvider() : options.token;
  const headers = new Headers({
    Accept: "application/json",
  });

  if (options.body !== undefined) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE_URL}/api/v1${path}`, {
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    credentials: "include",
    headers,
    method: options.method ?? "GET",
    signal: options.signal,
  });

  if (!response.ok) {
    throw await toApiError(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

async function toApiError(response: Response): Promise<ApiError> {
  try {
    const payload = (await response.json()) as {
      detail?: string | { code?: string; message?: string };
    };
    if (typeof payload.detail === "object" && payload.detail !== null) {
      return new ApiError(
        payload.detail.message ?? `SCAFFOLD API request failed: ${response.status}`,
        response.status,
        payload.detail.code ?? null,
      );
    }
    if (typeof payload.detail === "string") {
      return new ApiError(payload.detail, response.status);
    }
  } catch {
    return new ApiError(`SCAFFOLD API request failed: ${response.status}`, response.status);
  }

  return new ApiError(`SCAFFOLD API request failed: ${response.status}`, response.status);
}
