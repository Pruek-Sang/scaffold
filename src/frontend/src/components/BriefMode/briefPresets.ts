export const exampleHouseBrief =
  "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. หันหน้าทิศเหนือ งบ 2.5 ล้าน อยู่ 4 คน จอดรถ 1 คัน";

export const briefPresetGroups = [
  {
    label: "หลังคา",
    options: [
      { label: "ปั้นหยา", text: "หลังคาปั้นหยา" },
      { label: "เพิงหมาแหงน", text: "หลังคาเพิงหมาแหงน" },
      { label: "จั่ว", text: "หลังคาทรงจั่ว" },
      { label: "โมเดิร์นซ่อนหลังคา", text: "หลังคาโมเดิร์นซ่อนหลังคา" },
    ],
  },
  {
    label: "ที่จอดรถ",
    options: [
      { label: "โรงรถเปิดข้าง", text: "ที่จอดรถนอกตัวบ้านเปิดข้าง" },
      { label: "จอดใต้ชั้น 2", text: "ที่จอดรถใต้ชั้น 2" },
    ],
  },
  {
    label: "ห้องน้ำเมื่อมองจากหน้าบ้าน",
    options: [
      { label: "ห้องน้ำฝั่งซ้าย", text: "ห้องน้ำฝั่งซ้าย" },
      { label: "ห้องน้ำฝั่งขวา", text: "ห้องน้ำฝั่งขวา" },
    ],
  },
  {
    label: "ถังบำบัดเมื่อมองจากหน้าบ้าน",
    options: [
      { label: "ถังบำบัดฝั่งซ้าย", text: "ถังบำบัดฝั่งซ้าย" },
      { label: "ถังบำบัดฝั่งขวา", text: "ถังบำบัดฝั่งขวา" },
    ],
  },
  {
    label: "ครัว",
    options: [
      { label: "ครัวไทยปิด", text: "ปิดครัวไทย" },
      { label: "ครัวเปิด", text: "ครัวเปิดโล่ง" },
    ],
  },
  {
    label: "บันไดเมื่อมองจากหน้าบ้าน",
    options: [
      { label: "บันไดฝั่งซ้าย", text: "บันไดฝั่งซ้าย" },
      { label: "บันไดฝั่งขวา", text: "บันไดฝั่งขวา" },
    ],
  },
  {
    label: "เครื่องปรับอากาศ",
    options: [
      { label: "ไม่ติดแอร์", text: "ไม่ติดแอร์" },
      { label: "เฉพาะห้องนอน", text: "ติดแอร์เฉพาะห้องนอน" },
      { label: "เพิ่มห้องรับแขก", text: "ติดแอร์ห้องนอนและห้องรับแขก" },
    ],
  },
  {
    label: "โซลาร์",
    options: [
      { label: "ไม่ติดโซลาร์", text: "ไม่ติดโซลาร์" },
      { label: "เตรียมรองรับโซลาร์", text: "เตรียมรองรับโซลาร์" },
      { label: "ติดตั้งโซลาร์", text: "ติดตั้งโซลาร์" },
    ],
  },
  {
    label: "จุดชาร์จรถไฟฟ้า",
    options: [
      { label: "ไม่ติดที่ชาร์จ", text: "ไม่ติดที่ชาร์จรถไฟฟ้า" },
      { label: "ติดตั้งที่ชาร์จ", text: "ติดตั้งที่ชาร์จรถไฟฟ้า" },
    ],
  },
  {
    label: "ระบบไฟ",
    options: [
      { label: "1 เฟส Plug-on", text: "ไฟฟ้า 1 เฟส ตู้ปลั๊กออน" },
      { label: "1 เฟส DIN-Rail", text: "ไฟฟ้า 1 เฟส ตู้ DIN-Rail" },
      { label: "3 เฟส", text: "ไฟฟ้า 3 เฟส" },
    ],
  },
] as const;

export type BriefPresetGroup = (typeof briefPresetGroups)[number];

// Only complete preset lines belong to a choice group. Keep the rest of the user's draft.
export function toggleBriefPreset(
  draft: string,
  group: BriefPresetGroup,
  text: string,
): string {
  const lines = draft.split("\n");
  const rest = lines
    .filter((line) => group.options.every((option) => option.text !== line))
    .join("\n")
    .trimEnd();
  if (lines.includes(text)) return rest;
  return rest ? `${rest}\n${text}` : text;
}
