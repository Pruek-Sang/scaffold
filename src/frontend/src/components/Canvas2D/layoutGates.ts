import type { LayoutPromotion } from "../../services/scaffoldApi";

const GATE_NAMES: Record<string, string> = {
  CALCULATION: "การคำนวณทุกสาขา",
  DOCUMENTS: "เอกสารครบทุกฉบับ",
  SWITCH_DOOR: "สวิตช์ประตูหน้า",
  PLAN: "ประตู ทางเดิน และเฟอร์นิเจอร์",
  ELECTRICAL: "งานไฟฟ้า",
  STRUCTURE: "งานโครงสร้าง",
  PIPES: "แนวท่อและการชน",
  PRICE: "ปริมาณและราคา",
  DRAWINGS: "แบบและโมเดลอาคาร",
  VIEWER: "ภาพ 3 มิติ",
  PROMOTION: "การเปลี่ยนแบบหลัก",
  INTERRUPTED:
    "การทำเอกสาร เพราะเซิร์ฟเวอร์หยุดกลางทาง กรุณากดคำนวณอีกครั้ง",
};

/** Name the gates of one status in Thai. An unknown code stays visible. */
export function gateNames(
  promotion: LayoutPromotion,
  status: LayoutPromotion["gates"][number]["status"],
): string[] {
  return promotion.gates
    .filter((gate) => gate.status === status)
    .map((gate) => GATE_NAMES[gate.code] ?? gate.code);
}
