import { runExportsKey, scheduleKey } from "../../services/projectQueryKeys";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import {
  ApiError,
  draftRegions,
  createDesignRun,
  reviseSpec,
  submitBriefTurn,
} from "../../services/scaffoldApi";
import type {
  BriefTurnResponse,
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

function describeDesignRunError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "NEEDS_ENGINEER_RECONFIRMATION") {
      return "ข้อมูล geometry ที่ยืนยันไว้ยังไม่ครบ จึงสร้าง design model ต่ออัตโนมัติไม่ได้ค่ะ กรุณาเปิด Engineer Review เพื่อตรวจห้องที่ระบุ แล้วรันใหม่";
    }
    if (error.code === "NEEDS_CLARIFICATION") {
      return "ข้อมูล Brief ล่าสุดยังไม่ครบสำหรับสร้าง design model ค่ะ กรุณาตรวจคำถามที่ค้างอยู่แล้วลองใหม่";
    }
  }

  return "สร้าง design model ไม่สำเร็จค่ะ ระบบไม่สามารถสร้างจากข้อมูลปัจจุบันได้ โปรดลองอีกครั้งหรือตรวจ Engineer Review";
}

// Bug #0: persist the brief conversation per project so a page refresh (F5)
// does not wipe an in-progress brief. localStorage snapshot is intentionally
// client-only here; full server-side rehydrate is a tracked follow-up.
const BRIEF_STORAGE_PREFIX = "scaffold.brief.v1.";

function briefStorageKey(projectId: string): string {
  return `${BRIEF_STORAGE_PREFIX}${projectId}`;
}

interface PersistedBrief {
  conversationId: string | null;
  messages: ChatMessage[];
  properties: ExtractedProperty[];
  unresolvedLabels: string[];
  spec: LatestSpec;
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
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const chatEndRef = useRef<HTMLDivElement>(null);
  const conversationIdRef = useRef<string | null>(null);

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
      submitBriefTurn(projectId, {
        preliminary: true,
        conversation_id: conversationIdRef.current,
        input: {
          type: "text" as const,
          content,
        },
      }),
    onSuccess: (data: BriefTurnResponse) => {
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
        followUpChoices: data.follow_up_choices,
        siteAccessPlan: readSiteAccessPlan(data),
        properties: parsed.properties,
        specGenerated: data.spec_generated === true,
        specId: data.spec_id ?? undefined,
        timestamp: new Date(),
      };

