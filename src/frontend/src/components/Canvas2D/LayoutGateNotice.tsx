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
  const unchecked = gateNames(data, "NOT_REGISTERED");
  return (
    <div role="note" data-testid="layout-gate-notice">
      <strong>ตรวจยังไม่ครบ (GATE_INCOMPLETE)</strong>
      {open.length > 0 && <p>ตรวจแล้ว ยังรอข้อมูล: {open.join(", ")}</p>}
      {unchecked.length > 0 && (
        <p>ยังไม่มีผลตรวจอัตโนมัติ: {unchecked.join(", ")}</p>
      )}
    </div>
  );
}
