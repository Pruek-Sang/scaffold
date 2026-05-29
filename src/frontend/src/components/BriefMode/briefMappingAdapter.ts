import type { RagCitation } from "../../services/scaffoldApi";
import type {
  BriefCitation,
  ConfidenceLevel,
  CorrectionProposal,
  ExtractedProperty,
  PropertyDiscipline,
  PropertyGroup,
  PropertyStatus,
} from "./types";

// ─── Data types ────────────────────────────────────────────────

export type MappingRecord = Record<string, unknown>;

export interface ParsedApiMessage {
  citations: BriefCitation[];
  corrections: CorrectionProposal[];
  followUpQuestions: string[];
  properties: ExtractedProperty[];
  unresolvedLabels: string[];
}

export interface FlatMappingEntry {
  key: string;
  path: string;
  pathParts: string[];
  value: unknown;
  descriptorConfidence?: number;
}

export interface BriefStats {
  bathroomCount: number;
  bedroomCount: number;
  budgetMillion: number;
  floorCount: number;
  landAreaSqw: number;
  orientation: string;
  parkingCount: number;
}

// ─── Guard helpers ─────────────────────────────────────────────

export function isRecord(value: unknown): value is MappingRecord {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

// ─── Key / Label helpers ───────────────────────────────────────

export function normalizeKey(key: string): string {
  const normalized = key.replace(/\./g, "_").toLowerCase();
  const aliases: Record<string, string> = {
    bathrooms: "bathroom_count",
    bedrooms: "bedroom_count",
    floors: "floor_count",
    land_area: "land_area_sqw",
    parking: "parking_count",
  };
  return aliases[normalized] ?? normalized;
}

export function labelForKey(key: string): string {
  const labels: Record<string, string> = {
    bathroom_count: "Bathrooms",
    bathrooms: "Bathrooms",
    bedroom_count: "Bedrooms",
    bedrooms: "Bedrooms",
    budget_million_thb: "Budget",
    floor_count: "Floors",
    floors: "Floors",
    front_orientation: "Front orientation",
    land_area_sqw: "Land area",
    north_direction: "North direction",
    occupant_count: "Occupants",
    parking_count: "Parking",
    plot_depth: "Plot depth",
    plot_width: "Plot width",
    road_orientation: "Road orientation",
    style_profile: "Style profile",
  };
  return labels[normalizeKey(key)] ?? humanKey(key);
}

export function humanKey(key: string): string {
  return key
    .replace(/\./g, "_")
    .replace(/_/g, " ")
    .replace(/\b\w/g, (character) => character.toUpperCase());
}

export function unitForKey(key: string): string {
  const units: Record<string, string> = {
    bathroom_count: "rooms",
    bedroom_count: "rooms",
    budget_million_thb: "M THB",
    floor_count: "floors",
    land_area_sqw: "sq.wah",
    occupant_count: "people",
    parking_count: "cars",
    plot_depth: "m",
    plot_width: "m",
  };
  return units[normalizeKey(key)] ?? "";
}

export function formatValue(key: string, value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "?";
  }
  const normalized = normalizeKey(key);
  if (normalized.includes("orientation") && typeof value === "string") {
    return value.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
  }
  if (typeof value === "number") {
    return Number.isInteger(value)
      ? String(value)
      : String(Number(value.toFixed(2)));
  }
  if (Array.isArray(value)) {
    return value.map((item) => String(item)).join(", ");
  }
  return String(value).replace(/_/g, " ");
}

// ─── Confidence helpers ────────────────────────────────────────

export function lookupConfidence(
  confidenceMap: Record<string, number>,
  pathParts: string[],
  key: string,
): number | null {
  const candidates = [pathParts.join("."), key, normalizeKey(key)];
  for (const candidate of candidates) {
    const value = confidenceMap[candidate];
    if (typeof value === "number") {
      return value;
    }
  }
  return null;
}

export function toConfidenceLevel(score: number): ConfidenceLevel {
  if (score >= 0.8) {
    return "high";
  }
  if (score >= 0.55) {
    return "medium";
  }
  return "low";
}

// ─── Status / Group / Discipline inference ─────────────────────

export function inferStatus(
  entry: FlatMappingEntry,
  confidenceScore: number,
  isUnresolved: boolean,
): PropertyStatus {
  if (isUnresolved || confidenceScore < 0.55 || entry.value === "?") {
    return "needs_data";
  }
  if (entry.pathParts.includes("defaults")) {
    return "inferred";
  }
  return "verified";
}

export function inferGroup(
  pathParts: string[],
  key: string,
  isUnresolved: boolean,
): PropertyGroup {
  if (isUnresolved) {
    return "unresolved";
  }
  const first = pathParts[0]?.toLowerCase();
  const normalized = normalizeKey(key);
  if (
    first === "program" ||
    /floor|bedroom|bathroom|occupant|parking/.test(normalized)
  ) {
    return "program";
  }
  if (
    first === "site" ||
    /land|plot|orientation|setback|road|north/.test(normalized)
  ) {
    return "site";
  }
  if (first === "catalog" || /style|profile|template|intent/.test(normalized)) {
    return "catalog";
  }
  if (
    first === "defaults" ||
    /default|assumption|head|septic|pump/.test(normalized)
  ) {
    return "defaults";
  }
  if (/budget|cost|price/.test(normalized)) {
    return "budget";
  }
  return "other";
}

