import { useQuery } from "@tanstack/react-query";

import { fetchLayoutPromotion } from "../../services/scaffoldApi";
import { gateNames } from "./layoutGates";
import { useCurrentRun } from "./useCurrentRun";

/**
 * Tell the reader which checks a swapped revision has not been through yet.
 * A revision can be calculated again, so its result only speaks for the run it names.
 */
export default function LayoutGateNotice({
  projectId,
  specId,
  runId,
}: {
  projectId: string;
  specId: string;
  /** The run on screen. Without it no result can be tied to what is shown. */
  runId?: string | null;
}) {
  const promotion = useQuery({
    queryKey: ["layout-promotion", projectId, specId, runId],
    queryFn: ({ signal }) => fetchLayoutPromotion(projectId, specId, signal),
    refetchInterval: (query) =>
      query.state.data?.status === "calculating" ||
      query.state.data?.status === "checking"
        ? 15_000
        : false,
  });
  const data = promotion.data;
  // A failed recalculation is stored alone while the draft still names the run before it.
  const failedAgain =
    data?.gates.length === 1 && data.gates[0]?.code === "CALCULATION";
  const own = Boolean(runId) && data?.design_run_id === runId && !failedAgain;
  // A promoted revision may have been calculated again, so ask which run is in use.
  const active = useCurrentRun(
    projectId,
    data?.status === "promoted" && !own ? (runId ?? undefined) : undefined,
  );
  if (promotion.isError)
    return <p role="alert">อ่านผลตรวจของรุ่นนี้ไม่ได้ กรุณาโหลดหน้าใหม่</p>;
  if (!data) return null;
  if (!own) {
    const heading =
      data.status !== "promoted"
        ? "รุ่นนี้ยังเป็นร่าง แบบหลักยังเป็นรุ่นเดิม"
        : active.isCurrent
          ? "ผลคำนวณที่เปิดอยู่เป็นแบบหลัก แต่ยังไม่ผ่านการตรวจ"
          : active.check === "pending"
            ? "กำลังตรวจว่าผลคำนวณที่เปิดอยู่เป็นแบบหลักหรือไม่…"
            : active.check === "error" || !runId
              ? "ตรวจไม่ได้ว่าผลคำนวณที่เปิดอยู่เป็นแบบหลักหรือไม่"
              : "ผลคำนวณที่เปิดอยู่ไม่ใช่แบบหลัก";
    return (
      <div role="alert" data-testid="layout-gate-notice">
        <strong>{heading}</strong>
        <p>PRELIMINARY / NOT FOR CONSTRUCTION</p>
        <p>
          ยังไม่มีผลตรวจของผลคำนวณที่เปิดอยู่
          {data.design_run_id && " ผลที่บันทึกไว้เป็นของผลคำนวณอีกชุด"}
        </p>
      </div>
    );
  }
  if (data.gate_status === "GATE_COMPLETE") return null;
  const held = data.status === "held";
  if (data.status !== "promoted" && !held)
    return (
      <p role="alert" data-testid="layout-gate-notice">
        รุ่นนี้ยังเป็นร่าง แบบหลักยังเป็นรุ่นเดิม
      </p>
    );
  // The text of a failed check can carry an internal error, so name only the check.
  const failed = gateNames(data, "FAIL");
  const open = gateNames(data, "OPEN");
  const waiting = data.gates
    .filter((gate) => gate.status === "OPEN")
    .flatMap((gate) => gate.problems);
  const unchecked = gateNames(data, "NOT_REGISTERED");
  return (
    <div role={held ? "alert" : "note"} data-testid="layout-gate-notice">
      <strong>
        {held
          ? "รุ่นนี้ยังเป็นร่าง แบบหลักยังเป็นรุ่นเดิม"
          : "ตรวจยังไม่ครบ (GATE_INCOMPLETE)"}
      </strong>
      <p>PRELIMINARY / NOT FOR CONSTRUCTION</p>
      {failed.length > 0 && <p>ตรวจไม่ผ่าน: {failed.join(", ")}</p>}
      {open.length > 0 && <p>ตรวจแล้ว ยังรอข้อมูล: {open.join(", ")}</p>}
      {waiting.length > 0 && (
        <details key={specId}>
          <summary>รายการที่ยังขาด ({waiting.length})</summary>
          <ul>
            {waiting.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </details>
      )}
      {unchecked.length > 0 && (
        <p>ยังไม่มีผลตรวจอัตโนมัติ: {unchecked.join(", ")}</p>
      )}
      {held && failed.length + open.length + unchecked.length === 0 && (
        <p>ยังไม่มีข้อมูลสาเหตุของร่างนี้</p>
      )}
    </div>
  );
}
