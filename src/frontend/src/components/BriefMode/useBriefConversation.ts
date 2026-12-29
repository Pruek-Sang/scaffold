import { selectedReference } from "../HouseGallery/draft";
import { useAuthStore } from "../../stores/authStore";
import {
  briefRunKey,
  runExportsKey,
  scheduleKey,
} from "../../services/projectQueryKeys";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import {
  ApiError,
  draftRegions,
  createDesignRun,
  reviseSpec,
  submitBriefTurn,
  previewBrief,
} from "../../services/scaffoldApi";
import type {
  BriefTurnResponse,
  CardEdits,
  PilotLayoutRequest,
  CardPreview,
  DraftRegion,
  ProjectSpecRead,
} from "../../services/scaffoldApi";
import type { ChatMessage, ExtractedProperty, PropertyStatus } from "./types";
import {
  buildBriefStats,
  buildFallbackResponse,
  extractCorrections,
  flattenMapping,
  toExtractedProperty,
  toBriefCitation,
  normalizeKey,
  inferDiscipline,
  humanKey,
} from "./briefMappingAdapter";
import type { BriefStats } from "./briefMappingAdapter";
import { toggleBriefPreset, type BriefPresetGroup } from "./briefPresets";
import { useBriefGuard } from "./useBriefGuard";
import { readSiteAccessPlan } from "./BriefSiteAccessPlan";

let messageCounter = 0;

function nextMessageId(): string {
  messageCounter += 1;
  return `msg-${messageCounter}-${Date.now()}`;
}

const WELCOME_MESSAGE: ChatMessage = {
  id: "welcome",
  role: "assistant",
  content:
    "สวัสดีค่ะ อาร์ทีเซียจะช่วยแปลง brief บ้านให้เป็น BIM draft ที่ตรวจสอบได้ ลองพิมพ์ความต้องการ เช่น จำนวนชั้น ห้องนอน ห้องน้ำ ขนาดที่ดิน ทิศถนน งบประมาณ คนอยู่ และที่จอดรถ",
  timestamp: new Date(),
};

interface LatestSpec {
  draftReference?: BriefTurnResponse["draft_reference"];
  generated: boolean;
  specId: string | null;
}

interface DesignRunMutationInput {
  specId: string;
  navigateToCanvas: boolean;
  reason: "manual" | "spec-revision";
}

/** The server refused a run because the plan moved on. Neither is a fault of the Brief. */
const RUN_CONFLICTS = {
  SPEC_REVISION_SUPERSEDED:
    "มีรุ่นใหม่กว่าแทนแบบของ Brief นี้แล้ว จึงคำนวณหรือแก้รุ่นเดิมต่อไม่ได้ เปิดรุ่นปัจจุบันเพื่อดูแบบล่าสุด หรือส่งข้อมูลใหม่ทางข้อความหรือการ์ดเพื่อสร้างรุ่นใหม่ ซึ่งจะใช้แทนรุ่นปัจจุบัน",
  PLAN_CHANGED_DURING_RUN:
    "ผังเปลี่ยนระหว่างคำนวณ ระบบจึงไม่บันทึกผลรอบนี้ กดคำนวณแบบร่างอีกครั้งได้ หรือเปิดรุ่นปัจจุบันเพื่อตรวจก่อน",
};
export type RunConflictCode = keyof typeof RUN_CONFLICTS;

function runConflictCode(error: unknown): RunConflictCode | null {
  return error instanceof ApiError &&
    error.code !== null &&
    Object.hasOwn(RUN_CONFLICTS, error.code)
    ? (error.code as RunConflictCode)
    : null;
}

