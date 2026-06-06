import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";

import {
  downloadProjectPackage,
  fetchDesignRunExports,
  fetchProjectSchedule,
  generateAllDesignRunExports,
  generateDesignRunExport,
  type ExportRead,
} from "../services/scaffoldApi";
import {
  buildDocuments,
  DOCUMENTS,
  downloadBlob,
  hasDownloadableExport,
} from "./documentsCatalog";

const GENERATE_ALL_POLL_INTERVAL_MS = 2_000;
const GENERATE_ALL_POLL_ATTEMPTS = 45;

function wait(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

export function useDocumentsQuery(projectId: string) {
  const queryClient = useQueryClient();
  const [activeFilter, setActiveFilter] = useState("All");
  const [search, setSearch] = useState("");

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
    mutationFn: () => generateAllDesignRunExports(designRunId!),
    onSuccess: async () => {
      const requiredCodes = new Set(DOCUMENTS.map((document) => document.code));

      for (
        let attempt = 0;
        attempt < GENERATE_ALL_POLL_ATTEMPTS;
        attempt += 1
      ) {
        await queryClient.invalidateQueries({
          queryKey: ["design-run-exports", designRunId],
        });
        const exports =
          queryClient.getQueryData<ExportRead[]>([
            "design-run-exports",
            designRunId,
          ]) ?? [];
        const exportedCodes = new Set(
          exports
            .filter((item) => hasDownloadableExport(item))
            .map((item) => item.document_code),
        );
        const allGenerated = [...requiredCodes].every((code) =>
          exportedCodes.has(code),
        );

        if (allGenerated) {
          break;
        }

        await wait(GENERATE_ALL_POLL_INTERVAL_MS);
      }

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

  const packageMutation = useMutation({
    mutationFn: (audience: "owner" | "engineer" | "contractor") =>
      downloadProjectPackage(activeProjectId!, audience),
    onSuccess: (blob, audience) => {
      downloadBlob(blob, `${audience}-package.zip`);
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
    activeFilter,
    designRunId,
    documents,
    exportsQuery,
    filteredDocuments,
    generateAllMutation,
    generateOneMutation,
    packageMutation,
    scheduleQuery,
    search,
    setActiveFilter,
    setSearch,
  };
}
