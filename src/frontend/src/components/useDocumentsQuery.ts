import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";


import {
  downloadProjectPackage,
  fetchDesignRunExports,
  fetchProjectSchedule,
  generateAllDesignRunExports,
  generateDesignRunExport,
} from "../services/scaffoldApi";
import {
  buildDocuments,
  downloadBlob,
} from "./documentsCatalog";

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
      await queryClient.invalidateQueries({
        queryKey: ["design-run-exports", designRunId],
      });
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
