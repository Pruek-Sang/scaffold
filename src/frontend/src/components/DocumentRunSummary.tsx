import type { FC } from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchRevisionPage } from "../services/runHistory";
import { readableReference, revisionText } from "./revisionLabels";

import type { ProjectScheduleResponse } from "../services/scaffoldApi";

interface DocumentRunSummaryProps {
  designRunId: string | null;
  statusText: string;
  schedule: ProjectScheduleResponse | null;
  readOnly: boolean;
}

export const DocumentRunSummary: FC<DocumentRunSummaryProps> = ({
  designRunId,
  statusText,
  schedule,
  readOnly,
}) => {
  const projectId = schedule?.project_id;
  const version = useQuery({
    enabled: Boolean(projectId && designRunId),
    queryKey: ["document-version", projectId, designRunId],
    queryFn: async ({ signal }) => {
      const page = await fetchRevisionPage(projectId!, signal, {
        run: designRunId!,
      });
      return page.runs.find((run) => run.id === designRunId)?.version ?? null;
    },
    retry: false,
  });
  return (
    <header className="documents-summary">
      <div
        data-design-run-id={designRunId ?? ""}
        title={designRunId ?? undefined}
      >
        <p className="eyebrow">
          Document Center {version.data != null ? `· V${version.data}` : null}
        </p>
        <h2 title={schedule?.project_name ?? undefined}>
          {readableReference(schedule?.project_name ?? "โครงการปัจจุบัน")}
        </h2>
        <p aria-live="polite">
          {designRunId && `รุ่นแบบ ${designRunId.slice(0, 8).toUpperCase()} · `}
          {statusText}
        </p>
      </div>
      <div className="revision-state">
        <strong>Engineering HOLD</strong>
        <small>
          {readOnly
            ? revisionText.readonly
            : "PRELIMINARY / NOT FOR CONSTRUCTION"}
        </small>
      </div>
    </header>
  );
};
