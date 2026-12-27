import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import {
  fetchLayoutDrafts,
  type LayoutDraftSummary,
} from "../../services/scaffoldApi";
import { layoutDraftsKey } from "../../services/projectQueryKeys";
import LayoutGateNotice from "./LayoutGateNotice";

const STATUS: Record<LayoutDraftSummary["status"], string> = {
  calculating: "กำลังคำนวณ",
  checking: "กำลังทำเอกสารและตรวจ",
  held: "ตรวจยังไม่ผ่าน",
  superseded: "มีรุ่นใหม่กว่าแล้ว",
};

/** Open a layout that never became the active design. Each link names its own run. */
export default function LayoutDraftLinks({
  projectId,
  page,
  openRunId,
}: {
  projectId: string;
  page: "canvas" | "documents";
  openRunId?: string | null;
}) {
  const drafts = useQuery({
    queryKey: layoutDraftsKey(projectId),
    queryFn: ({ signal }) => fetchLayoutDrafts(projectId, signal),
    refetchInterval: (query) =>
      query.state.data?.some(
        ({ status }) => status === "calculating" || status === "checking",
      )
        ? 15_000
        : false,
  });
  if (drafts.isError)
    return <p role="alert">อ่านรายการผังร่างไม่ได้ กรุณาโหลดหน้าใหม่</p>;
  if (!drafts.data?.length) return null;

  const root = `/projects/${projectId}`;
  const open = openRunId
    ? drafts.data.find((draft) => draft.design_run_id === openRunId)
    : undefined;
  return (
    <section
      className="canvas-tool-section"
      aria-label="ผังร่าง"
      data-testid="layout-draft-links"
    >
      <h2>ผังร่าง</h2>
      {open && (
        <p role="note">
          กำลังดูร่างรุ่น {open.version} ซึ่งยังไม่ใช่แบบหลัก{" "}
          <Link to={`${root}/${page}`}>กลับไปแบบหลัก</Link>
        </p>
      )}
      {/* The canvas already shows this notice beside its plan. */}
      {page === "documents" && open?.status === "held" && (
        <LayoutGateNotice projectId={projectId} specId={open.spec_id} />
      )}
      {drafts.data.map((draft) => (
        <p key={draft.spec_id}>
          ร่างรุ่น {draft.version} · {STATUS[draft.status]}{" "}
          {draft.design_run_id && draft.run_status === "completed" ? (
            <>
              <Link
                to={`${root}/canvas?run_id=${draft.design_run_id}`}
                aria-label={`เปิดผังร่างรุ่น ${draft.version}`}
              >
                เปิดผัง
              </Link>{" "}
              <Link
                to={`${root}/documents?run_id=${draft.design_run_id}`}
                aria-label={`เปิดเอกสารร่างรุ่น ${draft.version}`}
              >
                เปิดเอกสาร
              </Link>
            </>
          ) : (
            "· ยังไม่มีผลคำนวณให้เปิด"
          )}
        </p>
      ))}
    </section>
  );
}
