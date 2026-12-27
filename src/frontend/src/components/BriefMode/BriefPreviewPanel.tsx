import { ArrowRight, ShieldCheck, SlidersHorizontal } from "lucide-react";
import type { FC } from "react";

import { draftRegions, type DraftRegion } from "../../services/scaffoldApi";
import type { ExtractedProperty } from "./types";
import type { RunConflictCode } from "./useBriefConversation";
import type { BriefStats } from "./briefMappingAdapter";
import { BriefColumnPicker } from "./BriefColumnPicker";
import type { ColumnGridId } from "./BriefColumnPicker";
import { LiveStatsPanel } from "./LiveStatsPanel";
import { MiniFloorPlan } from "./MiniFloorPlan";
import { PropertyPanel } from "./PropertyPanel";

interface BriefPreviewPanelProps {
  stats: BriefStats;
  isPending: boolean;
  properties: ExtractedProperty[];
  latestUnresolvedLabels: string[];
  latestSpec: { generated: boolean; specId: string | null };
  isReadyForCanvas: boolean;
  canvasHref: string;
  onConfirmAll: () => void;
  onFocusInput: () => void;
  onPropertyEdit?: (property: ExtractedProperty, newValue: string) => void;
  onColumnSelectionApply?: (
    briefInstruction: string,
    selectedIds: ColumnGridId[],
  ) => void;
  region?: DraftRegion;
  onRegionChange?: (region: DraftRegion) => void;
  onRunDesignModel: () => void;
  onEngineerReview?: () => void;
  isEditing?: boolean;
  isRunningDesignModel?: boolean;
  designRunError?: string | null;
  runConflict?: RunConflictCode | null;
  userRole?: string;
}

export const BriefPreviewPanel: FC<BriefPreviewPanelProps> = ({
  stats,
  isPending,
  properties,
  latestUnresolvedLabels,
  latestSpec,
  isReadyForCanvas,
  canvasHref,
  onConfirmAll,
  onFocusInput,
  onPropertyEdit,
  onColumnSelectionApply,
  region,
  onRegionChange,
  onRunDesignModel,
  onEngineerReview,
  isEditing = false,
  isRunningDesignModel = false,
  designRunError = null,
  runConflict = null,
  userRole = "",
}) => {
  const canRunDesignModel = latestSpec.generated && Boolean(latestSpec.specId);
  const superseded = runConflict === "SPEC_REVISION_SUPERSEDED";
  const designModelHintId = "brief-design-model-hint";
  // A generated preliminary spec clears the list of blocking questions.
  // Its saved properties still record site unknowns and pending review.
  const engineerReview = latestSpec.generated
    ? properties.find(
        (item) =>
          item.group === "unresolved" &&
          item.id === "engineer_default_confirmation",
      )
    : undefined;
  const inputs = properties.filter((item) => item !== engineerReview);
  const missingInputs = latestSpec.generated
    ? inputs
        .filter((item) => item.group === "unresolved")
        .map((item) => item.label)
    : latestUnresolvedLabels;

  return (
    <aside className="brief-preview-column" aria-label="Live BIM preview">
      <LiveStatsPanel
        stats={stats}
        latestSpec={latestSpec}
        unresolvedCount={missingInputs.length}
      />
      <MiniFloorPlan stats={stats} isPending={isPending} />
      <BriefColumnPicker
        floorCount={stats.floorCount}
        isPending={isPending}
        onApplySelection={onColumnSelectionApply}
      />
      <PropertyPanel
        properties={inputs}
        unresolvedFields={missingInputs}
        engineerReviewPending={Boolean(engineerReview)}
        specGenerated={latestSpec.generated}
        specId={latestSpec.specId}
        isReady={latestSpec.generated}
        onConfirmAll={onConfirmAll}
        onPropertyEdit={onPropertyEdit}
        isEditing={isEditing}
        userRole={userRole}
      />
      <div className="brief-action-card" aria-label="Brief next actions">
        <a
          className={
            isReadyForCanvas
              ? "brief-primary-link"
              : "brief-primary-link disabled"
          }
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
          onClick={onFocusInput}
        >
          <SlidersHorizontal aria-hidden="true" size={15} />
          Adjust parameters
        </button>
        {onRegionChange && (
          <label className="brief-region">
            ภูมิภาคที่ปลูกบ้าน
            <select
              value={region}
              disabled={isRunningDesignModel || isEditing}
              onChange={(event) =>
                onRegionChange(event.target.value as DraftRegion)
              }
            >
              {Object.entries(draftRegions).map(([code, label]) => (
                <option key={code} value={code}>
                  {label}
                </option>
              ))}
            </select>
            <span>
              ใช้ค่าดินและราคาอ้างอิงในแบบร่าง เปลี่ยนภาคแล้วกดคำนวณใหม่ได้
            </span>
          </label>
        )}
        {!canRunDesignModel ? (
          <p id={designModelHintId} className="brief-action-hint">
            Generate a spec before running the design model or opening engineer
            review.
          </p>
        ) : null}
        <button
          type="button"
          className="brief-secondary-action"
          disabled={!canRunDesignModel || isRunningDesignModel || superseded}
          data-testid="brief-run-design-model-button"
          aria-busy={isRunningDesignModel ? "true" : undefined}
          aria-describedby={!canRunDesignModel ? designModelHintId : undefined}
          title={
            superseded
              ? "มีรุ่นใหม่กว่าแล้ว ส่งข้อมูลใหม่ก่อนคำนวณ"
              : canRunDesignModel
                ? "Run the current spec through the design model calculators"
                : "Generate a spec before running the design model"
          }
          onClick={() => {
            if (canRunDesignModel) {
              onRunDesignModel();
            }
          }}
        >
          <ShieldCheck aria-hidden="true" size={15} />
          {isRunningDesignModel ? "กำลังคำนวณ…" : "คำนวณแบบร่าง"}
        </button>
        <button
          type="button"
          className="brief-secondary-action"
          disabled={!latestSpec.generated}
          data-testid="brief-engineer-review-button"
          title={
            latestSpec.generated
              ? "Open the engineer review page for this project"
              : "Generate a spec before opening engineer review"
          }
          onClick={() => {
            if (latestSpec.generated && onEngineerReview) {
              onEngineerReview();
            }
          }}
        >
          <ShieldCheck aria-hidden="true" size={15} />
          Open engineer review
        </button>
        {designRunError ? (
          <p className="auth-error" role="alert">
            {designRunError}
          </p>
        ) : null}
        {/* A new tab keeps the unsent text and values of this page. */}
        {runConflict ? (
          <a
            className="brief-secondary-action"
            href={canvasHref}
            target="_blank"
            rel="noreferrer"
          >
            เปิดรุ่นปัจจุบันในแท็บใหม่
          </a>
        ) : null}
      </div>
    </aside>
  );
};
