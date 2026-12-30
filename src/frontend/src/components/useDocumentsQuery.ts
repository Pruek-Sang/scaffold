import { runExportsKey, scheduleKey } from "../services/projectQueryKeys";
import {
  CancelledError,
  type QueryClient,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";

import {
  ApiError,
  downloadLapin3dPackage,
  downloadProjectPackage,
  fetchDesignRunExports,
  fetchExportBatchStatus,
  fetchProjectSchedule,
  fetchRunExportBatches,
  generateAllDesignRunExports,
  generateDesignRunExport,
  type ExportRead,
  type PackageAudience,
} from "../services/scaffoldApi";
import {
  buildDocuments,
  GENERATE_ALL_CODES,
  downloadBlob,
  hasDownloadableExport,
} from "./documentsCatalog";
import { revisionText } from "./revisionLabels";

const GENERATE_ALL_POLL_INTERVAL_MS = 2_000;
const GENERATE_ALL_POLL_ATTEMPTS = 45;
// Match the export service's 15-minute lease. Poll less often during CAD work.
const BATCH_FAST_POLLS = 30;
const BATCH_SLOW_INTERVAL_MS = 5_000;
const GENERATE_BATCH_POLL_ATTEMPTS =
  1 +
  BATCH_FAST_POLLS +
  Math.ceil(
    (15 * 60_000 - BATCH_FAST_POLLS * GENERATE_ALL_POLL_INTERVAL_MS) /
      BATCH_SLOW_INTERVAL_MS,
  );

type TrackedBatch = { id: string; count: number; background?: boolean };
class TerminalBatchError extends Error {}

/** The batch ended, and the server named no single document as the cause. */
export class BatchStoppedError extends TerminalBatchError {
  constructor(reason?: string | null) {
    super(["สร้างเอกสารชุดใหม่ไม่สำเร็จ", reason].filter(Boolean).join(" "));
    this.name = "BatchStoppedError";
  }
}

function batchKey(projectId: string, runId: string): string {
  return `scaffold:documents:batch:${encodeURIComponent(projectId)}:${encodeURIComponent(runId)}`;
}

function readBatch(key: string): TrackedBatch | undefined {
  try {
    const raw = window.sessionStorage.getItem(key);
    if (!raw) return undefined;
    const value = JSON.parse(raw) as TrackedBatch;
    if (
      value &&
      typeof value.id === "string" &&
      value.id &&
      Number.isInteger(value.count) &&
      value.count > 0
    ) {
      return { id: value.id, count: value.count };
    }
  } catch {
    /* Storage unavailable or invalid. */
  }
  return undefined;
}

function saveBatch(key: string, batch: TrackedBatch): void {
  try {
    window.sessionStorage.setItem(
      key,
      JSON.stringify({ id: batch.id, count: batch.count }),
    );
  } catch {
    /* Continue tracking in memory. */
  }
}

function clearBatch(key: string, id: string): void {
  try {
    if (readBatch(key)?.id === id) window.sessionStorage.removeItem(key);
  } catch {
    /* Storage unavailable. */
  }
}

function checkActive(signal?: AbortSignal): void {
  if (signal?.aborted)
    throw new DOMException("Tracking cancelled", "AbortError");
}

function wait(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException("Tracking cancelled", "AbortError"));
      return;
    }
    const abort = () => {
      window.clearTimeout(timer);
      reject(new DOMException("Tracking cancelled", "AbortError"));
    };
    const timer = window.setTimeout(() => {
      signal?.removeEventListener("abort", abort);
      resolve();
    }, ms);
    signal?.addEventListener("abort", abort, { once: true });
  });
}

/** The server gave no answer, as opposed to refusing this user or project. */
function isTemporary(error: unknown): boolean {
  if (error instanceof ApiError)
    return error.status >= 500 || [408, 429].includes(error.status);
  // `fetch` reports a lost connection this way.
  return error instanceof TypeError;
}

/** The run is not the main design, or that could not be confirmed. */
export class NotCurrentRunError extends Error {
  constructor() {
    super(revisionText.notCurrent);
    this.name = "NotCurrentRunError";
  }
}

/**
 * A download that failed for a run this page no longer shows. The notice of a stopped
 * download is not one of these, because it explains the change of run itself.
 */
function failedOnAnotherRun(
  { context, error }: { context: string | null | undefined; error: unknown },
  run: string | null,
): boolean {
  return (
    error !== null && !(error instanceof NotCurrentRunError) && context !== run
  );
}

