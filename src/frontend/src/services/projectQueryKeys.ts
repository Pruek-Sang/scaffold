export const briefRunKey = (projectId: string) =>
  ["brief-design-run", projectId] as const;

export const scheduleKey = (projectId: string) =>
  ["project-schedule", projectId] as const;

export const canvasDataKey = (projectId: string) =>
  ["canvas-data", projectId] as const;

export const currentRunKey = (projectId: string, runId?: string) =>
  runId === undefined
    ? (["current-run", projectId] as const)
    : (["current-run", projectId, runId] as const);

export const layoutDraftsKey = (projectId: string) =>
  ["layout-drafts", projectId] as const;

export const runExportsKey = (runId: string | null, batchId?: string) =>
  batchId === undefined
    ? (["design-run-exports", runId] as const)
    : (["design-run-exports", runId, batchId] as const);