export function inferDiscipline(key: string): PropertyDiscipline {
  const lower = key.toLowerCase();
  if (
    /electrical|elec|load|watt|breaker|wire|phase|solar|btu|air/.test(lower)
  ) {
    return "elec";
  }
  if (
    /sanitary|pipe|plumbing|drain|water|sewer|vent|bathroom|wc|septic|pump/.test(
      lower,
    )
  ) {
    return "sanitary";
  }
  if (
    /civil|foundation|structure|column|beam|slab|footing|steel|concrete|soil/.test(
      lower,
    )
  ) {
    return "civil";
  }
  if (/legal|zone|setback|far|permit|law|code/.test(lower)) {
    return "legal";
  }
  return "arch";
}

// ─── Mapping / flattening ──────────────────────────────────────

export function flattenMapping(
  value: unknown,
  pathParts: string[] = [],
): FlatMappingEntry[] {
  if (!isRecord(value)) {
    const key = pathParts[pathParts.length - 1] ?? "value";
    return [{ key, path: pathParts.join("."), pathParts, value }];
  }

  if ("value" in value) {
    const descriptorConfidence =
      typeof value.confidence === "number" ? value.confidence : undefined;
    const key = pathParts[pathParts.length - 1] ?? "value";
    return [
      {
        descriptorConfidence,
        key,
        path: pathParts.join("."),
        pathParts,
        value: value.value,
      },
    ];
  }

  return Object.entries(value).flatMap(([key, childValue]) => {
    if (key.startsWith("_")) {
      return [];
    }
    return flattenMapping(childValue, [...pathParts, key]);
  });
}

export function toExtractedProperty(
  entry: FlatMappingEntry,
  confidenceMap: Record<string, number>,
  unresolved: string[],
): ExtractedProperty {
  const id = normalizeKey(entry.key);
  const confidenceScore =
    entry.descriptorConfidence ??
    lookupConfidence(confidenceMap, entry.pathParts, entry.key) ??
    0.82;
  const isUnresolved = unresolved.some((field) => {
    const normalized = normalizeKey(field);
    return normalized === id || field === entry.path;
  });
  const status = inferStatus(entry, confidenceScore, isUnresolved);

  return {
    id,
    confidence: toConfidenceLevel(confidenceScore),
    confidenceScore,
    discipline: inferDiscipline(entry.path || entry.key),
    group: inferGroup(entry.pathParts, entry.key, isUnresolved),
    label: labelForKey(entry.key),
    rawPath: entry.path,
    source:
      status === "assumption"
        ? "Needs confirmation"
        : status === "needs_data"
          ? "Needs data"
          : status === "inferred"
            ? "Inferred from defaults"
            : status === "preliminary"
              ? "Preliminary estimate"
              : "Brief API",
    status,
    unit: unitForKey(entry.key),
    value: formatValue(entry.key, entry.value),
  };
}

export function extractCorrections(
  mapping: MappingRecord,
): CorrectionProposal[] {
  const value = mapping.corrections;
  if (!Array.isArray(value)) {
    return [];
  }

  return value.filter(isRecord).map((correction) => ({
    field: String(correction.field ?? "field"),
    newValue: String(correction.new ?? correction.value ?? ""),
    previousValue: String(correction.previous ?? ""),
  }));
}

// ─── Citation / response builders ──────────────────────────────

export function toBriefCitation(citation: RagCitation): BriefCitation {
  return {
    chunkId: citation.chunk_id,
    score: citation.score,
    sourcePath: citation.source_path,
    title: citation.title,
  };
}

export function buildFallbackResponse(properties: ExtractedProperty[]): string {
  if (properties.length === 0) {
    return "ยังไม่มี parameter ที่มั่นใจพอค่ะ ลองเพิ่มจำนวนชั้น ห้องนอน ห้องน้ำ ขนาดที่ดิน ทิศถนน และงบประมาณ";
  }
  return `อ่านค่า BIM ได้ ${properties.length} รายการค่ะ ตรวจแผง Parameters ด้านขวาได้เลย`;
}

// ─── Stats ─────────────────────────────────────────────────────

export function buildBriefStats(properties: ExtractedProperty[]): BriefStats {
  return {
    bathroomCount: findNumber(properties, ["bathroom_count", "bathrooms"]),
    bedroomCount: findNumber(properties, ["bedroom_count", "bedrooms"]),
    budgetMillion: findNumber(properties, ["budget_million_thb"]),
    floorCount: findNumber(properties, ["floor_count", "floors"]),
    landAreaSqw: findNumber(properties, ["land_area_sqw"]),
    orientation:
      findText(properties, ["front_orientation", "road_orientation"]) || "-",
    parkingCount: findNumber(properties, ["parking_count"]),
  };
}

export function findNumber(
  properties: ExtractedProperty[],
  ids: string[],
): number {
  const normalizedIds = ids.map(normalizeKey);
  const property = properties.find((item) => normalizedIds.includes(item.id));
  if (!property) {
    return 0;
  }
  const parsed = Number(property.value.replace(/[^\d.]/g, ""));
  return Number.isFinite(parsed) ? parsed : 0;
}

export function findText(
  properties: ExtractedProperty[],
  ids: string[],
): string {
  const normalizedIds = ids.map(normalizeKey);
  return (
    properties.find((item) => normalizedIds.includes(item.id))?.value ?? ""
  );
}
