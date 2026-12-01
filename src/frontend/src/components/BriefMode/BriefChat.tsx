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

export { BriefChat as default };

export const BriefChat: FC<BriefChatProps> = ({ projectId, className }) => {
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
        onRunDesignModel={handleRunDesignModel}
        onEngineerReview={handleEngineerReview}
        isEditing={isEditingProperty}
        isRunningDesignModel={isRunningDesignModel}
        designRunError={designRunError}
      />
    </div>
  );
};
