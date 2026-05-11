import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Send } from "lucide-react";
import type { FC } from "react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  createProject,
  fetchProjects,
  submitBriefTurn,
} from "../../services/scaffoldApi";
import type { BriefTurnResponse } from "../../services/scaffoldApi";
import { ChatBubble } from "./ChatBubble";
import { PropertyPanel } from "./PropertyPanel";
import type {
  ChatMessage,
  CorrectionProposal,
  ExtractedProperty,
} from "./types";

function cn(...classes: (string | false | null | undefined)[]): string {
  return classes.filter(Boolean).join(" ");
}

let messageCounter = 0;

function nextMessageId(): string {
  messageCounter += 1;
  return `msg-${messageCounter}-${Date.now()}`;
}

const WELCOME_MESSAGE: ChatMessage = {
  id: "welcome",
  role: "assistant",
  content:
    "สวัสดีเจ้าค่ะ 🙏 ดิฉัน Omnia ผู้ช่วยออกแบบอาคารของคุณ\n\n" +
    "ลองพิมพ์รายละเอียดอาคารของคุณเช่น:\n" +
    '• "บ้าน两层 ชั้น 3 ห้องนอน 2 ห้องน้ำ พื้นที่ 50 ตร.ว."\n' +
    '• "อาคารพาณิชย์ 4 ชั้น เขตบางกะปิ"\n' +
    '• "ทาวน์โฮม 2 ชั้น งบ 3 ล้าน"\n\n' +
    "ดิฉันจะช่วยสกัดค่าพารามิเตอร์และสร้างแบบจำลอง BIM ให้อัตโนมัติเจ้าค่ะ",
  timestamp: new Date(),
};

interface ParsedApiMessage {
  properties: ExtractedProperty[];
  corrections: CorrectionProposal[];
  followUpQuestions: string[];
}

function parseApiResponse(response: BriefTurnResponse): ParsedApiMessage {
  const properties: ExtractedProperty[] = [];
  const corrections: CorrectionProposal[] = [];
  const unresolvedFields: string[] = response.unresolved ?? [];

  // Parse mapping into ExtractedProperty[]
  // Use the raw field name as the canonical key (no prefix like "prop-" or "unresolved-")
  const mapping = response.mapping ?? {};
  if (typeof mapping === "object") {
    const rawMapping = mapping as Record<string, unknown>;

    // Detect corrections from the mapping key
    for (const [key, value] of Object.entries(rawMapping)) {
      if (key === "corrections" && Array.isArray(value)) {
        for (const c of value as Record<string, string>[]) {
          corrections.push({
            field: c.field ?? key,
            previousValue: c.previous ?? "",
            newValue: c.new ?? String(c.value ?? ""),
            confirmLabel: "ใช่",
            rejectLabel: "ไม่",
          });
        }
        continue;
      }

      // Build extracted property entries
      if (key.startsWith("_") || key === "corrections") continue;

      const isUnresolved = unresolvedFields.includes(key);
      properties.push({
        id: key, // canonical: raw field name
        label: humanKey(key),
        value: String(value ?? ""),
        unit: "",
        discipline: inferDiscipline(key),
        confidence: isUnresolved ? "low" : "high",
        status: isUnresolved ? "assumption" : "user_provided",
      });
    }
  }

  // Add unresolved fields that are NOT already in the mapping
  // (canonical key = raw field name, avoids duplicate entries)
  const mappedKeys = new Set(properties.map((p) => p.id));
  for (const field of unresolvedFields) {
    if (!mappedKeys.has(field)) {
      properties.push({
        id: field, // canonical: raw field name
        label: humanKey(field),
        value: "?",
        unit: "",
        discipline: inferDiscipline(field),
        confidence: "low",
        status: "assumption",
      });
    }
  }

  const followUpQuestions = response.follow_up_questions ?? [];

  return { properties, corrections, followUpQuestions };
}

