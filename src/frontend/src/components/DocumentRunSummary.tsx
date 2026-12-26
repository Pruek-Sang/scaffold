import type { FC } from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchRevisionPage } from "../services/runHistory";
import { revisionText } from "./revisionLabels";

import type { ProjectScheduleResponse } from "../services/scaffoldApi";
import type { DocumentViewModel } from "./documentsCatalog";

interface DocumentRunSummaryProps {
  designRunId: string | null;
  documents: DocumentViewModel[];
  schedule: ProjectScheduleResponse | null;
  readOnly: boolean;
}

export const DocumentRunSummary: FC<DocumentRunSummaryProps> = ({
  designRunId,
  documents,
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
  const liveCount = documents.filter(
    (document) => document.status === "live",
  ).length;

  return (
    <header className="documents-summary">
      <div
        data-design-run-id={designRunId ?? ""}
        title={designRunId ?? undefined}
      >
        <p className="eyebrow">
          Document Center {version.data != null ? `· V${version.data}` : null}
        </p>
        <h2>{schedule?.project_name ?? "โครงการปัจจุบัน"}</h2>
        <p>
          {designRunId
            ? `รุ่นแบบ ${designRunId.slice(0, 8).toUpperCase()} · พร้อมดาวน์โหลดแล้ว ${liveCount}/${documents.length} รายการ`
            : "ยังไม่มีผลคำนวณแบบจำลอง กรุณากลับไปหน้า Brief Mode เพื่อยืนยันข้อมูลและกด Run design model ก่อนสร้างเอกสาร"}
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
