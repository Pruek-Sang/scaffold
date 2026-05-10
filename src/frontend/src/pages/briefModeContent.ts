import type {
  BriefAnswerStat,
  BriefAutoCreatedItem,
  BriefChatMessage,
  BriefFooterStat,
  FloorPlan,
  ShellNavItem,
} from "./briefModeTypes";

export const shellNavItems: ShellNavItem[] = [
  { label: "Brief", shortLabel: "B", active: true },
  { label: "Canvas 2D", shortLabel: "2D" },
  { label: "Canvas 3D", shortLabel: "3D" },
  { label: "Schedule", shortLabel: "S" },
  { label: "Validation", shortLabel: "V" },
  { label: "Documents", shortLabel: "D" },
];

export const autoCreatedItems: BriefAutoCreatedItem[] = [
  "Building · 2 floors · ~140 m²",
  "3 bedrooms (1 master + 2 standard)",
  "2 bathrooms (1ต่อชั้น)",
  "Heavy kitchen + dining + living",
  "Stair core (กลางอาคาร)",
  "Roof reserved for solar 5 kWp",
];

export const limitedQuestions = [
  "ที่ดินกี่ตารางวา?",
  "ผู้อยู่อาศัยกี่คน?",
  "ทิศหน้าบ้าน?",
];

export const answerStats: BriefAnswerStat[] = [
  { label: "Built area", value: "142", unit: "m²" },
  { label: "Budget est.", value: "2.3-2.7M", unit: "฿" },
  { label: "Setback OK", value: "pass", unit: "✓" },
  { label: "Solar yield", value: "~6,800", unit: "kWh/yr" },
];

export const briefMessages: BriefChatMessage[] = [
  {
    id: "user-initial-brief",
    author: "user",
    avatar: "U",
    text: "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ครัวหนัก งบ 2.5 ล้าน อยากมี solar ในอนาคต",
  },
  {
    id: "omnia-initial-model",
    author: "bot",
    avatar: "S",
    text: "รับทราบเจ้าค่ะ Omnia สร้าง Initial Model ให้แล้ว — กำลังใช้ค่ามาตรฐานบ้านไทย 47 ค่า",
    includesAutoModel: true,
  },
  {
    id: "user-answers",
    author: "user",
    avatar: "U",
    text: "60 ตารางวา · 4 คน · ทิศใต้",
  },
  {
    id: "omnia-lod-update",
    author: "bot",
    avatar: "S",
    text: "เรียบร้อยเจ้าค่ะ Model อัปเดตแล้ว → เลื่อนเป็น LOD 100 → LOD 200",
    includesStats: true,
  },
];

export const floorPlans: FloorPlan[] = [
  {
    id: "floor-2",
    title: "Floor 2 · auto-generated",
    rooms: [
      {
        id: "master",
        label: "Master",
        meta: "16 m²",
        x: 7,
        y: 9,
        width: 42,
        height: 38,
        tone: "sleep",
      },
      {
        id: "bedroom-3",
        label: "Bedroom 3",
        x: 52,
        y: 9,
        width: 41,
        height: 36,
        tone: "sleep",
      },
      {
        id: "bedroom-2",
        label: "Bedroom 2",
        x: 7,
        y: 51,
        width: 46,
        height: 40,
        tone: "sleep",
      },
      {
        id: "bath-2",
        label: "Bath",
        x: 57,
        y: 54,
        width: 36,
        height: 37,
        tone: "wet",
      },
    ],
  },
  {
    id: "floor-1",
    title: "Floor 1 · auto-generated",
    rooms: [
      {
        id: "living",
        label: "Living",
        x: 7,
        y: 9,
        width: 43,
        height: 82,
        tone: "living",
      },
      {
        id: "kitchen",
        label: "Kitchen heavy",
        x: 54,
        y: 9,
        width: 39,
        height: 36,
        tone: "wet",
      },
      {
        id: "bath-1",
        label: "Bath",
        x: 54,
        y: 49,
        width: 20,
        height: 42,
        tone: "wet",
      },
      {
        id: "dining",
        label: "Dining",
        x: 77,
        y: 49,
        width: 16,
        height: 42,
        tone: "living",
      },
    ],
  },
];

export const footerStats: BriefFooterStat[] = [
  { label: "Objects", value: "82" },
  { label: "Auto-defaults", value: "47" },
  { label: "Open questions", value: "0" },
  { label: "LOD", value: "200", emphasis: true },
];
