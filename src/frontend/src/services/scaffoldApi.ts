type ApiPage<T> = {
  items: T[];
  total: number;
  offset: number;
  limit: number;
};

type ProjectRead = {
  id: string;
  name: string;
  code: string;
  status: string;
};

type ApiRequestOptions = {
  signal?: AbortSignal;
  token: string;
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

const API_BASE_URL = import.meta.env.VITE_SCAFFOLD_API_BASE_URL?.replace(/\/$/, "") ?? "";
const TOKEN_KEYS = ["scaffold.accessToken", "access_token"];

function getAccessToken(): string | null {
  if (typeof window === "undefined") {
    return null;
  }

  for (const key of TOKEN_KEYS) {
    const value = window.localStorage.getItem(key);
    if (value) {
      return value;
    }
  }

  return null;
}

async function apiGet<T>(path: string, options: ApiRequestOptions): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      Authorization: `Bearer ${options.token}`,
      Accept: "application/json",
    },
    signal: options.signal,
  });

  if (!response.ok) {
    throw new Error(`SCAFFOLD API request failed: ${response.status}`);
  }

  return (await response.json()) as T;
}

export async function fetchCommandSurfaceSnapshot(
  signal?: AbortSignal,
): Promise<CommandSurfaceSnapshot | null> {
  const token = getAccessToken();
  if (!API_BASE_URL || !token) {
    return null;
  }

  const options = { signal, token };
  const projects = await apiGet<ApiPage<ProjectRead>>("/projects?limit=1", options);
  const project = projects.items[0];

  if (!project) {
    return {
      source: "api",
      projectId: null,
      projectName: "No project",
      projectStatus: "empty",
      conversationCount: 0,
      validationIssueCount: 0,
      exportCount: 0,
      reviewTaskCount: 0,
    };
  }

  const [conversations, validation, exports, reviewTasks] = await Promise.all([
    apiGet<ApiPage<unknown>>(`/projects/${project.id}/conversations?limit=1`, options),
    apiGet<ApiPage<unknown>>(`/projects/${project.id}/validation?limit=1`, options),
    apiGet<ApiPage<unknown>>(`/projects/${project.id}/exports?limit=1`, options),
    apiGet<ApiPage<unknown>>(`/projects/${project.id}/review-tasks?limit=1`, options),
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
