export type PropertyDiscipline =
  | "arch"
  | "elec"
  | "sanitary"
  | "civil"
  | "legal";

export type ConfidenceLevel = "high" | "medium" | "low";

export type PropertyStatus =
  | "system_default"
  | "user_provided"
  | "engineer_override"
  | "assumption";

export interface ExtractedProperty {
  id: string;
  label: string;
  value: string;
  unit: string;
  discipline: PropertyDiscipline;
  confidence: ConfidenceLevel;
  status: PropertyStatus;
  source?: string;
  standardRef?: string;
}

export interface BriefTurnRequest {
  project_id: string;
  content: string;
  input_type?: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: Date;
  properties?: ExtractedProperty[];
  followUpQuestions?: string[];
  corrections?: CorrectionProposal[];
  specGenerated?: boolean;
  specId?: string;
}

export interface CorrectionProposal {
  field: string;
  previousValue: string;
  newValue: string;
  confirmLabel?: string;
  rejectLabel?: string;
  handled?: boolean;
}

export const DISCIPLINE_COLORS: Record<PropertyDiscipline, string> = {
  arch: "bg-blue-500/15 text-blue-300 border-blue-500/30",
  elec: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  sanitary: "bg-cyan-500/15 text-cyan-300 border-cyan-500/30",
  civil: "bg-stone-500/15 text-stone-300 border-stone-500/30",
  legal: "bg-purple-500/15 text-purple-300 border-purple-500/30",
};

export const DISCIPLINE_ICON_LABELS: Record<PropertyDiscipline, string> = {
  arch: "ARC",
  elec: "ELC",
  sanitary: "SAN",
  civil: "CIV",
  legal: "LGL",
};

export const DISCIPLINE_LABELS: Record<PropertyDiscipline, string> = {
  arch: "สถาปัตยกรรม",
  elec: "ไฟฟ้า",
  sanitary: "สุขาภิบาล",
  civil: "โครงสร้าง",
  legal: "กฎหมาย",
};

export const PROPERTY_STATUS_LABELS: Record<PropertyStatus, string> = {
  system_default: "ค่าเริ่มต้น",
  user_provided: "จากผู้ใช้",
  engineer_override: "วิศวกรแก้ไข",
  assumption: "อนุมาน",
};
