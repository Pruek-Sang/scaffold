import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  CircleAlert,
  Send,
  ShieldCheck,
  SlidersHorizontal,
} from "lucide-react";
import type { FC } from "react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { fetchProjects, submitBriefTurn } from "../../services/scaffoldApi";
import type { BriefTurnResponse, RagCitation } from "../../services/scaffoldApi";
import { ChatBubble } from "./ChatBubble";
import { PropertyPanel } from "./PropertyPanel";
import type {
  BriefCitation,
  ChatMessage,
  ConfidenceLevel,
  CorrectionProposal,
  ExtractedProperty,
  PropertyDiscipline,
  PropertyGroup,
  PropertyStatus,
} from "./types";

let messageCounter = 0;

function nextMessageId(): string {
  messageCounter += 1;
  return `msg-${messageCounter}-${Date.now()}`;
}

const GOLDEN_PROMPT =
  "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. หันหน้าทิศเหนือ งบ 2.5 ล้าน อยู่ 4 คน จอดรถ 1 คัน";

const WELCOME_MESSAGE: ChatMessage = {
  id: "welcome",
  role: "assistant",
  content:
    "สวัสดีค่ะ อาร์ทีเซียจะช่วยแปลง brief บ้านให้เป็น BIM draft ที่ตรวจสอบได้ ลองพิมพ์ความต้องการ เช่น จำนวนชั้น ห้องนอน ห้องน้ำ ขนาดที่ดิน ทิศถนน งบประมาณ คนอยู่ และที่จอดรถ",
  timestamp: new Date(),
};

type MappingRecord = Record<string, unknown>;

interface ParsedApiMessage {
  citations: BriefCitation[];
  corrections: CorrectionProposal[];
  followUpQuestions: string[];
  properties: ExtractedProperty[];
  unresolvedLabels: string[];
}

interface FlatMappingEntry {
  key: string;
  path: string;
  pathParts: string[];
  value: unknown;
  descriptorConfidence?: number;
}

interface BriefChatProps {
  projectId?: string;
  className?: string;
}

export { BriefChat as default };