function humanKey(key: string): string {
  return key.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function inferDiscipline(key: string): ExtractedProperty["discipline"] {
  const lower = key.toLowerCase();
  if (
    lower.includes("electrical") ||
    lower.includes("elec") ||
    lower.includes("load") ||
    lower.includes("watt") ||
    lower.includes("breaker") ||
    lower.includes("wire") ||
    lower.includes("phase") ||
    lower.includes("solar")
  ) {
    return "elec";
  }
  if (
    lower.includes("sanitary") ||
    lower.includes("pipe") ||
    lower.includes("plumbing") ||
    lower.includes("drain") ||
    lower.includes("water") ||
    lower.includes("sewer") ||
    lower.includes("vent") ||
    lower.includes("bathroom") ||
    lower.includes("wc")
  ) {
    return "sanitary";
  }
  if (
    lower.includes("civil") ||
    lower.includes("foundation") ||
    lower.includes("structure") ||
    lower.includes("column") ||
    lower.includes("beam") ||
    lower.includes("slab") ||
    lower.includes("footing") ||
    lower.includes("steel") ||
    lower.includes("concrete") ||
    lower.includes("pile")
  ) {
    return "civil";
  }
  if (
    lower.includes("legal") ||
    lower.includes("zone") ||
    lower.includes("setback") ||
    lower.includes("far") ||
    lower.includes("building_area") ||
    lower.includes("permit") ||
    lower.includes("law") ||
    lower.includes("code")
  ) {
    return "legal";
  }
  return "arch";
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
  const [createProjectError, setCreateProjectError] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([WELCOME_MESSAGE]);
  const [inputValue, setInputValue] = useState("");
  const [showMobilePanel, setShowMobilePanel] = useState(false);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const chatEndRef = useRef<HTMLDivElement>(null);
  const conversationIdRef = useRef<string | null>(null);

  // Error message helper — adds an assistant error bubble
  // Defined before create-project useEffect to avoid TDZ (temporal dead zone)
  const addErrorMessage = useCallback(
    (errorText: string, retryContent?: string) => {
      const errorMsg: ChatMessage = {
        id: nextMessageId(),
        role: "assistant",
        content: `⚠️ ${errorText}`,
        timestamp: new Date(),
      };
      if (retryContent) {
        errorMsg.followUpQuestions = [`ลองอีกครั้ง: "${retryContent}"`];
      }
      setMessages((prev) => [...prev, errorMsg]);
    },
    [],
  );

  // Create a project if none exists
  const projectsQuery = useQuery({
    queryKey: ["projects"],
    queryFn: ({ signal }) => fetchProjects(signal),
    enabled: !internalProjectId,
  });

  useEffect(() => {
    if (internalProjectId) return;
    if (!projectsQuery.data) return;
    if (projectsQuery.data.items.length > 0 && projectsQuery.data.items[0]) {
      setInternalProjectId(projectsQuery.data.items[0].id);
    } else if (!projectsQuery.isFetching) {
      // No projects exist — auto-create a default one.
      // Omit owner_id so backend can inject the authenticated user.
      createProject({
        owner_id: "00000000-0000-0000-0000-000000000000",
        code: "default",
        name: "โครงการใหม่",
      })
        .then((newProject) => {
          setInternalProjectId(newProject.id);
          setCreateProjectError(false);
        })
        .catch(() => {
          setCreateProjectError(true);
          addErrorMessage("ไม่สามารถสร้างโปรเจกต์ได้ กรุณารีเฟรชหน้า");
        });
    }
  }, [
    internalProjectId,
    projectsQuery.data,
    projectsQuery.isFetching,
    addErrorMessage,
  ]);

  // Turn mutation
  const turnMutation = useMutation({
    mutationFn: (content: string) =>
      submitBriefTurn(internalProjectId!, {
        conversation_id: conversationIdRef.current,
        input: {
          type: "text",
          content,
        },
      }),
    onSuccess: (data) => {
      // Persist conversation_id for multi-turn (CRITICAL-2)
      if (data.conversation_id) {
        conversationIdRef.current = data.conversation_id;
      }

      const parsed = parseApiResponse(data);

      // Use explicit spec_generated from API response (WARNING-2)
      const specGenerated = data.spec_generated === true;
      const specId: string | undefined = data.spec_id ?? undefined;

      const assistantMessage: ChatMessage = {
        id: nextMessageId(),
        role: "assistant",
        content: data.response_text,
        timestamp: new Date(),
        properties: parsed.properties,
        followUpQuestions: parsed.followUpQuestions,
        corrections: parsed.corrections,
        specGenerated,
        specId,
      };

      setMessages((prev) => [...prev, assistantMessage]);

      // Invalidate relevant queries
      queryClient.invalidateQueries({ queryKey: ["project"] });
    },
    onError: () => {
      addErrorMessage("เกิดข้อผิดพลาด กรุณาลองใหม่");
    },
  });

  // Auto-scroll
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, turnMutation.isPending]);

  // ─── Single canonical property map — latest wins (CRITICAL-1) ───
  // On each new assistant response, update the Map by canonical field key.
  // Unresolved fields are derived ONLY from the latest API response.unresolved_fields,
  // NOT accumulated from history (WARNING-3).
  const propertiesMapRef = useRef<Map<string, ExtractedProperty>>(new Map());
  const latestUnresolvedRef = useRef<string[]>([]);

  // When a new assistant message arrives, update the canonical map
  // and replace the unresolved list entirely
  useEffect(() => {
    // Find the latest assistant message with properties
    for (let i = messages.length - 1; i >= 0; i--) {
      const msg: ChatMessage | undefined = messages[i];
      if (!msg) continue;
      if (msg.role === "assistant" && msg.properties) {
        // Update each property into the canonical map (key = raw field name)
        for (const prop of msg.properties) {
          propertiesMapRef.current.set(prop.id, prop);
        }
        // Derive unresolved from this message's properties only
        latestUnresolvedRef.current = msg.properties
          .filter((p) => p.status === "assumption" || p.confidence === "low")
          .map((p) => p.label);
        break; // only the latest assistant message matters
      }
    }
  }, [messages]);

  // Derived list: always from the canonical Map
  const allProperties = useMemo(
    () => Array.from(propertiesMapRef.current.values()),
    // Force recompute whenever messages changes (triggered by useEffect above)
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [messages],
  );

  // Unresolved fields: ONLY from latest response (WARNING-3 fix)
  const unresolvedFields = useMemo(
    () => latestUnresolvedRef.current,
    // Force recompute whenever messages changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [messages],
  );

  // Latest spec state
  const latestSpec = useMemo(() => {
    for (let i = messages.length - 1; i >= 0; i--) {
      const msg = messages[i];
      if (msg && msg.role === "assistant" && msg.specGenerated) {
        return { generated: true, specId: msg.specId ?? null };
      }
    }
    return { generated: false, specId: null };
  }, [messages]);

  const isReady = latestSpec.generated;

  // Submit handler
  const handleSubmit = useCallback(() => {
    const trimmed = inputValue.trim();
    if (!trimmed || !internalProjectId || turnMutation.isPending) return;

    // Add user message
    const userMessage: ChatMessage = {
      id: nextMessageId(),
      role: "user",
      content: trimmed,
      timestamp: new Date(),
    };
    setMessages((prev) => [...prev, userMessage]);
    setInputValue("");

    // Trigger API call
    turnMutation.mutate(trimmed);
  }, [inputValue, internalProjectId, turnMutation]);

  // Send on Enter (without shift)
  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        handleSubmit();
      }
    },
    [handleSubmit],
  );

  // Auto-resize textarea
  const handleInputChange = useCallback(
    (e: React.ChangeEvent<HTMLTextAreaElement>) => {
      setInputValue(e.target.value);
      // Reset height then set to scrollHeight for auto-grow
      e.target.style.height = "auto";
      e.target.style.height = `${Math.min(e.target.scrollHeight, 160)}px`;
    },
    [],
  );

  // Follow-up question click
  const handleFollowUpClick = useCallback((question: string) => {
    setInputValue(question);
    inputRef.current?.focus();
  }, []);

  // Mark a correction as handled in the latest assistant message (WARNING-4)
  const markCorrectionHandled = useCallback(
    (correction: CorrectionProposal) => {
      setMessages((prev) => {
        // Walk backwards to find the assistant message that owns this correction
        for (let i = prev.length - 1; i >= 0; i--) {
          const msg: ChatMessage | undefined = prev[i];
          if (!msg) continue;
          if (msg.role === "assistant" && msg.corrections) {
            const idx = msg.corrections.indexOf(correction);
            if (idx !== -1) {
              const updated = [...prev];
              const updatedCorrections = [...msg.corrections];
              updatedCorrections[idx] = { ...correction, handled: true };
              updated[i] = { ...msg, corrections: updatedCorrections };
              return updated;
            }
          }
        }
        return prev;
      });
    },
    [],
  );

  // Correction handlers — both confirm and reject send structured messages to the API (CRITICAL-3)
  const handleConfirmCorrection = useCallback(
    (correction: CorrectionProposal) => {
      // Prevent double-click if mutation is in flight (WARNING-4)
      if (turnMutation.isPending) return;
      const confirmText = `ยืนยัน: ${correction.field} = ${correction.newValue}`;
      const msg: ChatMessage = {
        id: nextMessageId(),
        role: "user",
        content: confirmText,
        timestamp: new Date(),
      };
      markCorrectionHandled(correction);
      setMessages((prev) => [...prev, msg]);
      if (internalProjectId) {
        turnMutation.mutate(confirmText);
      }
    },
    [internalProjectId, turnMutation, markCorrectionHandled],
  );

  const handleRejectCorrection = useCallback(
    (correction: CorrectionProposal) => {
      // Prevent double-click if mutation is in flight (WARNING-4)
      if (turnMutation.isPending) return;
      const rejectText = `ปฏิเสธ: ${correction.field} คงค่าเดิม ${correction.previousValue}`;
      const msg: ChatMessage = {
        id: nextMessageId(),
        role: "user",
        content: rejectText,
        timestamp: new Date(),
      };
      markCorrectionHandled(correction);
      setMessages((prev) => [...prev, msg]);
      if (internalProjectId) {
        turnMutation.mutate(rejectText);
      }
    },
    [internalProjectId, turnMutation, markCorrectionHandled],
  );

  // Confirm all
  const handleConfirmAll = useCallback(() => {
    const msg: ChatMessage = {
      id: nextMessageId(),
      role: "user",
      content: "ยืนยันค่าทั้งหมดเจ้าค่ะ",
      timestamp: new Date(),
    };
    setMessages((prev) => [...prev, msg]);
    if (internalProjectId) {
      turnMutation.mutate("ยืนยันค่าทั้งหมด");
    }
  }, [internalProjectId, turnMutation]);

  // Property detail click — show a popover with property details (WARNING-4)
  const [selectedProperty, setSelectedProperty] =
    useState<ExtractedProperty | null>(null);
  const propertyPopoverRef = useRef<HTMLDivElement | null>(null);

  const handlePropertyClick = useCallback((property: ExtractedProperty) => {
    setSelectedProperty((prev) => (prev?.id === property.id ? null : property));
  }, []);

  // Close popover on outside click
  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (
        propertyPopoverRef.current &&
        !propertyPopoverRef.current.contains(e.target as Node)
      ) {
        setSelectedProperty(null);
      }
    }
    if (selectedProperty) {
      document.addEventListener("mousedown", handleClickOutside);
    }
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [selectedProperty]);

  const isLoading =
    projectsQuery.isLoading || (projectsQuery.isLoading && !internalProjectId);

  if (isLoading) {
    return (
      <div className="flex h-full items-center justify-center">
        <p className="text-sm text-slate-500">กำลังเตรียมโปรเจกต์...</p>
      </div>
    );
  }

  return (
    <div className={cn("flex h-full flex-col lg:flex-row", className)}>
      {/* ─── Chat Area ─── */}
      <section
        className="flex flex-1 flex-col overflow-hidden"
        aria-label="บทสนทนา"
      >
        {/* Messages */}
        <div className="flex-1 overflow-y-auto px-4 py-4">
          <div className="mx-auto max-w-3xl space-y-3">
            {messages.map((message) => (
              <ChatBubble
                key={message.id}
                message={message}
                onPropertyClick={handlePropertyClick}
                onConfirmCorrection={handleConfirmCorrection}
                onRejectCorrection={handleRejectCorrection}
                onFollowUpClick={handleFollowUpClick}
                mutationsPending={turnMutation.isPending}
              />
            ))}

            {/* Loading indicator */}
            {turnMutation.isPending ? (
              <div className="flex items-start gap-2">
                <div className="rounded-xl bg-slate-800/50 px-4 py-2.5">
                  <div className="flex items-center gap-1.5">
                    <span className="h-2 w-2 animate-bounce rounded-full bg-emerald-500" />
                    <span className="h-2 w-2 animate-bounce rounded-full bg-emerald-500 [animation-delay:0.1s]" />
                    <span className="h-2 w-2 animate-bounce rounded-full bg-emerald-500 [animation-delay:0.2s]" />
                    <span className="ml-1 text-xs text-slate-500">
                      กำลังคิด...
                    </span>
                  </div>
                </div>
              </div>
            ) : null}

            <div ref={chatEndRef} />
          </div>
        </div>

        {/* Project creation error banner (WARNING-2) */}
        {createProjectError ? (
          <div className="mx-4 mb-1 mt-2 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-300">
            ❌ ไม่สามารถสร้างโปรเจกต์ได้ กรุณารีเฟรชหน้า
          </div>
        ) : null}

        {/* Input */}
        <div className="border-t border-slate-700 bg-slate-900/80 px-4 py-3">
          <div className="mx-auto flex max-w-3xl items-end gap-2">
            <textarea
              ref={inputRef}
              value={inputValue}
              onChange={handleInputChange}
              onKeyDown={handleKeyDown}
              placeholder="พิมพ์รายละเอียดอาคาร..."
              rows={1}
              className="max-h-[160px] min-h-[44px] flex-1 resize-none rounded-xl border border-slate-600 bg-slate-800 px-4 py-3 text-sm text-gray-100 placeholder-slate-500 outline-none transition-colors focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500"
              aria-label="ข้อความ"
              disabled={turnMutation.isPending || createProjectError}
            />
            {/* Mobile: toggle property panel */}
            <button
              type="button"
              onClick={() => setShowMobilePanel((v) => !v)}
              className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-slate-600 bg-slate-800 text-slate-400 hover:text-gray-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500 lg:hidden"
              aria-label={
                showMobilePanel ? "ซ่อนแผงคุณสมบัติ" : "แสดงแผงคุณสมบัติ"
              }
            >
              <svg
                aria-hidden="true"
                className="h-5 w-5"
                fill="none"
                stroke="currentColor"
                strokeWidth={2}
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M4 6h16M4 12h16M4 18h16"
                />
              </svg>
            </button>
            {/* Send button */}
            <button
              type="button"
              onClick={handleSubmit}
              disabled={!inputValue.trim() || turnMutation.isPending}
              className={cn(
                "flex h-11 w-11 shrink-0 items-center justify-center rounded-xl transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500",
                inputValue.trim() && !turnMutation.isPending
                  ? "bg-emerald-600 text-white hover:bg-emerald-500"
                  : "bg-slate-800 text-slate-600 cursor-not-allowed",
              )}
              aria-label="ส่งข้อความ"
            >
              <Send aria-hidden="true" className="h-5 w-5" />
            </button>
          </div>
        </div>
      </section>

      {/* ─── Desktop Property Panel ─── */}
      <aside
        className="hidden w-[340px] shrink-0 border-l border-slate-700 bg-slate-900/60 lg:flex lg:flex-col"
        aria-label="แผงคุณสมบัติ"
      >
        <PropertyPanel
          properties={allProperties}
          unresolvedFields={unresolvedFields}
          specGenerated={latestSpec.generated}
          specId={latestSpec.specId}
          isReady={isReady}
          onConfirmAll={handleConfirmAll}
          onPropertyClick={handlePropertyClick}
        />
      </aside>

      {/* ─── Mobile Property Panel (slide-up drawer) ─── */}
      {showMobilePanel ? (
        <>
          {/* Backdrop */}
          <div
            className="fixed inset-0 z-30 bg-black/50 lg:hidden"
            onClick={() => setShowMobilePanel(false)}
            aria-hidden="true"
          />
          {/* Drawer */}
          <div
            className="fixed inset-x-0 bottom-0 z-40 max-h-[70vh] overflow-y-auto rounded-t-2xl border-t border-slate-700 bg-slate-900 shadow-2xl lg:hidden"
            role="dialog"
            aria-modal="true"
            aria-label="แผงคุณสมบัติ"
          >
            <div className="sticky top-0 flex items-center justify-between border-b border-slate-700 bg-slate-900 px-4 py-3">
              <span className="text-sm font-bold text-gray-100">
                ค่าพารามิเตอร์อาคาร
              </span>
              <button
                type="button"
                onClick={() => setShowMobilePanel(false)}
                className="flex h-8 w-8 items-center justify-center rounded-lg text-slate-400 hover:text-gray-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500"
                aria-label="ปิด"
              >
                <svg
                  aria-hidden="true"
                  className="h-5 w-5"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={2}
                  viewBox="0 0 24 24"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    d="M6 18L18 6M6 6l12 12"
                  />
                </svg>
              </button>
            </div>
            <PropertyPanel
              properties={allProperties}
              unresolvedFields={unresolvedFields}
              specGenerated={latestSpec.generated}
              specId={latestSpec.specId}
              isReady={isReady}
              onConfirmAll={handleConfirmAll}
              onPropertyClick={handlePropertyClick}
              mobile
            />
          </div>
        </>
      ) : null}

      {/* ─── Property Detail Popover (WARNING-4) ─── */}
      {selectedProperty ? (
        <div
          ref={propertyPopoverRef}
          className="fixed bottom-20 left-1/2 z-50 w-72 -translate-x-1/2 rounded-xl border border-slate-600 bg-slate-800 p-4 shadow-2xl"
          role="tooltip"
        >
          <div className="mb-2 flex items-center justify-between">
            <span className="text-sm font-bold text-gray-100">
              {selectedProperty.label}
            </span>
            <button
              type="button"
              onClick={() => setSelectedProperty(null)}
              className="flex h-6 w-6 items-center justify-center rounded text-slate-400 hover:text-gray-100"
              aria-label="ปิด"
            >
              <svg
                aria-hidden="true"
                className="h-4 w-4"
                fill="none"
                stroke="currentColor"
                strokeWidth={2}
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M6 18L18 6M6 6l12 12"
                />
              </svg>
            </button>
          </div>
          <table className="w-full text-xs">
            <tbody>
              <tr className="border-b border-slate-700/50">
                <td className="py-1 text-slate-400">ค่า</td>
                <td className="py-1 text-right font-semibold text-gray-100">
                  {selectedProperty.value}
                  {selectedProperty.unit ? (
                    <span className="ml-1 font-mono text-slate-500">
                      {selectedProperty.unit}
                    </span>
                  ) : null}
                </td>
              </tr>
              {selectedProperty.source ? (
                <tr className="border-b border-slate-700/50">
                  <td className="py-1 text-slate-400">แหล่งที่มา</td>
                  <td className="py-1 text-right text-gray-100">
                    {selectedProperty.source}
                  </td>
                </tr>
              ) : null}
              {selectedProperty.standardRef ? (
                <tr className="border-b border-slate-700/50">
                  <td className="py-1 text-slate-400">มาตรฐาน</td>
                  <td className="py-1 text-right text-gray-100">
                    {selectedProperty.standardRef}
                  </td>
                </tr>
              ) : null}
              <tr className="border-b border-slate-700/50">
                <td className="py-1 text-slate-400">ความมั่นใจ</td>
                <td className="py-1 text-right">
                  <span
                    className={`inline-block rounded px-1.5 py-0.5 text-[10px] font-medium ${
                      selectedProperty.confidence === "high"
                        ? "bg-emerald-500/15 text-emerald-300"
                        : selectedProperty.confidence === "medium"
                          ? "bg-amber-500/15 text-amber-300"
                          : "bg-red-500/15 text-red-300"
                    }`}
                  >
                    {selectedProperty.confidence === "high"
                      ? "สูง"
                      : selectedProperty.confidence === "medium"
                        ? "ปานกลาง"
                        : "ต่ำ"}
                  </span>
                </td>
              </tr>
              <tr>
                <td className="py-1 text-slate-400">สถานะ</td>
                <td className="py-1 text-right text-gray-100">
                  {selectedProperty.status === "user_provided"
                    ? "จากผู้ใช้"
                    : selectedProperty.status === "assumption"
                      ? "อนุมาน"
                      : selectedProperty.status === "engineer_override"
                        ? "วิศวกรแก้ไข"
                        : "ค่าเริ่มต้น"}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
};
