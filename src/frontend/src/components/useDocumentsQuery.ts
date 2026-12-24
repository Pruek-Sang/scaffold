import { runExportsKey, scheduleKey } from "../services/projectQueryKeys";
import {
  type QueryClient,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useMemo, useState } from "react";

import {
  downloadLapin3dPackage,
  downloadProjectPackage,
  fetchDesignRunExports,
  fetchExportBatchStatus,
  fetchProjectSchedule,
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

function wait(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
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
    latestExports = await queryClient.fetchQuery({
      queryFn: () =>
        batch
          ? fetchDesignRunExports(designRunId, undefined, batch.id)
          : fetchDesignRunExports(designRunId),
      queryKey: runExportsKey(designRunId, batch?.id),
      staleTime: 0,
    });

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
      if (["failed", "expired", "cancelled"].includes(state.status)) {
        const details = state.failed_codes.join(", ");
        throw new Error(
          details
            ? `Document generation failed: ${details}.`
            : "Document generation stopped. Try again.",
        );
      }
    }

    if (attempt < attempts - 1) {
      await wait(
        batch && attempt >= BATCH_FAST_POLLS
          ? BATCH_SLOW_INTERVAL_MS
          : GENERATE_ALL_POLL_INTERVAL_MS,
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

  const scheduleQuery = useQuery({
    enabled: Boolean(projectId),
    queryFn: ({ signal }) => fetchProjectSchedule(projectId, signal),
    queryKey: scheduleKey(projectId),
  });
  const designRunId =
    explicitRunId ?? scheduleQuery.data?.design_run_id ?? null;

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
      const result = await generateDesignRunExport(targetRunId, documentCode);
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
    mutationFn: async () => {
      const targetRunId = designRunId;
      if (!targetRunId) {
        throw new Error("No design run selected for batch export.");
      }
      setGenerateAllProgress({ done: 0, total: GENERATE_ALL_CODES.length });
      const previousExports = await queryClient.fetchQuery({
        queryFn: () => fetchDesignRunExports(targetRunId),
        queryKey: runExportsKey(targetRunId),
        staleTime: 0,
      });
      const batch = await generateAllDesignRunExports(targetRunId);
      const batchInfo = batch.batch_id
        ? { id: batch.batch_id, count: batch.document_count }
        : undefined;
      setGenerateAllProgress({
        done: 0,
        total: batchInfo?.count ?? GENERATE_ALL_CODES.length,
      });
      const exports = await waitForCanonicalExports(
        queryClient,
        targetRunId,
        new Set(previousExports.map((item) => item.id)),
        batchInfo,
        (done, total) => setGenerateAllProgress({ done, total }),
      );
      return { exports, targetRunId };
    },
    onSettled: () => {
      setGenerateAllProgress(null);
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

  const generateCategoryMutation = useMutation({
    mutationFn: async (codes: string[]) => {
      const targetRunId = designRunId;
      if (!targetRunId) {
        throw new Error("No design run selected for category export.");
      }
      setActiveCategoryCodes(codes);
      for (const code of codes) {
        await generateDesignRunExport(targetRunId, code);
        await queryClient.invalidateQueries({
          queryKey: runExportsKey(targetRunId),
        });
      }
    },
    onSettled: () => {
      setActiveCategoryCodes([]);
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: scheduleKey(projectId),
      });
    },
  });

  const packageMutation = useMutation({
    mutationFn: async (audience: PackageAudience) => {
      const targetRunId = designRunId;
      if (!targetRunId) {
        throw new Error("No design run selected for package download.");
      }
      const blob = await downloadProjectPackage(
        projectId,
        audience,
        targetRunId,
      );
      return { blob, targetRunId };
    },
    onSuccess: ({ blob, targetRunId }, audience) => {
      downloadBlob(
        blob,
        audience === "preview"
          ? `PRELIMINARY-preview-${targetRunId.slice(0, 8)}.zip`
          : `${audience}-package.zip`,
      );
    },
  });

  const lapin3dMutation = useMutation({
    mutationFn: () => {
      const targetRunId = designRunId;
      if (!targetRunId) {
        throw new Error("No design run selected for 3D package download.");
      }
      return downloadLapin3dPackage(targetRunId);
    },
    onSuccess: (blob) => {
      downloadBlob(blob, "lapin-3d-package.zip");
    },
  });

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

  return {
    activeCategoryCodes,
    activeFilter,
    designRunId,
    documents,
    exportsQuery,
    filteredDocuments,
    generateAllMutation,
    generateAllProgress,
    generateCategoryMutation,
    generateOneMutation,
    lapin3dMutation,
    packageMutation,
    scheduleQuery,
    search,
    setActiveFilter,
    setSearch,
  };
}
