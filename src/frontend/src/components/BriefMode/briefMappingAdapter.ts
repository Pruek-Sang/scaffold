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
  parkingCount: number | null;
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
    residential_brief_profile: "รูปแบบบ้านพักอาศัย",
    electrical_phases: "จำนวนเฟสไฟฟ้า",
    panel_profile: "ตู้ไฟอ้างอิง",
    has_ev: "จุดชาร์จรถไฟฟ้า",
    ac_target_rooms: "ห้องที่ติดแอร์",
    intent: "การติดตั้งโซลาร์",
    bathroom_count: "ห้องน้ำ (Bathrooms)",
    bathrooms: "ห้องน้ำ (Bathrooms)",
    bedroom_count: "ห้องนอน (Bedrooms)",
    bedrooms: "ห้องนอน (Bedrooms)",
    budget_million_thb: "งบประมาณ (Budget)",
    floor_count: "จำนวนชั้น (Floors)",
    floors: "จำนวนชั้น (Floors)",
    floor_thickness: "ความหนาพื้น (Floor thickness)",
    front_orientation: "ทิศหน้าบ้าน (Front orientation)",
    land_area_sqw: "ขนาดที่ดิน (Land area)",
    north_direction: "ทิศเหนือของผัง (North direction)",
    occupant_count: "ผู้อยู่อาศัย (Occupants)",
    parking_count: "ที่จอดรถ (Parking)",
    plot_depth: "ความลึกที่ดิน (Plot depth)",
    plot_depth_m: "ความลึกที่ดิน (Plot depth)",
    plot_width: "ความกว้างที่ดิน (Plot width)",
    plot_width_m: "ความกว้างที่ดิน (Plot width)",
    road_orientation: "ทิศถนนหน้าบ้าน (Road orientation)",
    roof_material: "วัสดุมุงหลังคา (Roof material)",
    roof_slope: "ความลาดชันหลังคา (Roof slope)",
    roof_style: "สไตล์หลังคา (Roof style)",
    roof_type: "ทรงหลังคา (Roof type)",
    parapet: "ผนังซ่อนหลังคา (Parapet)",
    parking_placement: "ตำแหน่งที่จอดรถ (Parking placement)",
    carport_ceiling_mode: "ฝ้าเพดานโรงจอดรถ (Carport ceiling)",
    carport_roof_style: "หลังคาโรงจอดรถ (Carport roof)",
    ac_rooms: "ห้องติดแอร์ (AC rooms)",
    stair_placement: "ตำแหน่งบันได (Stair placement)",
    stair_side: "ฝั่งบันได (Stair side)",
    site_boundary_vertices: "ขอบเขตที่ดิน (Site boundary)",
    soil_bearing_kpa: "กำลังแบกทานดิน (Soil bearing)",
    style_profile: "สไตล์บ้าน (Style profile)",
    vehicle_access_side: "ด้านทางรถเข้า (Vehicle access)",
    wall_layers: "โครงสร้างผนัง (Wall layers)",
    wall_thickness: "ความหนาผนัง (Wall thickness)",
  };
  const tail = key.includes(".") ? key.slice(key.lastIndexOf(".") + 1) : key;
  return (
    labels[normalizeKey(key)] ?? labels[normalizeKey(tail)] ?? humanKey(tail)
  );
}

export function humanKey(key: string): string {
  return key
    .replace(/\./g, "_")
    .replace(/_/g, " ")
    .replace(/\b\w/g, (character) => character.toUpperCase());
}

