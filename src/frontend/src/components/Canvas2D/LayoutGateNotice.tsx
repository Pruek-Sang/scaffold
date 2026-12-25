import { useQuery } from "@tanstack/react-query";

import { fetchLayoutPromotion } from "../../services/scaffoldApi";
import { gateNames } from "./layoutGates";

/** Tell the reader which checks a swapped revision has not been through yet. */
export default function LayoutGateNotice({
  projectId,
  specId,
}: {
  projectId: string;
  specId: string;
}) {
  const promotion = useQuery({
    queryKey: ["layout-promotion", projectId, specId],
    queryFn: ({ signal }) => fetchLayoutPromotion(projectId, specId, signal),
  });
  const data = promotion.data;
  if (promotion.isError)
    return <p role="alert">อ่านผลตรวจของรุ่นนี้ไม่ได้ กรุณาโหลดหน้าใหม่</p>;
  if (!data || data.gate_status === "GATE_COMPLETE") return null;
  if (data.status !== "promoted")
    return (
      <p role="alert" data-testid="layout-gate-notice">
        รุ่นนี้ยังเป็นร่าง แบบหลักยังเป็นรุ่นเดิม
      </p>
    );
  const open = gateNames(data, "OPEN");
  const waiting = data.gates
    .filter((gate) => gate.status === "OPEN")
    .flatMap((gate) => gate.problems);
  const unchecked = gateNames(data, "NOT_REGISTERED");
  return (
    <div role="note" data-testid="layout-gate-notice">
      <strong>ตรวจยังไม่ครบ (GATE_INCOMPLETE)</strong>
      <p>PRELIMINARY / NOT FOR CONSTRUCTION</p>
      {open.length > 0 && <p>ตรวจแล้ว ยังรอข้อมูล: {open.join(", ")}</p>}
      {waiting.length > 0 && (
        <details>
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
    </div>
  );
}