function describeDesignRunError(error: unknown): string {
  const conflict = runConflictCode(error);
  if (conflict) return RUN_CONFLICTS[conflict];
  // The server may have saved a run even if the response never reached us.
  if (
    error instanceof TypeError ||
    (error instanceof ApiError && [408, 502, 503, 504].includes(error.status))
  ) {
    return "ยังยืนยันผลคำนวณไม่ได้ เปิด Canvas 2D → ประวัติและเทียบรุ่น เพื่อตรวจรอบล่าสุดก่อนกดคำนวณอีกครั้ง";
  }
  if (error instanceof ApiError) {
    if (error.code === "RUN_IN_PROGRESS")
      return "รอบเดิมกำลังคำนวณ กรุณาตรวจอีกครั้งเมื่อคำนวณเสร็จ";
    if (error.code === "RUN_FAILED")
      return "รอบเดิมล้มเหลว กดอีกครั้งเพื่อสร้างรอบใหม่";
    if (error.code === "NEEDS_ENGINEER_RECONFIRMATION") {
      return "ข้อมูล geometry ที่ยืนยันไว้ยังไม่ครบ จึงสร้าง design model ต่ออัตโนมัติไม่ได้ค่ะ กรุณาเปิด Engineer Review เพื่อตรวจห้องที่ระบุ แล้วรันใหม่";
    }
    if (error.code === "NEEDS_CLARIFICATION") {
      return "ข้อมูล Brief ล่าสุดยังไม่ครบสำหรับสร้าง design model ค่ะ กรุณาตรวจคำถามที่ค้างอยู่แล้วลองใหม่";
    }
  }

  return "สร้าง design model ไม่สำเร็จค่ะ ระบบไม่สามารถสร้างจากข้อมูลปัจจุบันได้ โปรดลองอีกครั้งหรือตรวจ Engineer Review";
}

/** The house does not fit the plot. The service itself answered normally. */
const LAYOUT_REFUSED =
  "จัดห้องหรือบันไดลงแปลงนี้ไม่ได้ ระบบไม่ได้ลดขนาดห้องหรือแก้ขนาดแปลงให้";
const LAYOUT_REFUSED_IN_CHAT = `${LAYOUT_REFUSED} ข้อความที่พิมพ์ยังอยู่ครบ วิธีทำต่อ 1) กด "ปรับแบบด้วยการ์ด" 2) กด "ทวนผลกระทบ" 3) ถ้ามีหัวข้อ "ผังทดลอง" ให้เลือกผังจอดซ้ายหรือจอดขวา แล้วกด "ยืนยันส่งร่าง" ถ้าไม่มีหัวข้อนี้ ให้ตรวจขนาดแปลง ระยะร่น และจำนวนห้องในการ์ดให้ตรงกับข้อมูลจริง`;
const LAYOUT_REFUSED_IN_CARDS = `${LAYOUT_REFUSED} ข้อความและค่าในการ์ดยังอยู่ครบ กด "กลับไปแก้" เพื่อตรวจขนาดแปลง ระยะร่น และจำนวนห้องให้ตรงกับข้อมูลจริง แล้วกด "ทวนผลกระทบ" ถ้ามีหัวข้อ "ผังทดลอง" ให้เลือกผังจอดซ้ายหรือจอดขวาก่อนส่ง`;

function isLayoutRefusal(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    error.code === "NEEDS_CLARIFICATION" &&
    error.fieldPath === "site.layout"
  );
}

interface PersistedBrief {
  referenceSent?: boolean;
  assistantId?: string | null;
  conversationId: string | null;
  messages: ChatMessage[];
  properties: ExtractedProperty[];
  unresolvedLabels: string[];
  spec: LatestSpec;
  /** A replaced revision never becomes current again, so a reload must not retry it. */
  supersededSpecId?: string;
  savedAt: number;
  region?: DraftRegion;
  regionChosen?: boolean;
}

export function parseApiResponse(response: BriefTurnResponse): {
  citations: import("./types").BriefCitation[];
  corrections: import("./types").CorrectionProposal[];
  followUpQuestions: string[];
  properties: ExtractedProperty[];
  unresolvedLabels: string[];
} {
  const unresolved = response.unresolved ?? [];
  const mapping = (
    typeof response.mapping === "object" &&
    response.mapping !== null &&
    !Array.isArray(response.mapping)
      ? response.mapping
      : {}
  ) as Record<string, unknown>;
  const corrections = extractCorrections(mapping);
  const backendSourceStatus = response.source_status ?? {};
  const properties = flattenMapping(mapping)
    .filter((entry) => entry.key !== "corrections")
    .map((entry) => {
      const prop = toExtractedProperty(entry, response.confidence, unresolved);
      // Backend source_status overrides heuristic inference
      const backendStatus = backendSourceStatus[entry.path];
      if (backendStatus) {
        return { ...prop, status: backendStatus as PropertyStatus };
      }
      return prop;
    });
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
      status: "needs_data",
      unit: "",
      value: "?",
    });
  }

  return {
    citations: response.citations.map(toBriefCitation),
    corrections,
    followUpQuestions: response.follow_up_questions ?? [],
    properties,
    unresolvedLabels: unresolved.map((field: string) => humanKey(field)),
  };
}

