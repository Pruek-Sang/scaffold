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
  | "assumption"
  | "needs_data"
  | "inferred"
  | "preliminary"
  | "verified";

export type PropertyGroup =
  | "program"
  | "site"
  | "budget"
  | "catalog"
  | "defaults"
  | "unresolved"
  | "other";

export interface ExtractedProperty {
  id: string;
  label: string;
  value: string;
  unit: string;
  discipline: PropertyDiscipline;
  group: PropertyGroup;
  confidence: ConfidenceLevel;
  confidenceScore: number;
  status: PropertyStatus;
  rawPath: string;
  source?: string;
  standardRef?: string;
}

export interface BriefCitation {
  chunkId: string;
  score: number;
  sourcePath: string;
  title: string;
}

export interface BriefTurnRequest {
  project_id: string;
  content: string;
  input_type?: string;
}

// A declared rectangular site region, not an invented room or column.
export interface SiteAccessPlan {
  widthM: number;
  depthM: number;
  selectedSide: "left" | "right" | null;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: Date;
  properties?: ExtractedProperty[];
  followUpQuestions?: string[];
  followUpChoices?: Record<string, string[]>;
  siteAccessPlan?: SiteAccessPlan;
  corrections?: CorrectionProposal[];
  citations?: BriefCitation[];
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

export const DISCIPLINE_ICON_LABELS: Record<PropertyDiscipline, string> = {
  arch: "ARC",
  elec: "ELC",
  sanitary: "SAN",
  civil: "CIV",
  legal: "LGL",
};

export const DISCIPLINE_LABELS: Record<PropertyDiscipline, string> = {
  arch: "Architecture",
  elec: "Electrical",
  sanitary: "Sanitary",
  civil: "Civil",
  legal: "Legal",
};

export const PROPERTY_STATUS_LABELS: Record<PropertyStatus, string> = {
  system_default: "Default",
  user_provided: "Confirmed",
  engineer_override: "Engineer",
  assumption: "Needs check",
  needs_data: "Missing",
  inferred: "Inferred",
  preliminary: "Preliminary",
  verified: "Verified",
};

export const PROPERTY_GROUP_LABELS: Record<PropertyGroup, string> = {
  program: "Program",
  site: "Site",
  budget: "Budget",
  catalog: "Catalog",
  defaults: "Engineer defaults",
  unresolved: "Missing inputs",
  other: "Other",
};
