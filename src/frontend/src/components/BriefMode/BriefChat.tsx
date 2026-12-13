import { CircleAlert } from "lucide-react";
import type { FC } from "react";

import { ChatBubble } from "./ChatBubble";
import { BriefComposer } from "./BriefComposer";
import { BriefPreviewPanel } from "./BriefPreviewPanel";
import { useBriefConversation } from "./useBriefConversation";

interface BriefChatProps {
  projectId: string;
  className?: string;
}

const briefPresetGroups = [
  {
    label: "หลังคา",
    options: [
      { label: "ปั้นหยา", text: "หลังคาปั้นหยา" },
      { label: "เพิงหมาแหงน", text: "หลังคาเพิงหมาแหงน" },
      { label: "จั่ว", text: "หลังคาทรงจั่ว" },
      { label: "โมเดิร์นซ่อนหลังคา", text: "หลังคาโมเดิร์นซ่อนหลังคา" },
    ],
  },
  {
    label: "ที่จอดรถ",
    options: [
      { label: "โรงรถเปิดข้าง", text: "ที่จอดรถนอกตัวบ้านเปิดข้าง" },
      { label: "จอดใต้ชั้น 2", text: "ที่จอดรถใต้ชั้น 2" },
    ],
  },
  {
    label: "ห้องน้ำเมื่อมองจากหน้าบ้าน",
    options: [
      { label: "ห้องน้ำฝั่งซ้าย", text: "ห้องน้ำฝั่งซ้าย" },
      { label: "ห้องน้ำฝั่งขวา", text: "ห้องน้ำฝั่งขวา" },
    ],
  },
  {
    label: "ถังบำบัดเมื่อมองจากหน้าบ้าน",
    options: [
      { label: "ถังบำบัดฝั่งซ้าย", text: "ถังบำบัดฝั่งซ้าย" },
      { label: "ถังบำบัดฝั่งขวา", text: "ถังบำบัดฝั่งขวา" },
    ],
  },
  {
    label: "ครัว",
    options: [
      { label: "ครัวไทยปิด", text: "ปิดครัวไทย" },
      { label: "ครัวเปิด", text: "ครัวเปิดโล่ง" },
    ],
  },
  {
    label: "บันไดเมื่อมองจากหน้าบ้าน",
    options: [
      { label: "บันไดฝั่งซ้าย", text: "บันไดฝั่งซ้าย" },
      { label: "บันไดฝั่งขวา", text: "บันไดฝั่งขวา" },
    ],
  },
  {
    label: "เครื่องปรับอากาศ",
    options: [
      { label: "ไม่ติดแอร์", text: "ไม่ติดแอร์" },
      { label: "เฉพาะห้องนอน", text: "ติดแอร์เฉพาะห้องนอน" },
      { label: "เพิ่มห้องรับแขก", text: "ติดแอร์ห้องนอนและห้องรับแขก" },
    ],
  },
  {
    label: "โซลาร์",
    options: [
      { label: "ไม่ติดโซลาร์", text: "ไม่ติดโซลาร์" },
      { label: "เตรียมรองรับโซลาร์", text: "เตรียมรองรับโซลาร์" },
    ],
  },
  {
    label: "ระบบไฟ",
    options: [
      { label: "1 เฟส", text: "ไฟฟ้า 1 เฟส" },
      { label: "3 เฟส", text: "ไฟฟ้า 3 เฟส" },
    ],
  },
] as const;

export { BriefChat as default };

export const BriefChat: FC<BriefChatProps> = (props) => (
  <ProjectBriefChat key={props.projectId} {...props} />
);