export interface UseBriefConversationReturn {
  previewCards: (
    text: string,
    cards: CardEdits,
    signal: AbortSignal,
  ) => Promise<CardPreview>;
  submitCards: (
    text: string,
    cards: CardEdits,
    done: () => void,
    failed: (reason?: string) => void,
    pilot?: PilotLayoutRequest,
  ) => void;
  messages: ChatMessage[];
  inputValue: string;
  activeMessageId: string | undefined;
  handlePresetClick: (group: BriefPresetGroup, text: string) => void;
  setInputValue: React.Dispatch<React.SetStateAction<string>>;
  inputRef: React.RefObject<HTMLTextAreaElement | null>;
  chatEndRef: React.RefObject<HTMLDivElement | null>;
  isPending: boolean;
  properties: ExtractedProperty[];
  stats: BriefStats;
  isReadyForCanvas: boolean;
  canvasHref: string;
  designRunError: string | null;
  runConflict: RunConflictCode | null;
  region: DraftRegion;
  regionChosen: boolean;
  setRegion: (region: DraftRegion) => void;
  handleRunDesignModel: () => void;
  handleEngineerReview: () => void;
  handleSubmit: () => void;
  handleInputChange: (event: React.ChangeEvent<HTMLTextAreaElement>) => void;
  handleKeyDown: (event: React.KeyboardEvent<HTMLTextAreaElement>) => void;
  handleFollowUpClick: (question: string) => void;
  handleAnswerChoice: (answer: string) => void;
  sendCorrection: (
    correction: {
      field: string;
      newValue: string;
      previousValue: string;
    },
    accepted: boolean,
  ) => void;
  handleConfirmAll: () => void;
  handlePropertyEdit: (property: ExtractedProperty, newValue: string) => void;
  isEditingProperty: boolean;
  isRunningDesignModel: boolean;
  latestUnresolvedLabels: string[];
  latestSpec: LatestSpec;
}