export const BriefChat: FC<BriefChatProps> = ({ projectId, className }) => {
  const queryClient = useQueryClient();
  const [internalProjectId, setInternalProjectId] = useState<string | null>(
    projectId ?? null,
  );
  const [messages, setMessages] = useState<ChatMessage[]>([WELCOME_MESSAGE]);
  const [inputValue, setInputValue] = useState("");
  const [propertiesById, setPropertiesById] = useState<
    Map<string, ExtractedProperty>
  >(new Map());
  const [latestUnresolvedLabels, setLatestUnresolvedLabels] = useState<
    string[]
  >([]);
  const [latestSpec, setLatestSpec] = useState<{
    generated: boolean;
    specId: string | null;
  }>({ generated: false, specId: null });
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const chatEndRef = useRef<HTMLDivElement>(null);
  const conversationIdRef = useRef<string | null>(null);

  const projectsQuery = useQuery({
    enabled: !projectId,
    queryFn: ({ signal }) => fetchProjects(signal),
    queryKey: ["projects", "brief-picker"],
  });

  useEffect(() => {
    if (projectId) {
      setInternalProjectId(projectId);
      return;
    }

    const firstProject = projectsQuery.data?.items?.[0];
    if (firstProject) {
      setInternalProjectId(firstProject.id);
    }
  }, [projectId, projectsQuery.data]);

  const activeProjectId = projectId ?? internalProjectId;

  const addErrorMessage = useCallback((errorText: string) => {
    setMessages((previous) => [
      ...previous,
      {
        id: nextMessageId(),
        role: "assistant",
        content: errorText,
        timestamp: new Date(),
      },
    ]);
  }, []);

  const turnMutation = useMutation({
    mutationFn: (content: string) =>
      submitBriefTurn(activeProjectId!, {
        conversation_id: conversationIdRef.current,
        input: {
          type: "text",
          content,
        },
      }),
    onSuccess: (data) => {
      if (data.conversation_id) {
        conversationIdRef.current = data.conversation_id;
      }

      const parsed = parseApiResponse(data);
      const assistantMessage: ChatMessage = {
        id: nextMessageId(),
        role: "assistant",
        citations: parsed.citations,
        content: data.response_text || buildFallbackResponse(parsed.properties),
        corrections: parsed.corrections,
        followUpQuestions: parsed.followUpQuestions,
        properties: parsed.properties,
        specGenerated: data.spec_generated === true,
        specId: data.spec_id ?? undefined,
        timestamp: new Date(),
      };

      setMessages((previous) => [...previous, assistantMessage]);
      setPropertiesById((previous) => {
        const next = new Map(previous);
        for (const property of parsed.properties) {
          next.set(property.id, property);
        }
        return next;
      });
      setLatestUnresolvedLabels(parsed.unresolvedLabels);
      setLatestSpec({
        generated: data.spec_generated === true,
        specId: data.spec_id,
      });
      queryClient.invalidateQueries({ queryKey: ["project"] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
    onError: () => {
      addErrorMessage(
        "ระบบ brief API ตอบกลับไม่สำเร็จค่ะ ค่าที่อ่านได้ก่อนหน้านี้ยังคงอยู่ ลองส่งอีกครั้งหรือเติมข้อมูลให้สั้นลง",
      );
    },
  });

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, turnMutation.isPending]);

  const properties = useMemo(
    () => Array.from(propertiesById.values()),
    [propertiesById],
  );
  const stats = useMemo(() => buildBriefStats(properties), [properties]);
  const isReadyForCanvas =
    stats.floorCount > 0 &&
    stats.bedroomCount > 0 &&
    stats.bathroomCount > 0 &&
    stats.landAreaSqw > 0;
  const canvasHref = activeProjectId
    ? `/projects/${activeProjectId}/canvas`
    : "/canvas";

  const handleSubmit = useCallback(() => {
    const trimmed = inputValue.trim();
    if (!trimmed || !activeProjectId || turnMutation.isPending) {
      return;
    }

    setMessages((previous) => [
      ...previous,
      {
        id: nextMessageId(),
        role: "user",
        content: trimmed,
        timestamp: new Date(),
      },
    ]);
    setInputValue("");
    turnMutation.mutate(trimmed);
  }, [activeProjectId, inputValue, turnMutation]);

  const handleInputChange = useCallback(
    (event: React.ChangeEvent<HTMLTextAreaElement>) => {
      setInputValue(event.target.value);
      event.target.style.height = "auto";
      event.target.style.height = `${Math.min(event.target.scrollHeight, 160)}px`;
    },
    [],
  );

  const handleKeyDown = useCallback(
    (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        handleSubmit();
      }
    },
    [handleSubmit],
  );

  const handleFollowUpClick = useCallback((question: string) => {
    setInputValue(question);
    inputRef.current?.focus();
  }, []);

  const markCorrectionHandled = useCallback(
    (correction: CorrectionProposal) => {
      setMessages((previous) =>
        previous.map((message) => {
          if (!message.corrections?.includes(correction)) {
            return message;
          }
          return {
            ...message,
            corrections: message.corrections.map((item) =>
              item === correction ? { ...item, handled: true } : item,
            ),
          };
        }),
      );
    },
    [],
  );

  const sendCorrection = useCallback(
    (correction: CorrectionProposal, accepted: boolean) => {
      if (turnMutation.isPending || !activeProjectId) {
        return;
      }

      const content = accepted
        ? `Confirm ${correction.field} = ${correction.newValue}`
        : `Keep ${correction.field} = ${correction.previousValue}`;
      markCorrectionHandled(correction);
      setMessages((previous) => [
        ...previous,
        {
          id: nextMessageId(),
          role: "user",
          content,
          timestamp: new Date(),
        },
      ]);
      turnMutation.mutate(content);
    },
    [activeProjectId, markCorrectionHandled, turnMutation],
  );

  const handleConfirmAll = useCallback(() => {
    if (!activeProjectId || turnMutation.isPending) {
      return;
    }
    const content = "Confirm all extracted BIM parameters";
    setMessages((previous) => [
      ...previous,
      {
        id: nextMessageId(),
        role: "user",
        content,
        timestamp: new Date(),
      },
    ]);
    turnMutation.mutate(content);
  }, [activeProjectId, turnMutation]);

  if (projectsQuery.isPending && !activeProjectId) {
    return <div className="panel data-state">Preparing project context...</div>;
  }

  if (!activeProjectId) {
    return (
      <section className="brief-intake-shell empty" aria-label="Brief mode empty state">
        <div className="brief-empty-state large">
          <CircleAlert aria-hidden="true" size={28} />
          <strong>No project is available for Brief Mode</strong>
          <p>Create or open a project first. The brief conversation must be scoped to one project so account data cannot mix.</p>
        </div>
      </section>
    );
  }

  return (
    <div className={className ? `brief-intake-shell ${className}` : "brief-intake-shell"} data-testid="brief-chat-shell">
      <section className="brief-chat-column" aria-label="Brief conversation">
        <div className="brief-chat-toolbar">
          <div>
            <p className="eyebrow">Brief conversation</p>
            <h2>Natural language to BIM draft</h2>
          </div>
          <button
            type="button"
            className="brief-seed-button"
            onClick={() => {
              setInputValue(GOLDEN_PROMPT);
              inputRef.current?.focus();
            }}
          >
            Use house test brief
          </button>
        </div>

        <div className="brief-chat-thread" role="log" aria-live="polite">
          {messages.map((message) => (
            <ChatBubble
              key={message.id}
              message={message}
              mutationsPending={turnMutation.isPending}
              onConfirmCorrection={(correction) =>
                sendCorrection(correction, true)
              }
              onFollowUpClick={handleFollowUpClick}
              onPropertyClick={() => undefined}
              onRejectCorrection={(correction) =>
                sendCorrection(correction, false)
              }
            />
          ))}

          {turnMutation.isPending ? (
            <div className="brief-message assistant pending" data-testid="brief-loading">
              <div className="brief-avatar" aria-hidden="true">SC</div>
              <div className="brief-message-body">
                <p>กำลัง map brief เข้ากับ catalog และ BIM parameters...</p>
                <span className="brief-typing-dots" aria-hidden="true">
                  <i />
                  <i />
                  <i />
                </span>
              </div>
            </div>
          ) : null}
          <div ref={chatEndRef} />
        </div>

        <form
          className="brief-composer"
          aria-label="Brief message composer"
          onSubmit={(event) => {
            event.preventDefault();
            handleSubmit();
          }}
        >
          <label className="sr-only" htmlFor="brief-input">
            Describe the house brief
          </label>
          <textarea
            id="brief-input"
            ref={inputRef}
            data-testid="brief-input"
            value={inputValue}
            rows={1}
            placeholder="พิมพ์ brief บ้าน เช่น บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว..."
            disabled={turnMutation.isPending}
            onChange={handleInputChange}
            onKeyDown={handleKeyDown}
          />
          <button
            type="submit"
            data-testid="brief-send-button"
            disabled={!inputValue.trim() || turnMutation.isPending}
            aria-label="Send brief"
          >
            <Send aria-hidden="true" size={18} />
          </button>
        </form>
      </section>

      <aside className="brief-preview-column" aria-label="Live BIM preview">
        <LiveStatsPanel
          stats={stats}
          latestSpec={latestSpec}
          unresolvedCount={latestUnresolvedLabels.length}
        />
        <MiniFloorPlan stats={stats} isPending={turnMutation.isPending} />
        <PropertyPanel
          properties={properties}
          unresolvedFields={latestUnresolvedLabels}
          specGenerated={latestSpec.generated}
          specId={latestSpec.specId}
          isReady={latestSpec.generated}
          onConfirmAll={handleConfirmAll}
        />
        <div className="brief-action-card" aria-label="Brief next actions">
          <a
            className={isReadyForCanvas ? "brief-primary-link" : "brief-primary-link disabled"}
            href={canvasHref}
            aria-disabled={!isReadyForCanvas}
            title={
              isReadyForCanvas
                ? "Open the current project canvas"
                : "Finish floors, bedrooms, bathrooms, and land area before opening Canvas"
            }
            onClick={(event) => {
              if (!isReadyForCanvas) {
                event.preventDefault();
              }
            }}
          >
            Open Canvas
            <ArrowRight aria-hidden="true" size={15} />
          </a>
          <button
            type="button"
            className="brief-secondary-action"
            onClick={() => inputRef.current?.focus()}
          >
            <SlidersHorizontal aria-hidden="true" size={15} />
            Adjust parameters
          </button>
          <button
            type="button"
            className="brief-secondary-action"
            disabled={!latestSpec.generated}
          >
            <ShieldCheck aria-hidden="true" size={15} />
            Send to engineer
          </button>
        </div>
      </aside>
    </div>
  );
};

