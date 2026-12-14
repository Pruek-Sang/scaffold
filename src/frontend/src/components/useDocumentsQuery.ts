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
const GENERATE_BATCH_POLL_ATTEMPTS = 180;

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

async function waitForCanonicalExports(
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
      queryKey: batch
        ? ["design-run-exports", designRunId, batch.id]
        : ["design-run-exports", designRunId],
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
        ["design-run-exports", designRunId],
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
      if (state.status === "failed" || state.status === "expired") {
        const details = state.failed_codes.join(", ");
        throw new Error(
          details
            ? `Document generation failed: ${details}.`
            : "Document generation stopped. Try again.",
        );
      }
    }

    if (attempt < attempts - 1) {
      await wait(GENERATE_ALL_POLL_INTERVAL_MS);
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

export function useDocumentsQuery(projectId: string) {
  const queryClient = useQueryClient();
  const [activeFilter, setActiveFilter] = useState("All");
  const [search, setSearch] = useState("");
  const [generateAllProgress, setGenerateAllProgress] = useState<{
    done: number;
    total: number;
  } | null>(null);
  const [activeCategoryCodes, setActiveCategoryCodes] = useState<string[]>([]);

  const activeProjectId = projectId;

  const scheduleQuery = useQuery({
    enabled: Boolean(activeProjectId),
    queryFn: ({ signal }) => fetchProjectSchedule(activeProjectId!, signal),
    queryKey: ["project-schedule", activeProjectId],
  });
  const designRunId = scheduleQuery.data?.design_run_id ?? null;

  const exportsQuery = useQuery({
    enabled: Boolean(designRunId),
    queryFn: ({ signal }) => fetchDesignRunExports(designRunId!, signal),
    queryKey: ["design-run-exports", designRunId],
  });

  const generateOneMutation = useMutation({
    mutationFn: (documentCode: string) =>
      generateDesignRunExport(designRunId!, documentCode),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ["design-run-exports", designRunId],
      });
      await queryClient.invalidateQueries({
        queryKey: ["project-schedule", activeProjectId],
      });
    },
  });

  const generateAllMutation = useMutation({
    mutationFn: async () => {
      setGenerateAllProgress({ done: 0, total: GENERATE_ALL_CODES.length });
      const previousExports = await queryClient.fetchQuery({
        queryFn: () => fetchDesignRunExports(designRunId!),
        queryKey: ["design-run-exports", designRunId],
        staleTime: 0,
      });
      const batch = await generateAllDesignRunExports(designRunId!);
      const batchInfo = batch.batch_id
        ? { id: batch.batch_id, count: batch.document_count }
        : undefined;
      setGenerateAllProgress({
        done: 0,
        total: batchInfo?.count ?? GENERATE_ALL_CODES.length,
      });
      return waitForCanonicalExports(
        queryClient,
        designRunId!,
        new Set(previousExports.map((item) => item.id)),
        batchInfo,
        (done, total) => setGenerateAllProgress({ done, total }),
      );
    },
    onSettled: () => {
      setGenerateAllProgress(null);
    },
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ["design-run-exports", designRunId],
        }),
        queryClient.invalidateQueries({
          queryKey: ["project-schedule", activeProjectId],
        }),
      ]);
    },
  });

  const generateCategoryMutation = useMutation({
    mutationFn: async (codes: string[]) => {
      setActiveCategoryCodes(codes);
      for (const code of codes) {
        await generateDesignRunExport(designRunId!, code);
        await queryClient.invalidateQueries({
          queryKey: ["design-run-exports", designRunId],
        });
      }
    },
    onSettled: () => {
      setActiveCategoryCodes([]);
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ["project-schedule", activeProjectId],
      });
    },
  });

  const packageMutation = useMutation({
    mutationFn: (audience: PackageAudience) =>
      downloadProjectPackage(activeProjectId!, audience, designRunId!),
    onSuccess: (blob, audience) => {
      downloadBlob(
        blob,
        audience === "preview"
          ? `PRELIMINARY-preview-${designRunId?.slice(0, 8)}.zip`
          : `${audience}-package.zip`,
      );
    },
  });

  const lapin3dMutation = useMutation({
    mutationFn: () => downloadLapin3dPackage(designRunId!),
    onSuccess: (blob) => {
      downloadBlob(blob, "lapin-3d-package.zip");
    },
  });

  const documents = useMemo(
    () => buildDocuments(exportsQuery.data ?? [], scheduleQuery.data),
    [exportsQuery.data, scheduleQuery.data],
  );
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
