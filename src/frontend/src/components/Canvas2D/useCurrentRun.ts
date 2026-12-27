import { useQuery } from "@tanstack/react-query";

import { currentRunKey } from "../../services/projectQueryKeys";
import { fetchRevisionPage } from "../../services/runHistory";

/**
 * Ask the server whether this exact run is the current design of the project.
 * A spec can be the latest and still have a newer completed run, so the plan's
 * own `is_latest` flag is not enough. Anything but a fresh yes is read-only.
 */
export function useCurrentRun(projectId: string, runId?: string) {
  const query = useQuery({
    enabled: Boolean(runId),
    queryKey: currentRunKey(projectId, runId ?? ""),
    queryFn: async ({ signal }) => {
      const { runs } = await fetchRevisionPage(projectId, signal, {
        run: runId!,
      });
      const run = runs.find((row) => row.id === runId);
      return run?.status === "completed" && run.is_current === true;
    },
    gcTime: 0,
    refetchOnWindowFocus: false,
    retry: false,
    staleTime: 0,
  });
  const check: "pending" | "error" | undefined = query.isFetching
    ? "pending"
    : query.isError
      ? "error"
      : undefined;
  return {
    check,
    isCurrent: Boolean(runId) && !check && query.data === true,
    recheck: () => void query.refetch(),
  };
}