function parseApiResponse(response: BriefTurnResponse): ParsedApiMessage {
  const unresolved = response.unresolved ?? [];
  const mapping = isRecord(response.mapping) ? response.mapping : {};
  const corrections = extractCorrections(mapping);
  const properties = flattenMapping(mapping)
    .filter((entry) => entry.key !== "corrections")
    .map((entry) => toExtractedProperty(entry, response.confidence, unresolved));
  const knownPropertyIds = new Set(properties.map((property) => property.id));

  for (const field of unresolved) {
    const normalized = normalizeKey(field);
    if (knownPropertyIds.has(normalized)) {
      continue;
    }
    properties.push({
      id: normalized,
      confidence: "low",
      confidenceScore: 0.25,
      discipline: inferDiscipline(field),
      group: "unresolved",
      label: humanKey(field),
      rawPath: field,
      source: "Required follow-up",
      status: "assumption",
      unit: "",
      value: "?",
    });
  }

  return {
    citations: response.citations.map(toBriefCitation),
    corrections,
    followUpQuestions: response.follow_up_questions ?? [],
    properties,
    unresolvedLabels: unresolved.map(humanKey),
  };
}

function flattenMapping(value: unknown, pathParts: string[] = []): FlatMappingEntry[] {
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

function toExtractedProperty(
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
    source: status === "assumption" ? "Needs confirmation" : "Brief API",
    status,
    unit: unitForKey(entry.key),
    value: formatValue(entry.key, entry.value),
  };
}

