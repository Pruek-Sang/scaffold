export const scheduleKey = (projectId: string) =>
  ["project-schedule", projectId] as const;

export const layoutDraftsKey = (projectId: string) =>
  ["layout-drafts", projectId] as const;

export const runExportsKey = (runId: string | null, batchId?: string) =>
  batchId === undefined
    ? (["design-run-exports", runId] as const)
    : (["design-run-exports", runId, batchId] as const);
