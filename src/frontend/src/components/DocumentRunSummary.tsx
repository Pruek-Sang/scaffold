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
      <div data-design-run-id={designRunId ?? ""}>
        <p className="eyebrow">Document Center</p>
        <h2>{schedule?.project_name ?? "โครงการปัจจุบัน"}</h2>
        <p>
          {designRunId
            ? `รุ่นแบบ ${designRunId.slice(0, 8).toUpperCase()} · พร้อมดาวน์โหลดแล้ว ${liveCount}/${documents.length} รายการ`
            : "ยังไม่มีผลคำนวณแบบจำลอง กรุณากลับไปหน้า Brief Mode เพื่อยืนยันข้อมูลและกด Run design model ก่อนสร้างเอกสาร"}
        </p>
      </div>
      <span className="status-badge tone-info">
        {designRunId ? "API linked" : "Waiting for design run"}
      </span>
    </header>
  );
};