function extractCorrections(mapping: MappingRecord): CorrectionProposal[] {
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

function toBriefCitation(citation: RagCitation): BriefCitation {
  return {
    chunkId: citation.chunk_id,
    score: citation.score,
    sourcePath: citation.source_path,
    title: citation.title,
  };
}

function buildFallbackResponse(properties: ExtractedProperty[]): string {
  if (properties.length === 0) {
    return "ยังไม่มี parameter ที่มั่นใจพอค่ะ ลองเพิ่มจำนวนชั้น ห้องนอน ห้องน้ำ ขนาดที่ดิน ทิศถนน และงบประมาณ";
  }
  return `อ่านค่า BIM ได้ ${properties.length} รายการค่ะ ตรวจแผง Parameters ด้านขวาได้เลย`;
}

function isRecord(value: unknown): value is MappingRecord {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function normalizeKey(key: string): string {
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

function labelForKey(key: string): string {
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

function humanKey(key: string): string {
  return key
    .replace(/\./g, "_")
    .replace(/_/g, " ")
    .replace(/\b\w/g, (character) => character.toUpperCase());
}

function unitForKey(key: string): string {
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

function formatValue(key: string, value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "?";
  }
  const normalized = normalizeKey(key);
  if (normalized.includes("orientation") && typeof value === "string") {
    return value.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
  }
  if (typeof value === "number") {
    return Number.isInteger(value) ? String(value) : String(Number(value.toFixed(2)));
  }
  if (Array.isArray(value)) {
    return value.map((item) => String(item)).join(", ");
  }
  return String(value).replace(/_/g, " ");
}

function lookupConfidence(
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

function inferStatus(
  entry: FlatMappingEntry,
  confidenceScore: number,
  isUnresolved: boolean,
): PropertyStatus {
  if (isUnresolved || confidenceScore < 0.55 || entry.value === "?") {
    return "assumption";
  }
  if (entry.pathParts.includes("defaults")) {
    return "system_default";
  }
  return "user_provided";
}

function toConfidenceLevel(score: number): ConfidenceLevel {
  if (score >= 0.8) {
    return "high";
  }
  if (score >= 0.55) {
    return "medium";
  }
  return "low";
}

function inferGroup(
  pathParts: string[],
  key: string,
  isUnresolved: boolean,
): PropertyGroup {
  if (isUnresolved) {
    return "unresolved";
  }
  const first = pathParts[0]?.toLowerCase();
  const normalized = normalizeKey(key);
  if (first === "program" || /floor|bedroom|bathroom|occupant|parking/.test(normalized)) {
    return "program";
  }
  if (first === "site" || /land|plot|orientation|setback|road|north/.test(normalized)) {
    return "site";
  }
  if (first === "catalog" || /style|profile|template|intent/.test(normalized)) {
    return "catalog";
  }
  if (first === "defaults" || /default|assumption|head|septic|pump/.test(normalized)) {
    return "defaults";
  }
  if (/budget|cost|price/.test(normalized)) {
    return "budget";
  }
  return "other";
}

function inferDiscipline(key: string): PropertyDiscipline {
  const lower = key.toLowerCase();
  if (/electrical|elec|load|watt|breaker|wire|phase|solar|btu|air/.test(lower)) {
    return "elec";
  }
  if (/sanitary|pipe|plumbing|drain|water|sewer|vent|bathroom|wc|septic|pump/.test(lower)) {
    return "sanitary";
  }
  if (/civil|foundation|structure|column|beam|slab|footing|steel|concrete|soil/.test(lower)) {
    return "civil";
  }
  if (/legal|zone|setback|far|permit|law|code/.test(lower)) {
    return "legal";
  }
  return "arch";
}

interface BriefStats {
  bathroomCount: number;
  bedroomCount: number;
  budgetMillion: number;
  floorCount: number;
  landAreaSqw: number;
  orientation: string;
  parkingCount: number;
}

function buildBriefStats(properties: ExtractedProperty[]): BriefStats {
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

function findNumber(properties: ExtractedProperty[], ids: string[]): number {
  const normalizedIds = ids.map(normalizeKey);
  const property = properties.find((item) => normalizedIds.includes(item.id));
  if (!property) {
    return 0;
  }
  const parsed = Number(property.value.replace(/[^\d.]/g, ""));
  return Number.isFinite(parsed) ? parsed : 0;
}

function findText(properties: ExtractedProperty[], ids: string[]): string {
  const normalizedIds = ids.map(normalizeKey);
  return properties.find((item) => normalizedIds.includes(item.id))?.value ?? "";
}

function LiveStatsPanel({
  latestSpec,
  stats,
  unresolvedCount,
}: {
  latestSpec: { generated: boolean; specId: string | null };
  stats: BriefStats;
  unresolvedCount: number;
}) {
  return (
    <section className="brief-live-stats" aria-label="Live model summary">
      <div className="brief-panel-heading">
        <div>
          <p className="eyebrow">Live preview</p>
          <h2>Initial BIM snapshot</h2>
        </div>
        <span className={latestSpec.generated ? "brief-live-dot ready" : "brief-live-dot"}>
          {latestSpec.generated ? "spec ready" : "drafting"}
        </span>
      </div>
      <dl>
        <div>
          <dt>Floors</dt>
          <dd>{stats.floorCount || "-"}</dd>
        </div>
        <div>
          <dt>Bedrooms</dt>
          <dd>{stats.bedroomCount || "-"}</dd>
        </div>
        <div>
          <dt>Bathrooms</dt>
          <dd>{stats.bathroomCount || "-"}</dd>
        </div>
        <div>
          <dt>Land</dt>
          <dd>{stats.landAreaSqw ? `${stats.landAreaSqw} sq.wah` : "-"}</dd>
        </div>
        <div>
          <dt>Budget</dt>
          <dd>{stats.budgetMillion ? `${stats.budgetMillion}M THB` : "-"}</dd>
        </div>
        <div>
          <dt>Missing</dt>
          <dd>{unresolvedCount}</dd>
        </div>
      </dl>
    </section>
  );
}

function MiniFloorPlan({
  isPending,
  stats,
}: {
  isPending: boolean;
  stats: BriefStats;
}) {
  const floorCount = Math.max(1, Math.min(3, Math.round(stats.floorCount || 1)));
  const floors = Array.from({ length: floorCount }, (_, index) => index + 1);

  return (
    <section className="brief-mini-plan-card" aria-label="Mini floor plan">
      <div className="brief-panel-heading">
        <div>
          <p className="eyebrow">Mini plan</p>
          <h2>{stats.orientation !== "-" ? `Facing ${stats.orientation}` : "Waiting for orientation"}</h2>
        </div>
        {isPending ? <span className="brief-live-dot">rebuilding</span> : null}
      </div>
      <div className="brief-mini-plan">
        {floors.map((floor) => (
          <div className="brief-floor-plate" key={floor}>
            <span className="brief-floor-label">F{floor}</span>
            <div className="brief-plan-grid" aria-hidden="true" />
            <span className="brief-room living">Living</span>
            <span className="brief-room sleep">Bed {floor}</span>
            <span className="brief-room wet">Bath</span>
            {floor === 1 && stats.parkingCount > 0 ? (
              <span className="brief-room parking">Parking</span>
            ) : null}
            <span className="brief-stair">ST</span>
          </div>
        ))}
      </div>
    </section>
  );
}
