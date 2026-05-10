export interface ShellNavItem {
  label: string;
  shortLabel: string;
  active?: boolean;
}

export type BriefAutoCreatedItem = string;

export interface BriefAnswerStat {
  label: string;
  value: string;
  unit: string;
}

export type BriefAuthor = "user" | "bot";

export interface BriefChatMessage {
  id: string;
  author: BriefAuthor;
  avatar: string;
  text: string;
  includesAutoModel?: boolean;
  includesStats?: boolean;
}

export type RoomTone = "sleep" | "wet" | "living";

export interface FloorRoom {
  id: string;
  label: string;
  meta?: string;
  x: number;
  y: number;
  width: number;
  height: number;
  tone: RoomTone;
}

export interface FloorPlan {
  id: string;
  title: string;
  rooms: FloorRoom[];
}

export interface BriefFooterStat {
  label: string;
  value: string;
  emphasis?: boolean;
}