function hasEveryCanonicalExport(
  exports: ExportRead[],
  previousExportIds: ReadonlySet<string>,
): boolean {
  const exportedCodes = new Set(
    exports
      .filter(
        (item) =>
          hasDownloadableExport(item) && !previousExportIds.has(item.id),
      )
      .map((item) => item.document_code),
  );

  return GENERATE_ALL_CODES.every((code) => exportedCodes.has(code));
}

export async function waitForCanonicalExports(
  queryClient: QueryClient,
  designRunId: string,
  previousExportIds: ReadonlySet<string>,
  batch?: { id: string; count: number },
  onProgress?: (done: number, total: number) => void,
  signal?: AbortSignal,
): Promise<ExportRead[]> {
  let latestExports: ExportRead[] = [];

  const attempts = batch
    ? GENERATE_BATCH_POLL_ATTEMPTS
    : GENERATE_ALL_POLL_ATTEMPTS;
  const targetTotal = batch?.count ?? GENERATE_ALL_CODES.length;
  for (let attempt = 0; attempt < attempts; attempt += 1) {
    // A POST 202 means the server accepted the job, not that the Documents
    // view can already preview its output. Fetch a fresh response rather than
    // reading the cache invalidation race from the previous render.
    checkActive(signal);
    latestExports = await queryClient.fetchQuery({
      queryFn: () =>
        batch
          ? fetchDesignRunExports(designRunId, signal, batch.id)
          : fetchDesignRunExports(designRunId, signal),
      queryKey: runExportsKey(designRunId, batch?.id),
      staleTime: 0,
    });

    checkActive(signal);
    const readyInBatch = latestExports.filter(
      (item) =>
        hasDownloadableExport(item) &&
        (batch ? item.batch_id === batch.id : !previousExportIds.has(item.id)),
    );
    const readyCodes = new Set(readyInBatch.map((item) => item.document_code));
    onProgress?.(readyCodes.size, targetTotal);
    if (readyInBatch.length > 0) {
      // Stream completed files immediately into the live Documents grid so
      // users can preview/download fast files while CAD/DXF finishes.
      queryClient.setQueryData<ExportRead[]>(
        runExportsKey(designRunId),
        (current = []) => {
          const byCode = new Map(
            current.map((item) => [item.document_code, item]),
          );
          for (const fresh of readyInBatch) {
            byCode.set(fresh.document_code, fresh);
          }
          return Array.from(byCode.values());
        },
      );
    }

    if (
      hasEveryCanonicalExport(latestExports, previousExportIds) &&
      (!batch ||
        (latestExports.every(
          (item) => item.batch_id === batch.id && hasDownloadableExport(item),
        ) &&
          latestExports.length === batch.count &&
          new Set(latestExports.map((item) => item.document_code)).size ===
            batch.count))
    ) {
      return latestExports;
    }

    if (batch) {
      const state = await fetchExportBatchStatus(designRunId, batch.id);
      checkActive(signal);
      if (["failed", "expired", "cancelled"].includes(state.status)) {
        const details = state.failed_codes.join(", ");
        if (!details) throw new BatchStoppedError(state.reason);
        throw new TerminalBatchError(
          `Document generation failed: ${details}.` +
            (state.reason ? ` ${state.reason}` : ""),
        );
      }
    }

    if (attempt < attempts - 1) {
      await wait(
        batch && attempt >= BATCH_FAST_POLLS
          ? BATCH_SLOW_INTERVAL_MS
          : GENERATE_ALL_POLL_INTERVAL_MS,
        signal,
      );
    }
  }

  const availableCodes = latestExports
    .filter(
      (item) => hasDownloadableExport(item) && !previousExportIds.has(item.id),
    )
    .map((item) => item.document_code)
    .sort()
    .join(", ");
  throw new Error(
    "Document generation did not complete before the waiting limit. " +
      `Available exports: ${availableCodes || "none"}.`,
  );
}