      setMessages((previous) => {
        const next = [...previous, assistantMessage];
        if (
          data.spec_generated === true &&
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
      setLatestUnresolvedLabels(
        data.spec_generated === true ? [] : parsed.unresolvedLabels,
      );
      setLatestSpec({
        generated: data.spec_generated === true,
        specId: data.spec_id,
        draftReference: data.draft_reference,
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

  // Bug #0: restore the conversation snapshot once on mount (survives F5).
  const hydratedRef = useRef(false);
  useEffect(() => {
    if (hydratedRef.current || !projectId || typeof window === "undefined") {
      return;
    }
    hydratedRef.current = true;
    try {
      const raw = window.localStorage.getItem(briefStorageKey(projectId));
      if (!raw) {
        return;
      }
      const snapshot = JSON.parse(raw) as PersistedBrief;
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
    } catch {
      // Corrupt/unavailable snapshot — fall back to a fresh conversation.
    }
  }, [projectId]);

  // Bug #0: persist the snapshot whenever the conversation advances. Guarded by
  // conversationIdRef so the initial welcome-only state never clobbers a
  // previously saved conversation before hydration runs.
  useEffect(() => {
    if (
      !projectId ||
      !conversationIdRef.current ||
      typeof window === "undefined"
    ) {
      return;
    }
    try {
      const snapshot: PersistedBrief = {
        conversationId: conversationIdRef.current,
        messages,
        properties,
        unresolvedLabels: latestUnresolvedLabels,
        spec: latestSpec,
        region,
        regionChosen,
        savedAt: Date.now(),
      };
      window.localStorage.setItem(
        briefStorageKey(projectId),
        JSON.stringify(snapshot),
      );
    } catch {
      // Storage full/disabled — non-fatal; conversation continues in memory.
    }
  }, [
    projectId,
    messages,
    properties,
    latestUnresolvedLabels,
    latestSpec,
    region,
    regionChosen,
  ]);
  const isReadyForCanvas =
    stats.floorCount > 0 &&
    stats.bedroomCount > 0 &&
    stats.bathroomCount > 0 &&
    stats.landAreaSqw > 0;
  const canvasHref = projectId ? `/projects/${projectId}/canvas` : "/canvas";

  const designRunMutation = useMutation({
    mutationFn: ({ specId }: DesignRunMutationInput) =>
      createDesignRun(projectId, specId, region),
    onMutate: () => {
      setDesignRunError(null);
    },
    onSuccess: async (data, variables) => {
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
    onError: (error: unknown) => {
      const userMessage = describeDesignRunError(error);
      setDesignRunError(userMessage);
      addErrorMessage(userMessage);
      console.error("Design run creation failed", error);
    },
  });

  const handleRunDesignModel = useCallback(() => {
    if (!projectId || !latestSpec.generated || !latestSpec.specId) {
      setDesignRunError("กรุณา generate spec ก่อนรัน design model ค่ะ");
      return;
    }
    if (!designRunMutation.isPending) {
      designRunMutation.mutate({
        specId: latestSpec.specId,
        navigateToCanvas: true,
        reason: "manual",
      });
    }
  }, [designRunMutation, latestSpec.generated, latestSpec.specId, projectId]);

  const handleEngineerReview = useCallback(() => {
    if (projectId) {
      navigate(`/projects/${projectId}/engineer/review`);
    }
  }, [projectId, navigate]);

  const sendAnswer = useCallback(
    (answer: string) => {
      const trimmed = answer.trim();
      if (!trimmed || !projectId || turnMutation.isPending) {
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
      turnMutation.mutate(trimmed);
    },
    [projectId, turnMutation],
  );

  const handleSubmit = useCallback(() => {
    if (!projectId || !inputValue.trim() || turnMutation.isPending) return;
    sendAnswer(inputValue);
    setInputValue("");
  }, [projectId, inputValue, sendAnswer, turnMutation.isPending]);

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
      if (turnMutation.isPending || !projectId) {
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
    [projectId, markCorrectionHandled, turnMutation],
  );

  const handleConfirmAll = useCallback(() => {
    if (!projectId || turnMutation.isPending) {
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
  }, [projectId, turnMutation]);

  const [isEditingProperty, setIsEditingProperty] = useState(false);

  const reviseMutation = useMutation({
    mutationFn: ({
      specId,
      edits,
    }: {
      specId: string;
      edits: Record<string, unknown>;
    }) => reviseSpec(projectId, specId, edits),
    onMutate: () => {
      setIsEditingProperty(true);
    },
    onSuccess: async (data: ProjectSpecRead) => {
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
      if (!designRunMutation.isPending) {
        designRunMutation.mutate({
          specId: data.id,
          navigateToCanvas: false,
          reason: "spec-revision",
        });
      }
    },
    onError: () => {
      setIsEditingProperty(false);
      addErrorMessage(
        "แก้ไขค่า parameters ไม่สำเร็จ ค่าเดิมยังคงอยู่ ลองใหม่อีกครั้ง",
      );
    },
  });

  const handlePropertyEdit = useCallback(
    (property: ExtractedProperty, newValue: string) => {
      if (!projectId || !latestSpec.specId || reviseMutation.isPending) {
        return;
      }

      // Build the edits dict — the key is the property's raw dotted path
      const edits: Record<string, unknown> = {
        [property.rawPath]: newValue,
      };

      // Optimistically update the property in local state
      setPropertiesById((previous) => {
        const next = new Map(previous);
        const existing = next.get(property.id);
        if (existing) {
          next.set(property.id, { ...existing, value: newValue });
        }
        return next;
      });

      reviseMutation.mutate({ specId: latestSpec.specId, edits });
    },
    [projectId, latestSpec.specId, reviseMutation],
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
    isPending: turnMutation.isPending,
    properties,
    stats,
    isReadyForCanvas,
    canvasHref,
    designRunError,
    region,
    regionChosen,
    setRegion: (next) => {
      setRegion(next);
      setRegionChosen(true);
    },
    handleRunDesignModel,
    handleEngineerReview,
    handleSubmit,
    handleInputChange,
    handleKeyDown,
    handleFollowUpClick,
    handleAnswerChoice: sendAnswer,
    sendCorrection,
    handleConfirmAll,
    handlePropertyEdit,
    isEditingProperty,
    isRunningDesignModel: designRunMutation.isPending,
    latestUnresolvedLabels,
    latestSpec,
  };
}
