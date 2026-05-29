import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { submitBriefTurn } from "../../services/scaffoldApi";
import type { BriefTurnResponse } from "../../services/scaffoldApi";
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
  generated: boolean;
  specId: string | null;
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
      const prop = toExtractedProperty(
        entry,
        response.confidence,
        unresolved,
      );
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
  setInputValue: React.Dispatch<React.SetStateAction<string>>;
  inputRef: React.RefObject<HTMLTextAreaElement | null>;
  chatEndRef: React.RefObject<HTMLDivElement | null>;
  isPending: boolean;
  properties: ExtractedProperty[];
  stats: BriefStats;
  isReadyForCanvas: boolean;
  canvasHref: string;
  handleSubmit: () => void;
  handleInputChange: (event: React.ChangeEvent<HTMLTextAreaElement>) => void;
  handleKeyDown: (event: React.KeyboardEvent<HTMLTextAreaElement>) => void;
  handleFollowUpClick: (question: string) => void;
  sendCorrection: (
    correction: {
      field: string;
      newValue: string;
      previousValue: string;
    },
    accepted: boolean,
  ) => void;
  handleConfirmAll: () => void;
  latestUnresolvedLabels: string[];
  latestSpec: LatestSpec;
}

export function useBriefConversation(
  projectId: string,
): UseBriefConversationReturn {
  const queryClient = useQueryClient();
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
  const canvasHref = projectId ? `/projects/${projectId}/canvas` : "/canvas";

  const handleSubmit = useCallback(() => {
    const trimmed = inputValue.trim();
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
    setInputValue("");
    turnMutation.mutate(trimmed);
  }, [projectId, inputValue, turnMutation]);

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

  return {
    messages,
    inputValue,
    setInputValue,
    inputRef,
    chatEndRef,
    isPending: turnMutation.isPending,
    properties,
    stats,
    isReadyForCanvas,
    canvasHref,
    handleSubmit,
    handleInputChange,
    handleKeyDown,
    handleFollowUpClick,
    sendCorrection,
    handleConfirmAll,
    latestUnresolvedLabels,
    latestSpec,
  };
}
