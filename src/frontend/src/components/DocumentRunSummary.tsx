import type { FC } from "react";

import type { ProjectScheduleResponse } from "../services/scaffoldApi";
import type { DocumentViewModel } from "./documentsCatalog";

interface DocumentRunSummaryProps {
  designRunId: string | null;
  documents: DocumentViewModel[];
  schedule: ProjectScheduleResponse | null;
}

export const DocumentRunSummary: FC<DocumentRunSummaryProps> = ({
  designRunId,
  documents,
  schedule,
}) => {
  const liveCount = documents.filter(
    (document) => document.status === "live",
  ).length;

  return (
    <header className="documents-summary">
      <div>
        <p className="eyebrow">Document Center</p>
        <h2>{schedule?.project_name ?? "Current project"}</h2>
        <p>
          {designRunId
            ? `Design run ${designRunId}. ${liveCount}/${documents.length} files are available.`
            : "No design run is ready yet. Return to Brief Mode, finish the brief, then click Run design model before generating documents."}
        </p>
      </div>
      <span className="status-badge tone-info">
        {designRunId ? "API linked" : "Waiting for design run"}
      </span>
    </header>
  );
};