export function useBriefConversation(
  projectId: string,
): UseBriefConversationReturn {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [messages, setMessages] = useState<ChatMessage[]>([WELCOME_MESSAGE]);
  const [inputValue, setInputValue] = useState("");
  const [propertiesById, setPropertiesById] = useState<
    Map<string, ExtractedProperty>
  >(new Map());
  const [latestUnresolvedLabels, setLatestUnresolvedLabels] = useState<
    string[]
  >([]);
  const [latestSpec, setLatestSpec] = useState<LatestSpec>({
    generated: false,
    specId: null,
  });
  const [region, setRegion] = useState<DraftRegion>("central_bkk");
  const [regionChosen, setRegionChosen] = useState(false);
  const [designRunError, setDesignRunError] = useState<string | null>(null);
  const [refusedRun, setRefusedRun] = useState<{
    code: RunConflictCode;
    specId: string;
  } | null>(null);
  // The refusal belongs to one revision, so it ends as soon as the Brief has another.
  const runConflict =
    refusedRun && refusedRun.specId === latestSpec.specId
      ? refusedRun.code
      : null;
  const superseded = runConflict === "SPEC_REVISION_SUPERSEDED";
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const chatEndRef = useRef<HTMLDivElement>(null);
  const conversationIdRef = useRef<string | null>(null);
  const assistantId = useRef<string | null>(null);
  const guard = useBriefGuard(projectId, setDesignRunError);
  const [savedRevision, setSavedRevision] = useState(0);
  const intents = useRef(new Map<string, string>());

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

  const referenceSent = useRef(false);
  const lastBriefRegion = useRef<string | null>(null);
  const previewCards = useCallback(
    async (content: string, cards: CardEdits, signal: AbortSignal) =>
      previewBrief(
        projectId,
        {
          content,
          ...cards,
          reference: selectedReference(
            useAuthStore.getState().user?.id,
            projectId,
          ),
          conversation_id: conversationIdRef.current,
        },
        signal,
      ),
    [projectId],
  );
  const turnMutation = useMutation({
    mutationFn: (
      turn:
        | string
        | {
            content: string;
            configuration: CardEdits;
            pilot?: PilotLayoutRequest;
          },
    ) =>
      guard.send(async () => {
        const reference = selectedReference(
          useAuthStore.getState().user?.id,
          projectId,
        );
        const content = typeof turn === "string" ? turn : turn.content;
        const pilot = typeof turn === "string" ? undefined : turn.pilot;
        if (
          pilot &&
          (pilot.archetype_id !== reference?.archetype_id ||
            pilot.catalog_version !== reference?.catalog_version)
        ) {
          throw new Error("ภาพอ้างอิงเปลี่ยน กรุณาทวนแบบร่างอีกครั้ง");
        }
        // A legacy server would silently discard unknown fields. Check support
        // only on the optional path before sending a selected reference.
        if (reference && typeof turn === "string") {
          await previewBrief(projectId, {
            reference,
            content: "",
            conversation_id: null,
            fields: {},
            resolved: [],
          });
        }
        const response = await submitBriefTurn(projectId, {
          ...(typeof turn === "string"
            ? {}
            : { configuration: turn.configuration }),
          ...(reference || referenceSent.current ? { reference } : {}),
          ...(pilot ? { pilot_layout: pilot } : {}),
          ...(assistantId.current
            ? { previous_assistant_id: assistantId.current }
            : {}),
          preliminary: true,
          conversation_id: conversationIdRef.current,
          input: {
            type: "text" as const,
            content,
          },
        });
        referenceSent.current = !!reference;
        return response;
      }),
    onSettled: () => {
      guard.finish("turn");
      if (guard.current()) setSavedRevision((n) => n + 1);
    },
    onSuccess: (data: BriefTurnResponse) => {
      if (!guard.current() || data.project_id !== projectId) return;
      assistantId.current = data.assistant_message_id;
      if (data.conversation_id) {
        conversationIdRef.current = data.conversation_id;
      }

      const program = data.mapping.program as
        | Record<string, unknown>
        | undefined;
      const requested = program?.region_code;
      if (
        typeof requested === "string" &&
        Object.hasOwn(draftRegions, requested) &&
        (!regionChosen || requested !== lastBriefRegion.current)
      ) {
        lastBriefRegion.current = requested;
        setRegion(requested as DraftRegion);
        setRegionChosen(true);
      }
      const parsed = parseApiResponse(data);
      const canRun = data.spec_generated === true && !data.layout_pending;
      const assistantMessage: ChatMessage = {
        id: nextMessageId(),
        role: "assistant",
        citations: parsed.citations,
        content: data.response_text || buildFallbackResponse(parsed.properties),
        corrections: parsed.corrections,
        followUpQuestions: parsed.followUpQuestions,
        followUpChoices: data.follow_up_choices,
        siteAccessPlan: readSiteAccessPlan(data),
        properties: parsed.properties,
        specGenerated: canRun,
        specId: data.spec_id ?? undefined,
        timestamp: new Date(),
      };

      setMessages((previous) => {
        const next = [...previous, assistantMessage];
        if (
          canRun &&
          parsed.followUpQuestions.length === 0 &&
          parsed.unresolvedLabels.length === 0
        ) {
          next.push({
            id: nextMessageId(),
            role: "assistant",
            content:
              "Next step: click Run design model to create the canvas source data and unlock document generation.",
            timestamp: new Date(),
          });
        }
        return next;
      });
      setPropertiesById((previous) => {
        const next = new Map(previous);
        // Drop stale unresolved placeholders from earlier turns before merging
        // the latest turn's authoritative properties and remaining unresolved items.
        for (const [key, prop] of next.entries()) {
          if (
            prop.group === "unresolved" ||
            (prop.rawPath === "program.panel_profile" &&
              parsed.properties.some(
                (nextProp) => nextProp.rawPath === "program.electrical_phases",
              ))
          ) {
            next.delete(key);
          }
        }
        for (const property of parsed.properties) {
          next.set(property.id, property);
        }
        return next;
      });
      setLatestUnresolvedLabels(canRun ? [] : parsed.unresolvedLabels);
      setLatestSpec({
        generated: canRun,
        specId: data.spec_id,
        draftReference: data.draft_reference,
      });
      queryClient.invalidateQueries({ queryKey: ["project"] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
    onError: (error) => {
      if (!guard.accept(error)) return;
      addErrorMessage(
        isLayoutRefusal(error)
          ? LAYOUT_REFUSED_IN_CHAT
          : "ระบบ brief API ตอบกลับไม่สำเร็จค่ะ ค่าที่อ่านได้ก่อนหน้านี้ยังคงอยู่ ลองส่งอีกครั้งหรือเติมข้อมูลให้สั้นลง",
      );
    },
  });

  // A page that is still gliding when it opens moves its buttons away from the finger.
  const opened = useRef(false);
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({
      behavior: opened.current ? "smooth" : "instant",
    });
    opened.current = true;
  }, [messages, turnMutation.isPending]);

  const properties = useMemo(
    () => Array.from(propertiesById.values()),
    [propertiesById],
  );
  const stats = useMemo(() => buildBriefStats(properties), [properties]);

  // Bug #0: restore the conversation snapshot once on mount (survives F5).
  const hydratedRef = useRef(false);
  useEffect(() => {
    if (hydratedRef.current || !projectId || typeof window === "undefined") {
      return;
    }
    hydratedRef.current = true;
    try {
      const raw = guard.load();
      if (!raw) {
        return;
      }
      const snapshot = JSON.parse(raw) as PersistedBrief;
      referenceSent.current = !!snapshot.referenceSent;
      assistantId.current = snapshot.assistantId ?? null;
      if (snapshot.conversationId) {
        conversationIdRef.current = snapshot.conversationId;
      }
      if (Array.isArray(snapshot.messages) && snapshot.messages.length > 0) {
        setMessages(
          snapshot.messages.map((message) => ({
            ...message,
            timestamp: new Date(message.timestamp),
          })),
        );
      }
      if (Array.isArray(snapshot.properties)) {
        setPropertiesById(
          new Map(
            snapshot.properties.map((property) => [property.id, property]),
          ),
        );
      }
      if (Array.isArray(snapshot.unresolvedLabels)) {
        setLatestUnresolvedLabels(snapshot.unresolvedLabels);
      }
      if (
        snapshot.region &&
        Object.prototype.hasOwnProperty.call(draftRegions, snapshot.region)
      ) {
        setRegion(snapshot.region);
        setRegionChosen(
          snapshot.regionChosen ?? snapshot.region !== "central_bkk",
        );
      }
      if (snapshot.spec) {
        setLatestSpec(snapshot.spec);
      }
      if (snapshot.supersededSpecId) {
        setRefusedRun({
          code: "SPEC_REVISION_SUPERSEDED",
          specId: snapshot.supersededSpecId,
        });
      }
    } catch {
      // Corrupt/unavailable snapshot — fall back to a fresh conversation.
    }
  }, [projectId, guard]);

  // Bug #0: persist the snapshot whenever the conversation advances. Guarded by
  // conversationIdRef so the initial welcome-only state never clobbers a
  // previously saved conversation before hydration runs.
  useEffect(() => {
    if (
      !projectId ||
      savedRevision === 0 ||
      !conversationIdRef.current ||
      typeof window === "undefined"
    ) {
      return;
    }
    try {
      const snapshot: PersistedBrief = {
        conversationId: conversationIdRef.current,
        assistantId: assistantId.current,
        referenceSent: referenceSent.current,
        messages,
        properties,
        unresolvedLabels: latestUnresolvedLabels,
        spec: latestSpec,
        supersededSpecId:
          refusedRun?.code === "SPEC_REVISION_SUPERSEDED"
            ? refusedRun.specId
            : undefined,
        region,
        regionChosen,
        savedAt: Date.now(),
      };
      guard.save(JSON.stringify(snapshot));
    } catch {
      // Storage full/disabled — non-fatal; conversation continues in memory.
    }
  }, [
    projectId,
    guard,
    savedRevision,
    messages,
    properties,
    latestUnresolvedLabels,
    latestSpec,
    refusedRun,
    region,
    regionChosen,
  ]);
  const isReadyForCanvas =
    stats.floorCount > 0 &&
    stats.bedroomCount > 0 &&
    stats.bathroomCount > 0 &&
    stats.landAreaSqw > 0;
  const canvasHref = projectId ? `/projects/${projectId}/canvas` : "/canvas";

  // The first intent is tied to the selected spec. Only a confirmed result
  // advances the next intentional run. A lost response reuses the same key.
  const runKey = (id: string) => `${guard.key}.run.${id}.${region}`;
  const designRunMutation = useMutation({
    mutationKey: briefRunKey(projectId),
    mutationFn: ({ specId }: DesignRunMutationInput) =>
      guard.send(() => {
        const key = runKey(specId);
        let intent = intents.current.get(key);
        if (!intent) {
          try {
            intent = window.localStorage.getItem(key) ?? undefined;
          } catch {
            /* in-memory mode */
          }
          intent ??= specId;
          intents.current.set(key, intent);
        }
        return createDesignRun(projectId, specId, region, intent);
      }),
    onSettled: () => {
      guard.finish("run");
      if (guard.current()) setSavedRevision((n) => n + 1);
    },
    onMutate: () => {
      setDesignRunError(null);
      setRefusedRun(null);
    },
    onSuccess: async (data, variables) => {
      if (
        !guard.current() ||
        data.project_id !== projectId ||
        data.status !== "completed"
      )
        return;
      const key = runKey(variables.specId);
      intents.current.set(key, data.id);
      try {
        window.localStorage.setItem(key, data.id);
      } catch {
        /* in-memory mode */
      }
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["canvas-data", projectId] }),
        queryClient.invalidateQueries({
          queryKey: scheduleKey(projectId),
        }),
        queryClient.invalidateQueries({
          queryKey: runExportsKey(data.id),
        }),
        queryClient.invalidateQueries({
          queryKey: ["engineer-review", projectId],
        }),
      ]);
      if (!guard.current()) return;
      if (variables.navigateToCanvas) {
        navigate(`/projects/${projectId}/canvas`);
        return;
      }
      setMessages((previous) => [
        ...previous,
        {
          id: nextMessageId(),
          role: "assistant",
          content:
            "Updated the design model from the revised spec. Canvas and documents now reference the latest spec version.",
          timestamp: new Date(),
        },
      ]);
    },
    onError: (error: unknown, variables) => {
      if (!guard.accept(error)) return;
      const conflict = runConflictCode(error);
      // The refused run is stored as failed under its key, so a retry needs a new key.
      if (
        conflict === "PLAN_CHANGED_DURING_RUN" ||
        (error instanceof ApiError && error.code === "RUN_FAILED")
      ) {
        const key = runKey(variables.specId);
        const retry = crypto.randomUUID();
        intents.current.set(key, retry);
        try {
          window.localStorage.setItem(key, retry);
        } catch {
          /* in-memory mode */
        }
      }
      const userMessage = describeDesignRunError(error);
      if (conflict) setRefusedRun({ code: conflict, specId: variables.specId });
      else setDesignRunError(userMessage);
      addErrorMessage(userMessage);
      console.error("Design run creation failed", error);
    },
  });

  const handleRunDesignModel = useCallback(() => {
    if (!projectId || !latestSpec.generated || !latestSpec.specId) {
      setDesignRunError("กรุณา generate spec ก่อนรัน design model ค่ะ");
      return;
    }
    if (superseded) return;
    if (!designRunMutation.isPending && guard.begin("run")) {
      designRunMutation.mutate({
        specId: latestSpec.specId,
        navigateToCanvas: true,
        reason: "manual",
      });
    }
  }, [
    guard,
    designRunMutation,
    latestSpec.generated,
    latestSpec.specId,
    projectId,
    superseded,
  ]);

  const handleEngineerReview = useCallback(() => {
    if (projectId) {
      navigate(`/projects/${projectId}/engineer/review`);
    }
  }, [projectId, navigate]);

  const sendAnswer = useCallback(
    (
      answer: string,
      cards?: CardEdits,
      done?: () => void,
      failed?: (error: unknown) => void,
      pilot?: PilotLayoutRequest,
    ) => {
      const trimmed = answer.trim();
      if (
        !trimmed ||
        !projectId ||
        turnMutation.isPending ||
        !guard.begin("turn")
      ) {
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
      if (cards) {
        turnMutation.mutate(
          { content: trimmed, configuration: cards, pilot },
          {
            onSuccess: done,
            onError: failed,
          },
        );
      } else {
        turnMutation.mutate(trimmed, { onError: failed });
      }
      return true;
    },
    [guard, projectId, turnMutation],
  );

  const handleSubmit = useCallback(() => {
    if (!projectId || !inputValue.trim() || turnMutation.isPending) return;
    const restore = (error: unknown) => {
      // Another tab may own the draft by now. Its text must stay as it is.
      if (isLayoutRefusal(error) && guard.current())
        setInputValue((draft) => draft || inputValue);
    };
    if (sendAnswer(inputValue, undefined, undefined, restore))
      setInputValue("");
  }, [guard, projectId, inputValue, sendAnswer, turnMutation.isPending]);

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

  const handlePresetClick = useCallback(
    (group: BriefPresetGroup, text: string) => {
      setInputValue((draft) => toggleBriefPreset(draft, group, text));
      inputRef.current?.focus();
    },
    [],
  );

  const handleFollowUpClick = useCallback((question: string) => {
    setInputValue(question);
    inputRef.current?.focus();
  }, []);

  const markCorrectionHandled = useCallback(
    (correction: {
      field: string;
      newValue: string;
      previousValue: string;
    }) => {
      setMessages((previous) =>
        previous.map((message) => {
          if (!message.corrections?.some((c) => c.field === correction.field)) {
            return message;
          }
          return {
            ...message,
            corrections: message.corrections.map((item) =>
              item.field === correction.field
                ? { ...item, handled: true }
                : item,
            ),
          };
        }),
      );
    },
    [],
  );

  const sendCorrection = useCallback(
    (
      correction: {
        field: string;
        newValue: string;
        previousValue: string;
      },
      accepted: boolean,
    ) => {
      if (turnMutation.isPending || !projectId || !guard.begin("turn")) {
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
    [guard, projectId, markCorrectionHandled, turnMutation],
  );

  const handleConfirmAll = useCallback(() => {
    if (!projectId || turnMutation.isPending || !guard.begin("turn")) {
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
  }, [guard, projectId, turnMutation]);

  const [isEditingProperty, setIsEditingProperty] = useState(false);

  // Nothing is stored for a replaced revision. Repeat the typed value so it is not lost.
  const refuseEdit = useCallback(
    (property: ExtractedProperty, newValue: string) =>
      addErrorMessage(
        `ยังไม่ได้บันทึก ${property.label} = ${newValue} เพราะมีรุ่นใหม่กว่าแทนแบบนี้แล้ว หากยังต้องการค่านี้ ให้ส่งทางข้อความหรือการ์ด`,
      ),
    [addErrorMessage],
  );

  const reviseMutation = useMutation({
    mutationFn: ({
      specId,
      property,
      newValue,
    }: {
      specId: string;
      property: ExtractedProperty;
      newValue: string;
    }) =>
      // The key is the property's raw dotted path.
      guard.send(() =>
        reviseSpec(projectId, specId, { [property.rawPath]: newValue }),
      ),
    onSettled: () => {
      guard.finish("edit");
      if (guard.current()) setSavedRevision((n) => n + 1);
    },
    onMutate: () => {
      setIsEditingProperty(true);
    },
    onSuccess: async (data: ProjectSpecRead) => {
      if (!guard.current() || data.project_id !== projectId) return;
      setIsEditingProperty(false);
      setLatestSpec({
        generated: true,
        specId: data.id,
      });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["project"] }),
        queryClient.invalidateQueries({ queryKey: ["projects"] }),
        queryClient.invalidateQueries({ queryKey: ["canvas-data", projectId] }),
        queryClient.invalidateQueries({
          queryKey: scheduleKey(projectId),
        }),
        queryClient.invalidateQueries({
          queryKey: ["engineer-review", projectId],
        }),
      ]);
      guard.finish("edit");
      if (!designRunMutation.isPending && guard.begin("run")) {
        designRunMutation.mutate({
          specId: data.id,
          navigateToCanvas: false,
          reason: "spec-revision",
        });
      }
    },
    onError: (error, { specId, property, newValue }) => {
      if (!guard.accept(error)) return;
      setIsEditingProperty(false);
      // Only the latest revision can be revised.
      if (error instanceof ApiError && error.code === "E409002") {
        setRefusedRun({ code: "SPEC_REVISION_SUPERSEDED", specId });
        setPropertiesById((previous) =>
          new Map(previous).set(property.id, property),
        );
        refuseEdit(property, newValue);
        return;
      }
      addErrorMessage(
        "แก้ไขค่า parameters ไม่สำเร็จ ค่าเดิมยังคงอยู่ ลองใหม่อีกครั้ง",
      );
    },
  });

  const handlePropertyEdit = useCallback(
    (property: ExtractedProperty, newValue: string) => {
      if (superseded) {
        refuseEdit(property, newValue);
        return;
      }
      if (
        !projectId ||
        !latestSpec.specId ||
        reviseMutation.isPending ||
        !guard.begin("edit")
      ) {
        return;
      }

      // Optimistically update the property in local state
      setPropertiesById((previous) => {
        const next = new Map(previous);
        const existing = next.get(property.id);
        if (existing) {
          next.set(property.id, { ...existing, value: newValue });
        }
        return next;
      });

      reviseMutation.mutate({ specId: latestSpec.specId, property, newValue });
    },
    [
      guard,
      projectId,
      latestSpec.specId,
      refuseEdit,
      reviseMutation,
      superseded,
    ],
  );

  // The newest successful accumulated response owns the active choices.
  // Historical questions remain readable, but cannot submit stale choices.
  const activeMessageId = [...messages]
    .reverse()
    .find(
      (message) =>
        message.role === "assistant" && message.properties !== undefined,
    )?.id;

  return {
    messages,
    inputValue,
    activeMessageId,
    handlePresetClick,
    setInputValue,
    inputRef,
    chatEndRef,
    isPending:
      turnMutation.isPending ||
      reviseMutation.isPending ||
      designRunMutation.isPending,
    properties,
    stats,
    isReadyForCanvas,
    canvasHref,
    designRunError:
      designRunError ?? (runConflict && RUN_CONFLICTS[runConflict]),
    runConflict,
    region,
    regionChosen,
    setRegion: (next) => {
      setRegion(next);
      setRegionChosen(true);
      setSavedRevision((n) => n + 1);
    },
    handleRunDesignModel,
    handleEngineerReview,
    handleSubmit,
    handleInputChange,
    handleKeyDown,
    handleFollowUpClick,
    handleAnswerChoice: (answer) => sendAnswer(answer),
    previewCards,
    submitCards: (text, cards, done, failed, pilot) => {
      if (
        !sendAnswer(
          text.trim() || "บันทึกร่างจากการ์ด",
          cards,
          () => {
            setInputValue("");
            done();
          },
          (error) => {
            if (!isLayoutRefusal(error) || !guard.current()) return failed();
            // Text typed in the cards must survive closing them too.
            if (text.trim()) setInputValue(text);
            failed(LAYOUT_REFUSED_IN_CARDS);
          },
          pilot,
        )
      )
        failed();
    },
    sendCorrection,
    handleConfirmAll,
    handlePropertyEdit,
    isEditingProperty,
    isRunningDesignModel: designRunMutation.isPending,
    latestUnresolvedLabels,
    latestSpec,
  };
}
