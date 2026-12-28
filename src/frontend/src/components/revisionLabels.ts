import type { Change, ComparisonSection } from "./revisionComparison";

// Match complete machine IDs only. The full key still identifies the API row.
export function readableReference(value: string | null | undefined) {
  if (!value) return "—";
  return value.replace(
    /(?<![0-9a-f])(?:[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}|[0-9a-f]{64}|[0-9a-f]{40}|[0-9a-f]{32})(?![0-9a-f])/gi,
    (key) => key.slice(0, 8),
  );
}

export const revisionText = {
  history: "ประวัติและเทียบรุ่น",
  heading: "ประวัติรุ่นแบบ",
  current: "แบบหลัก",
  previous: "รุ่นก่อนหน้า",
  draft: "ผังร่าง",
  currentLink: "กลับไปแบบหลัก",
  select:
    "เลือกรุ่นฐาน A และรุ่นเทียบ B จากรายการเดียวกัน หรือเลือกข้ามหน้าได้",
  loading: "กำลังอ่านประวัติ…",
  error: "เปิดประวัติของโครงการนี้ไม่ได้ กรุณาตรวจสิทธิ์หรือลองอีกครั้ง",
  empty: "ยังไม่มีประวัติรุ่นแบบในหน้านี้",
  retry: "ลองอีกครั้ง",
  close: "ปิดประวัติ",
  page: "หน้า",
  prev: "หน้าก่อน",
  next: "หน้าถัดไป",
  canvas: "เปิดผัง",
  documents: "เปิดเอกสาร",
  compare: "เปรียบเทียบ",
  base: "รุ่นฐาน",
  target: "รุ่นเทียบ",
  choose: "เลือกรุ่น",
  back: "กลับไปเลือกรุ่น",
  notReady: "ยังไม่มีผลพร้อมเปิด",
  comparing: "กำลังตรวจรหัสรุ่นและโหลดข้อมูล…",
  cannotCompare:
    "เปิดคู่ที่เลือกไม่ได้ ตรวจว่าทั้งสองรุ่นอยู่ในโครงการนี้และมีสิทธิ์เปิด",
  missing: "ข้อมูลไม่พอสำหรับเปรียบเทียบ",
  incomplete: "ข้อมูลราคาไม่ครบ ตรวจที่มาและรายการค้างก่อนใช้ผล",
  changes: "ความต่าง",
  none: "ไม่พบความต่างในข้อมูลที่ตรวจได้",
  scope:
    "ตรวจตำแหน่ง ขนาดและพื้นที่ห้องจากผัง พร้อมรายการวัสดุและราคา แยกประมาณการออกจากยอดโครงการ",
  priceNote:
    "ผลต่างราคาแสดงเฉพาะรายการที่ยืนยันราคาทั้งสองรุ่น เทียบหน่วยได้ และใช้ฐาน VAT เดียวกัน เครื่องหมาย — หมายถึงไม่มีข้อมูลหรือเทียบไม่ได้",
  line: "รายการ",
  rate: "ต่อหน่วย",
  delta: "ส่วนต่าง",
  notCurrent:
    "รุ่นนี้ไม่ใช่แบบหลักแล้ว หรือยังตรวจไม่ได้ กรุณาเปิดแบบหลักก่อนสร้างหรือส่งออกเอกสาร",
  vatUnknown: "ฐาน VAT ยังไม่ยืนยัน",
  vat: {
    VAT_INCLUDED: "รวม VAT",
    VAT_INCLUDED_EQUIPMENT: "รวม VAT เฉพาะอุปกรณ์",
    VAT_INCLUDED_TURNKEY_EQUIPMENT: "รวม VAT เฉพาะชุดอุปกรณ์",
    VAT_EXCLUDED: "ไม่รวม VAT",
    ASSUMED_EXCLUDED: "สมมติว่าไม่รวม VAT",
    DIRECT_COST_BEFORE_FACTOR_F: "ต้นทุนตรงก่อน Factor F",
  } as Record<string, string>,
  readonly: "ดูรุ่นย้อนหลัง · อ่านอย่างเดียว",
  unavailable: "ยังไม่มีไฟล์ในรุ่นนี้",
  noMatch: "ไม่พบเอกสารตามตัวกรอง",
  exportError: "โหลดรายการไฟล์ของรุ่นนี้ไม่ได้",
  invalidRun: "เปิดผังรุ่นนี้ไม่ได้ โปรดตรวจสิทธิ์หรือเลือกรุ่นจากประวัติ",
  staleMain: "โหลดแบบหลักล่าสุดไม่ได้ จึงยังไม่แสดงผังที่อาจเป็นรุ่นเก่า",
  sections: {
    plan: "ผังห้อง",
    items: "วัสดุและราคา",
    scope: "ขอบเขตงาน",
    budget: "ประมาณการ",
  } satisfies Record<ComparisonSection, string>,
  types: {
    added: "เพิ่ม",
    removed: "ลบ",
    quantity: "ปริมาณ",
    spec: "สเปก",
    geometry: "ตำแหน่งหรือขนาด",
    status: "สถานะ",
    price: "ราคา",
    vat: "ฐาน VAT",
    review: "รอตรวจคู่",
  } satisfies Record<Change, string>,
} as const;