const ProjectBriefChat: FC<BriefChatProps> = ({ projectId, className }) => {
  const {
    messages,
    inputValue,
    setInputValue,
    inputRef,
    chatEndRef,
    isPending,
    properties,
    stats,
    isReadyForCanvas,
    canvasHref,
    designRunError,
    region,
    setRegion,
    handleRunDesignModel,
    handleEngineerReview,
    handleSubmit,
    handleInputChange,
    handleKeyDown,
    handleFollowUpClick,
    handleAnswerChoice,
    sendCorrection,
    handleConfirmAll,
    handlePropertyEdit,
    isEditingProperty,
    isRunningDesignModel,
    latestUnresolvedLabels,
    latestSpec,
  } = useBriefConversation(projectId);

  // The newest successful accumulated response owns the active choices.
  // Historical questions remain readable, but cannot submit stale choices.
  const activeMessageId = [...messages]
    .reverse()
    .find(
      (message) =>
        message.role === "assistant" && message.properties !== undefined,
    )?.id;
  const draftLines = inputValue.split("\n");

  if (!projectId) {
    return (
      <section
        className="brief-intake-shell empty"
        aria-label="Brief mode empty state"
      >
        <div className="brief-empty-state large">
          <CircleAlert aria-hidden="true" size={28} />
          <strong>No project is available for Brief Mode</strong>
          <p>
            Create or open a project first. The brief conversation must be
            scoped to one project so account data cannot mix.
          </p>
        </div>
      </section>
    );
  }

  return (
    <div
      className={
        className ? `brief-intake-shell ${className}` : "brief-intake-shell"
      }
      data-testid="brief-chat-shell"
    >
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
              setInputValue(
                "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. หันหน้าทิศเหนือ งบ 2.5 ล้าน อยู่ 4 คน จอดรถ 1 คัน",
              );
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
              mutationsPending={isPending}
              onConfirmCorrection={(correction) =>
                sendCorrection(correction, true)
              }
              onFollowUpClick={handleFollowUpClick}
              onAnswerChoice={
                message.id === activeMessageId ? handleAnswerChoice : undefined
              }
              onPropertyClick={() => undefined}
              onRejectCorrection={(correction) =>
                sendCorrection(correction, false)
              }
            />
          ))}

          {isPending ? (
            <div
              className="brief-message assistant pending"
              data-testid="brief-loading"
            >
              <div className="brief-avatar" aria-hidden="true">
                SC
              </div>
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

        <details
          className="brief-quick-presets"
          data-testid="brief-quick-presets"
        >
          <summary>ตัวเลือกด่วนสำหรับบ้านพักอาศัย</summary>
          <div className="brief-preset-groups">
            {briefPresetGroups.map((group) => (
              <div key={group.label} role="group" aria-label={group.label}>
                <span className="brief-preset-label" aria-hidden="true">
                  {group.label}
                </span>
                {group.options.map((preset) => (
                  <button
                    key={preset.text}
                    type="button"
                    className="brief-preset-chip"
                    aria-pressed={draftLines.includes(preset.text)}
                    disabled={isPending}
                    onClick={() => {
                      setInputValue((draft) => {
                        const lines = draft.split("\n");
                        const wasSelected = lines.includes(preset.text);
                        const rest = lines
                          .filter((line) =>
                            group.options.every(
                              (option) => option.text !== line,
                            ),
                          )
                          .join("\n")
                          .trimEnd();
                        if (wasSelected) return rest;
                        return rest ? `${rest}\n${preset.text}` : preset.text;
                      });
                      inputRef.current?.focus();
                    }}
                  >
                    {preset.label}
                  </button>
                ))}
              </div>
            ))}
          </div>
        </details>

        <BriefComposer
          inputValue={inputValue}
          isPending={isPending}
          inputRef={inputRef}
          onInputChange={handleInputChange}
          onKeyDown={handleKeyDown}
          onSubmit={handleSubmit}
        />
      </section>

      <BriefPreviewPanel
        stats={stats}
        isPending={isPending}
        properties={properties}
        latestUnresolvedLabels={latestUnresolvedLabels}
        latestSpec={latestSpec}
        isReadyForCanvas={isReadyForCanvas}
        canvasHref={canvasHref}
        onConfirmAll={handleConfirmAll}
        onFocusInput={() => inputRef.current?.focus()}
        onPropertyEdit={handlePropertyEdit}
        onColumnSelectionApply={(instruction) =>
          handleAnswerChoice(instruction)
        }
        region={region}
        onRegionChange={setRegion}
        onRunDesignModel={handleRunDesignModel}
        onEngineerReview={handleEngineerReview}
        isEditing={isEditingProperty}
        isRunningDesignModel={isRunningDesignModel}
        designRunError={designRunError}
      />
    </div>
  );
};