// Engineer review must preserve precision and distinguish equal field names in different systems.
export function engineerReviewText(item: MappingRecord) {
  const key = String(item.key ?? "");
  const parts = key.split(".");
  const field = parts.pop() ?? "";
  const labels: Record<string, string> = {
    ac: "Air conditioning",
    pv: "Solar PV",
    regional: "ค่ากลางรายภาค",
    region: "ภูมิภาค",
    material_factor: "ตัวคูณค่าวัสดุ",
    labor_factor: "ตัวคูณค่าแรง",
    foundation_mode: "ประเภทฐานรากร่าง",
    regional_bearing_kpa: "ค่าดินสมมติสำหรับร่าง",
    run_electrical: "ระบบไฟฟ้าในแบบร่าง",
    phases: "จำนวนเฟสที่ระบุ",
    voltage_ln: "แรงดันระหว่างสายเฟสกับนิวทรัล",
    voltage_ll: "แรงดันระหว่างสายเฟส",
    power_factor: "ตัวประกอบกำลัง",
    branch_conductor_count_1ph: "ตัวนำวงจรย่อย 1 เฟส",
    branch_conductor_count_3ph: "ตัวนำวงจรย่อย 3 เฟส",
    hvac: "HVAC",
    rebar: "Reinforcement",
    steel_ratio_min: "Minimum steel ratio",
    steel_ratio_max: "Maximum steel ratio",
    grade_default: "Default grade",
    type_default: "Default type",
    soil: "Soil",
    load_calc: "Load calculation",
    dod_max: "Maximum depth of discharge",
    btu_per_sqm_min: "Minimum BTU per square metre",
    btu_per_sqm_max: "Maximum BTU per square metre",
  };
  const captions: Record<string, string> = {
    system_default: "ค่าเริ่มต้นของระบบ",
    standard_profile: "ค่าจากโปรไฟล์มาตรฐาน",
    regional_preliminary: "ค่ากลางรายภาคสำหรับร่าง",
    run_input: "ข้อมูลที่ใช้คำนวณรอบนี้",
    user: "ผู้ใช้ระบุ",
    engineer: "วิศวกรระบุ",
    engineer_only: "สำหรับวิศวกรตรวจ",
    calculation: "ค่าคำนวณ",
    inferred: "ค่าอนุมาน",
    preliminary: "เบื้องต้น",
    missing: "ยังไม่มีข้อมูล",
  };
  const label = [
    ...parts.map((part) => labels[part] ?? humanKey(part)),
    labels[field] ?? labelForKey(field),
  ].join(" · ");
  const raw = item.value;
  const value =
    typeof raw === "number" && Number.isFinite(raw)
      ? String(raw)
      : typeof raw === "boolean"
        ? raw
          ? "ใช่"
          : "ไม่ใช่"
        : raw == null || raw === "" || typeof raw === "number"
          ? "ยังไม่มีข้อมูล"
          : formatValue(key, raw);
  const unit = item.unit && item.unit !== "text" ? String(item.unit) : "";
  const caption = (text: unknown) =>
    text ? (captions[String(text)] ?? humanKey(String(text))) : "";
  const note = [
    caption(item.source),
    item.standard,
    item.source_article,
    caption(item.status),
  ]
    .filter(Boolean)
    .join(" · ");
  return { label, value, unit, note };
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

const DIRECTION_LABELS: Record<string, string> = {
  north: "ทิศเหนือ (North)",
  south: "ทิศใต้ (South)",
  east: "ทิศตะวันออก (East)",
  west: "ทิศตะวันตก (West)",
  northeast: "ทิศตะวันออกเฉียงเหนือ",
  northwest: "ทิศตะวันตกเฉียงเหนือ",
  southeast: "ทิศตะวันออกเฉียงใต้",
  southwest: "ทิศตะวันตกเฉียงใต้",
};

function formatObjectItem(item: unknown): string {
  if (item === null || item === undefined) {
    return "";
  }
  if (typeof item !== "object") {
    return String(item).replace(/_/g, " ");
  }
  const rec = item as Record<string, unknown>;
  if (typeof rec.x === "number" && typeof rec.y === "number") {
    return `(${Number(rec.x.toFixed(2))}, ${Number(rec.y.toFixed(2))})`;
  }
  if (typeof rec.material === "string" || typeof rec.name === "string") {
    const base = String(rec.name ?? rec.material).replace(/_/g, " ");
    const thick =
      typeof rec.thickness_mm === "number"
        ? ` ${rec.thickness_mm} มม.`
        : typeof rec.thickness_m === "number"
          ? ` ${Math.round(rec.thickness_m * 1000)} มม.`
          : "";
    return `${base}${thick}`.trim();
  }
  if ("value" in rec) {
    return formatObjectItem(rec.value);
  }
  const parts = Object.entries(rec)
    .filter(
      ([k, v]) =>
        !k.startsWith("_") &&
        v !== null &&
        v !== undefined &&
        typeof v !== "object",
    )
    .slice(0, 3)
    .map(([k, v]) => `${humanKey(k)}: ${String(v).replace(/_/g, " ")}`);
  return parts.join(" · ") || "กำหนดแล้ว";
}

export function formatValue(key: string, value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "?";
  }
  const normalized = normalizeKey(key);
  const leaf = key.split(".").at(-1);
  if (leaf === "residential_brief_profile" && value === "residential_brief_v1")
    return "มาตรฐานบ้านพักอาศัย";
  if (leaf === "electrical_phases" && (value === 1 || value === 3))
    return `${value} เฟส`;
  if (leaf === "has_ev" && typeof value === "boolean")
    return value ? "ติดตั้ง" : "ไม่ติดตั้ง";
  if (
    leaf === "panel_profile" ||
    leaf === "foundation_mode" ||
    leaf === "intent"
  ) {
    const labels: Record<string, string> = {
      thai_standard_plugon: "1 เฟส Plug-on",
      full_rcbo_din_rail: "1 เฟส DIN-Rail",
      three_phase_load_center: "3 เฟส Load Center",
      muji_din_36_v1: "1 เฟส DIN 36 โมดูล ตามแบบบ้าน",
      hip_3p40_72m_v1: "3 เฟส DIN 72 โมดูล ตามแบบบ้าน",
      isolated: "ฐานแผ่",
      pile_cap: "ฐานเสาเข็ม",
      ready: "เตรียมรองรับ",
      installed: "ติดตั้ง",
      none: "ไม่ติดตั้ง",
    };
    if (typeof value === "string" && Object.hasOwn(labels, value))
      return labels[value]!;
  }
  if (leaf === "ac_target_rooms" && Array.isArray(value)) {
    const rooms: Record<string, string> = {
      bedroom: "ห้องนอน",
      living_room: "ห้องรับแขก",
      dining_room: "ห้องอาหาร",
    };
    return value.length
      ? value
          .map((room) => rooms[String(room)] ?? humanKey(String(room)))
          .join(", ")
      : "ไม่ติดแอร์";
  }
  if (
    (normalized.includes("orientation") ||
      normalized.includes("direction") ||
      normalized.includes("access_side")) &&
    typeof value === "string"
  ) {
    const lower = value.trim().toLowerCase();
    return (
      DIRECTION_LABELS[lower] ??
      value.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())
    );
  }
  if (typeof value === "number") {
    return Number.isInteger(value)
      ? String(value)
      : String(Number(value.toFixed(2)));
  }
  if (Array.isArray(value)) {
    if (value.length === 0) {
      return "-";
    }
    const points = value.filter(
      (item): item is { x: number; y: number } =>
        isRecord(item) &&
        typeof item.x === "number" &&
        typeof item.y === "number",
    );
    if (points.length === value.length && points.length >= 3) {
      const xs = points.map((p) => p.x);
      const ys = points.map((p) => p.y);
      const w = Math.max(...xs) - Math.min(...xs);
      const d = Math.max(...ys) - Math.min(...ys);
      return `รูปหลายเหลี่ยม ${points.length} มุม (${w.toFixed(1)} × ${d.toFixed(1)} ม.)`;
    }
    return value
      .map((item) => formatObjectItem(item))
      .filter(Boolean)
      .join(", ");
  }
  if (isRecord(value)) {
    return formatObjectItem(value);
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
  // Zero is a valid choice for parking. A missing answer is distinct.
  const parking = properties.find((item) => item.id === "parking_count");
  return {
    bathroomCount: findNumber(properties, ["bathroom_count", "bathrooms"]),
    bedroomCount: findNumber(properties, ["bedroom_count", "bedrooms"]),
    budgetMillion: findNumber(properties, ["budget_million_thb"]),
    floorCount: findNumber(properties, ["floor_count", "floors"]),
    landAreaSqw: findNumber(properties, ["land_area_sqw"]),
    orientation:
      findText(properties, ["front_orientation", "road_orientation"]) || "-",
    parkingCount:
      parking && /^\d+$/.test(parking.value.trim())
        ? Number(parking.value)
        : null,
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