export function useDocumentsQuery(
  projectId: string,
  explicitRunId?: string | null,
) {
  const queryClient = useQueryClient();
  const [activeFilter, setActiveFilter] = useState("All");
  const [search, setSearch] = useState("");
  const [generateAllProgress, setGenerateAllProgress] = useState<{
    done: number;
    total: number;
  } | null>(null);
  const [activeCategoryCodes, setActiveCategoryCodes] = useState<string[]>([]);

  const scheduleOptions = {
    queryFn: async ({ signal }: { signal: AbortSignal }) => {
      const schedule = await fetchProjectSchedule(projectId, signal);
      if (schedule.project_id !== projectId)
        throw new Error("Project schedule mismatch");
      return schedule;
    },
    queryKey: scheduleKey(projectId),
    // The schedule names the current run, so an earlier visit cannot answer for this one.
    staleTime: 0,
  };
  const scheduleQuery = useQuery({
    ...scheduleOptions,
    enabled: Boolean(projectId),
    refetchOnMount: "always",
    refetchInterval: ({ state }) => {
      if (explicitRunId || state.error) return false;
      return state.data?.run_in_progress ? 5000 : false;
    },
    // Another tab may have changed the main design while this one was hidden.
    refetchOnWindowFocus: "always",
  });
  const designRunId =
    explicitRunId ?? scheduleQuery.data?.design_run_id ?? null;
  const readOnly = Boolean(
    designRunId &&
    (scheduleQuery.isError ||
      !scheduleQuery.isFetchedAfterMount ||
      scheduleQuery.data?.design_run_id !== designRunId),
  );
  // The run this session last saw as current. It never allows a write. It only lets
  // the page keep unsent form values while the schedule cannot be read for a moment.
  const [confirmedRun, setConfirmedRun] = useState<string | null>(null);
  const draftsHeld =
    readOnly &&
    confirmedRun === designRunId &&
    scheduleQuery.data?.design_run_id === designRunId &&
    isTemporary(scheduleQuery.error);
  const nextConfirmed = readOnly && !draftsHeld ? null : designRunId;
  if (nextConfirmed !== confirmedRun) setConfirmedRun(nextConfirmed);

  const tracking = useRef<{
    controller: AbortController;
    busy: boolean;
    run: string;
  } | null>(null);

  function sessionSignal(run: string) {
    const scope = tracking.current;
    if (!scope || scope.run !== run)
      throw new DOMException("Session changed", "AbortError");
    checkActive(scope.controller.signal);
    return scope.controller.signal;
  }

  /**
   * The schedule from a read that started after this call. `fetchQuery` joins a read
   * already on its way, and that one may have started before the run was replaced.
   * It is waited for, not cancelled, because another request may depend on it.
   */
  async function readScheduleAgain(signal: AbortSignal) {
    const state = queryClient.getQueryState(scheduleOptions.queryKey);
    let joinsOlderRead = state !== undefined && state.fetchStatus !== "idle";
    for (;;) {
      try {
        const answer = await queryClient.fetchQuery(scheduleOptions);
        checkActive(signal);
        if (!joinsOlderRead) return answer;
      } catch (error) {
        checkActive(signal);
        // A newer read took the place of this one. Any other failure stops the write.
        if (!(error instanceof CancelledError)) throw error;
      }
      joinsOlderRead = false;
    }
  }

  /** Read the current run again right before a write. Another tab may have replaced it. */
  async function confirmCurrent(run: string, signal: AbortSignal) {
    if (readOnly) throw new NotCurrentRunError();
    const latest = await readScheduleAgain(signal);
    if (latest.design_run_id !== run) throw new NotCurrentRunError();
  }

  /**
   * Download a package for `run`. An issued package belongs to the main design. The
   * wait can be long, so the main design is read again before the file is saved.
   */
  async function downloadForRun(
    run: string,
    signal: AbortSignal,
    issued: boolean,
    download: () => Promise<Blob>,
  ): Promise<Blob> {
    let blob: Blob;
    try {
      if (issued) await confirmCurrent(run, signal);
      blob = await download();
    } catch (error) {
      // This page moved to another run and cancelled the request itself.
      if (signal.aborted) throw new NotCurrentRunError();
      throw error;
    }
    try {
      if (issued) await confirmCurrent(run, signal);
      checkActive(signal);
    } catch {
      // Without a confirmed answer, the file is not issued.
      throw new NotCurrentRunError();
    }
    return blob;
  }

  const exportsQuery = useQuery({
    enabled: Boolean(designRunId),
    queryFn: ({ signal }) => fetchDesignRunExports(designRunId!, signal),
    queryKey: runExportsKey(designRunId),
  });

  const generateOneMutation = useMutation({
    mutationFn: async (documentCode: string) => {
      const targetRunId = designRunId;
      if (!targetRunId) {
        throw new Error("No design run selected for document export.");
      }
      const signal = sessionSignal(targetRunId);
      await confirmCurrent(targetRunId, signal);
      const result = await generateDesignRunExport(
        targetRunId,
        documentCode,
        signal,
      );
      checkActive(signal);
      return { result, targetRunId };
    },
    onSuccess: async ({ targetRunId }) => {
      await queryClient.invalidateQueries({
        queryKey: runExportsKey(targetRunId),
      });
      await queryClient.invalidateQueries({
        queryKey: scheduleKey(projectId),
      });
    },
  });

  const generateAllMutation = useMutation({
    mutationFn: async (resume: TrackedBatch | void) => {
      const targetRunId = designRunId;
      if (!targetRunId) {
        throw new Error("No design run selected for batch export.");
      }
      const scope = tracking.current;
      if (readOnly && !resume) throw new NotCurrentRunError();
      if (!scope || scope.run !== targetRunId || scope.busy)
        throw new Error("Document tracking already active or unavailable.");
      scope.busy = true;
      const signal = scope.controller.signal;
      const key = batchKey(projectId, targetRunId);
      // Recovery must stay read-only even if storage disappears before the mutation starts.
      let batchInfo = resume || readBatch(key);
      const previousIds = new Set<string>();
      try {
        checkActive(signal);
        setGenerateAllProgress({
          done: 0,
          total: batchInfo?.count ?? GENERATE_ALL_CODES.length,
        });
        if (!batchInfo) {
          const previous = await queryClient.fetchQuery({
            queryFn: () => fetchDesignRunExports(targetRunId, signal),
            queryKey: runExportsKey(targetRunId),
            staleTime: 0,
          });
          checkActive(signal);
          for (const item of previous) previousIds.add(item.id);
          await confirmCurrent(targetRunId, signal);
          const batch = await generateAllDesignRunExports(targetRunId);
          batchInfo = batch.batch_id
            ? { id: batch.batch_id, count: batch.document_count }
            : undefined;
          // Preserve an accepted batch even if navigation happened during POST.
          if (batchInfo) saveBatch(key, batchInfo);
        }
        checkActive(signal);
        const exports = await waitForCanonicalExports(
          queryClient,
          targetRunId,
          previousIds,
          batchInfo,
          (done, total) => {
            if (!signal.aborted) setGenerateAllProgress({ done, total });
          },
          signal,
        );
        if (batchInfo) clearBatch(key, batchInfo.id);
        return { exports, targetRunId };
      } catch (error) {
        if (batchInfo && error instanceof TerminalBatchError)
          clearBatch(key, batchInfo.id);
        throw error;
      } finally {
        scope.busy = false;
        if (!signal.aborted) setGenerateAllProgress(null);
      }
    },
    onSuccess: async ({ targetRunId }) => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: runExportsKey(targetRunId),
        }),
        queryClient.invalidateQueries({
          queryKey: scheduleKey(projectId),
        }),
      ]);
    },
  });

  const { mutate: resumeBatch, reset: resetBatch } = generateAllMutation;
  useEffect(() => {
    resetBatch();
    setGenerateAllProgress(null);
    if (!designRunId) return;
    const scope = {
      controller: new AbortController(),
      busy: false,
      run: designRunId,
    };
    tracking.current = scope;
    const key = batchKey(projectId, designRunId);
    async function follow() {
      let accepted = readBatch(key);
      if (!accepted) {
        const [batch] = await fetchRunExportBatches(
          scope.run,
          scope.controller.signal,
        );
        // A request for a few documents is shorter than the whole set.
        if (
          batch?.status === "processing" &&
          batch.document_count >= GENERATE_ALL_CODES.length
        )
          accepted = {
            id: batch.batch_id,
            count: batch.document_count,
            background: true,
          };
      }
      if (!scope.controller.signal.aborted && !scope.busy && accepted) {
        resumeBatch(accepted);
      }
    }
    // Defer recovery so Strict Mode's setup/cleanup probe cannot start a poll.
    const timer = window.setTimeout(() => {
      // Without an answer the page still lists the finished files.
      follow().catch(() => undefined);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      scope.controller.abort();
      if (tracking.current === scope) tracking.current = null;
    };
  }, [projectId, designRunId, resumeBatch, resetBatch]);

  const generateCategoryMutation = useMutation({
    mutationFn: async (codes: string[]) => {
      const targetRunId = designRunId;
      if (!targetRunId) {
        throw new Error("No design run selected for category export.");
      }
      const signal = sessionSignal(targetRunId);
      setActiveCategoryCodes(codes);
      for (const code of codes) {
        checkActive(signal);
        await confirmCurrent(targetRunId, signal);
        await generateDesignRunExport(targetRunId, code, signal);
        checkActive(signal);
        await queryClient.invalidateQueries({
          queryKey: runExportsKey(targetRunId),
        });
      }
    },
    onSettled: (_data, _error, codes) => {
      // A late end on the previous run must not clear what the new run started.
      setActiveCategoryCodes((current) => (current === codes ? [] : current));
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: scheduleKey(projectId),
      });
    },
  });

  // The schedule can move this page to another run without a remount.
  const { reset: resetOne } = generateOneMutation;
  const { reset: resetCategory } = generateCategoryMutation;
  useEffect(() => {
    resetOne();
    resetCategory();
  }, [projectId, designRunId, resetOne, resetCategory]);

  const packageMutation = useMutation({
    onMutate: () => designRunId,
    mutationFn: async (audience: PackageAudience) => {
      const targetRunId = designRunId;
      if (!targetRunId) {
        throw new Error("No design run selected for package download.");
      }
      const signal = sessionSignal(targetRunId);
      // History keeps its preview pack. The issued packages belong to the current run.
      const blob = await downloadForRun(
        targetRunId,
        signal,
        audience !== "preview",
        () => downloadProjectPackage(projectId, audience, targetRunId, signal),
      );
      return { blob, targetRunId, signal };
    },
    onSuccess: ({ blob, targetRunId, signal }, audience) => {
      if (signal.aborted) return;
      downloadBlob(
        blob,
        audience === "preview"
          ? `PRELIMINARY-preview-${targetRunId.slice(0, 8)}.zip`
          : `${audience}-package.zip`,
      );
    },
  });

  const lapin3dMutation = useMutation({
    onMutate: () => designRunId,
    mutationFn: async () => {
      const targetRunId = designRunId;
      if (!targetRunId) {
        throw new Error("No design run selected for 3D package download.");
      }
      const signal = sessionSignal(targetRunId);
      const blob = await downloadForRun(targetRunId, signal, true, () =>
        downloadLapin3dPackage(targetRunId, signal),
      );
      return { blob, signal };
    },
    onSuccess: ({ blob, signal }) => {
      if (signal.aborted) return;
      downloadBlob(blob, "lapin-3d-package.zip");
    },
  });

  // A message about one project or chosen revision never shows on another.
  const { reset: resetPackage } = packageMutation;
  const { reset: resetLapin } = lapin3dMutation;
  useEffect(() => {
    resetPackage();
    resetLapin();
  }, [projectId, explicitRunId, resetPackage, resetLapin]);
  // The schedule can also move this page to another run, without a new address.
  const packageLeft = failedOnAnotherRun(packageMutation, designRunId);
  const lapinLeft = failedOnAnotherRun(lapin3dMutation, designRunId);
  useEffect(() => {
    if (packageLeft) resetPackage();
    if (lapinLeft) resetLapin();
  }, [packageLeft, lapinLeft, resetPackage, resetLapin]);

  const documents = useMemo(() => {
    // The schedule is project-wide. Never borrow readiness, export IDs or
    // preview context from the newest run when replaying another revision.
    const schedule = scheduleQuery.data;
    const context =
      explicitRunId && schedule?.design_run_id !== explicitRunId
        ? {
            project_id: projectId,
            project_name: schedule?.project_name ?? "",
            design_run_id: explicitRunId,
            rows: [],
          }
        : schedule;
    return buildDocuments(exportsQuery.data ?? [], context);
  }, [exportsQuery.data, scheduleQuery.data, projectId, explicitRunId]);
  const filteredDocuments = documents.filter((document) => {
    const matchesFilter =
      activeFilter === "All" || document.category === activeFilter;
    const needle = search.trim().toLowerCase();
    const matchesSearch =
      !needle ||
      document.title.toLowerCase().includes(needle) ||
      document.code.toLowerCase().includes(needle);
    return matchesFilter && matchesSearch;
  });

  const isBackgroundBatch =
    generateAllMutation.isPending &&
    Boolean(generateAllMutation.variables?.background);

  return {
    activeCategoryCodes,
    activeFilter,
    readOnly,
    designRunId,
    documents,
    draftsHeld,
    exportsQuery,
    filteredDocuments,
    generateAllMutation,
    generateAllProgress,
    generateCategoryMutation,
    generateOneMutation,
    isBackgroundBatch,
    lapin3dMutation,
    packageMutation,
    scheduleQuery,
    search,
    setActiveFilter,
    setSearch,
  };
}
