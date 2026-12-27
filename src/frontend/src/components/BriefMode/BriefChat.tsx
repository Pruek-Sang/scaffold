import { CircleAlert } from "lucide-react";
import type { FC } from "react";

import { draftRegions, type DraftRegion } from "../../services/scaffoldApi";
import { briefPresetGroups, exampleHouseBrief } from "./briefPresets";
import { ChatBubble } from "./ChatBubble";
import { BriefComposer } from "./BriefComposer";
import { BriefPreviewPanel } from "./BriefPreviewPanel";
import { useAuthStore } from "../../stores/authStore";
import { useBriefConversation } from "./useBriefConversation";
import { BriefConfigurator } from "./BriefConfigurator";
import { HouseDraft } from "../HouseGallery/HouseDraft";

interface BriefChatProps {
  projectId: string;
  className?: string;
}

export { BriefChat as default };

export const BriefChat: FC<BriefChatProps> = (props) => {
  const session = useAuthStore((state) => state.session);
  const awaitingOwner = useAuthStore((state) =>
    Boolean(state.accessToken && !state.user),
  );
  if (awaitingOwner) return null;
  return <ProjectBriefChat key={`${session}:${props.projectId}`} {...props} />;
};

const ProjectBriefChat: FC<BriefChatProps> = ({ projectId, className }) => {
  const {
    messages,
    inputValue,
    handlePresetClick,
    previewCards,
    submitCards,
    activeMessageId,
    inputRef,
    chatEndRef,
    isPending,
    properties,
    stats,
    isReadyForCanvas,
    canvasHref,
    designRunError,
    runConflict,
    region,
    regionChosen,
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

  const draftLines = inputValue.split("\n");
  const reference = latestSpec.draftReference;
  const regional = reference?.regions?.[region];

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
            <HouseDraft projectId={projectId} />
            <BriefConfigurator
              {...{ inputValue, previewCards, submitCards, isPending }}
            />
          </div>
          <button
            type="button"
            className="brief-seed-button"
            onClick={() => handleFollowUpClick(exampleHouseBrief)}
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
            <div role="group" aria-label="ภูมิภาคสำหรับแบบร่าง">
              <span className="brief-preset-label">ที่ตั้งบ้าน</span>
              {(Object.keys(draftRegions) as DraftRegion[]).map((code) => (
                <button
                  key={code}
                  type="button"
                  className="brief-preset-chip"
                  aria-pressed={region === code}
                  disabled={isPending || isRunningDesignModel}
                  onClick={() => setRegion(code)}
                >
                  {draftRegions[code]}
                </button>
              ))}
              <span className="brief-choice-source">
                {regionChosen ? "ผู้ใช้เลือก" : "ค่าเริ่มต้นระบบ"}
              </span>
            </div>
            <div className="brief-choice-basis" aria-live="polite">
              <span className="brief-choice-source">ค่ากลางรายภาค</span>
              {reference && regional ? (
                <>
                  <span>
                    {draftRegions[region]} · {reference.edition} ·{" "}
                    {regional.pile ? "ฐานเสาเข็ม" : "ฐานแผ่"} · ค่าดินสมมติ{" "}
                    {regional.bearing_kpa} kPa · วัสดุ ×
                    {regional.material_factor} · ค่าแรง ×{regional.labor_factor}
                  </span>
                  <span>
                    ค่าเริ่มต้นระบบไฟ · {reference.voltage_ln}/
                    {reference.voltage_ll} V · ตัวประกอบกำลัง{" "}
                    {reference.power_factor} · ตัวนำวงจรย่อย 1 เฟส{" "}
                    {reference.branch_conductor_count_1ph} เส้น และ 3 เฟส{" "}
                    {reference.branch_conductor_count_3ph} เส้น
                  </span>
                </>
              ) : (
                <span>
                  ส่งข้อความเพื่อดูค่าดิน ตัวคูณราคา และค่าไฟฟ้าเบื้องต้น
                </span>
              )}
              <span className="brief-choice-source">
                แบบร่าง · รอวิศวกรตรวจ
              </span>
            </div>
            {briefPresetGroups.map((group) => (
              <div key={group.label} role="group" aria-label={group.label}>
                <span className="brief-preset-label" aria-hidden="true">
                  {group.label}
                </span>
                {group.options.some((option) =>
                  draftLines.includes(option.text),
                ) && <span className="brief-choice-source">ผู้ใช้เลือก</span>}
                {group.options.map((preset) => (
                  <button
                    key={preset.text}
                    type="button"
                    className="brief-preset-chip"
                    aria-pressed={draftLines.includes(preset.text)}
                    disabled={isPending}
                    onClick={() => handlePresetClick(group, preset.text)}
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
        runConflict={runConflict}
      />
    </div>
  );
};
