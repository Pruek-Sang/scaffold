import {
  AlertCircle,
  Calculator,
  CheckCircle2,
  HelpCircle,
  Lock,
  Pencil,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import type { ChangeEvent, FC, KeyboardEvent } from "react";
import { useCallback, useRef, useState } from "react";

import type { ExtractedProperty, PropertyGroup, PropertyStatus } from "./types";
import { PROPERTY_GROUP_LABELS, PROPERTY_STATUS_LABELS } from "./types";

import { isEngineerOnlyField } from "./engineerFields";

const STATUS_ICONS: Record<PropertyStatus, typeof CheckCircle2> = {
  system_default: HelpCircle,
  user_provided: CheckCircle2,
  engineer_override: CheckCircle2,
  assumption: AlertCircle,
  needs_data: AlertCircle,
  inferred: Sparkles,
  preliminary: Calculator,
  verified: CheckCircle2,
};

const GROUP_ORDER: PropertyGroup[] = [
  "program",
  "site",
  "budget",
  "catalog",
  "defaults",
  "unresolved",
  "other",
];

interface PropertyPanelProps {
  properties: ExtractedProperty[];
  unresolvedFields: string[];
  engineerReviewPending?: boolean;
  specGenerated: boolean;
  specId: string | null;
  isReady: boolean;
  onConfirmAll: () => void;
  onPropertyClick?: (property: ExtractedProperty) => void;
  onPropertyEdit?: (property: ExtractedProperty, newValue: string) => void;
  isEditing?: boolean;
  userRole?: string;
}

export const PropertyPanel: FC<PropertyPanelProps> = ({
  properties,
  unresolvedFields,
  engineerReviewPending,
  specGenerated,
  specId,
  isReady,
  onConfirmAll,
  onPropertyClick,
  onPropertyEdit,
  isEditing = false,
  userRole = "",
}) => {
  const [editingId, setEditingId] = useState<string | null>(null);

  const handleStartEdit = useCallback(
    (property: ExtractedProperty) => {
      if (onPropertyEdit && !isEngineerOnlyField(property.id, userRole)) {
        setEditingId(property.id);
      }
    },
    [onPropertyEdit, userRole],
  );

  const handleFinishEdit = useCallback(
    (property: ExtractedProperty, newValue: string) => {
      setEditingId(null);
      if (newValue !== property.value) {
        onPropertyEdit?.(property, newValue);
      }
    },
    [onPropertyEdit],
  );

  const handleCancelEdit = useCallback(() => {
    setEditingId(null);
  }, []);

  const grouped = groupByGroup(properties);
  const visibleGroups = GROUP_ORDER.filter((group) => grouped[group]?.length);

  return (
    <div className="brief-parameter-panel" aria-label="BIM parameters">
      <header className="brief-panel-heading">
        <div>
          <p className="eyebrow">Parameters</p>
          <h2>BIM values understood so far</h2>
        </div>
        {specGenerated && specId ? (
          <span className="brief-lod-badge">LOD 200-300 Draft</span>
        ) : (
          <span className="brief-lod-badge muted">Preliminary</span>
        )}
      </header>

      {engineerReviewPending && (
        <section className="brief-warning-card" aria-label="Engineering review">
          <AlertCircle aria-hidden="true" size={16} />
          <strong>Engineering defaults pending engineer review</strong>
        </section>
      )}

      {unresolvedFields.length > 0 ? (
        <section className="brief-warning-card" aria-label="Missing inputs">
          <HelpCircle aria-hidden="true" size={16} />
          <div>
            <strong>
              {unresolvedFields.length} inputs still need confirmation
            </strong>
            <p>{unresolvedFields.slice(0, 4).join(", ")}</p>
          </div>
        </section>
      ) : null}

      <div className="brief-parameter-groups">
        {visibleGroups.length === 0 ? (
          <div className="brief-empty-state">
            <SlidersHorizontal aria-hidden="true" size={24} />
            <strong>No BIM parameters yet</strong>
            <p>
              Describe the house brief to extract floors, rooms, land, budget,
              and catalog matches.
            </p>
          </div>
        ) : (
          visibleGroups.map((group) => (
            <section
              key={group}
              className="brief-parameter-group"
              aria-label={PROPERTY_GROUP_LABELS[group]}
            >
              <div className="brief-parameter-group-title">
                <span>{PROPERTY_GROUP_LABELS[group]}</span>
                <small>{grouped[group]?.length ?? 0}</small>
              </div>
              <div className="brief-parameter-list">
                {grouped[group]?.map((property) => {
                  const isEditingThis = editingId === property.id;
                  const isLocked =
                    specGenerated && isEngineerOnlyField(property.id, userRole);
                  return (
                    <PropertyRow
                      key={property.id}
                      property={property}
                      isEditing={isEditingThis}
                      isProcessing={isEditingThis && isEditing}
                      isLocked={isLocked}
                      specGenerated={specGenerated}
                      onPropertyClick={onPropertyClick}
                      onStartEdit={handleStartEdit}
                      onFinishEdit={handleFinishEdit}
                      onCancelEdit={handleCancelEdit}
                    />
                  );
                })}
              </div>
            </section>
          ))
        )}
      </div>

      <footer className="brief-parameter-actions">
        <button
          type="button"
          className="brief-confirm-button"
          disabled={isReady}
          onClick={onConfirmAll}
        >
          <CheckCircle2 aria-hidden="true" size={16} />
          {isReady ? "Draft generated" : "Confirm all values"}
        </button>
      </footer>
    </div>
  );
};

function PropertyRow({
  property,
  isEditing,
  isProcessing,
  isLocked,
  specGenerated,
  onPropertyClick,
  onStartEdit,
  onFinishEdit,
  onCancelEdit,
}: {
  property: ExtractedProperty;
  isEditing: boolean;
  isProcessing: boolean;
  isLocked: boolean;
  specGenerated: boolean;
  onPropertyClick?: (property: ExtractedProperty) => void;
  onStartEdit: (property: ExtractedProperty) => void;
  onFinishEdit: (property: ExtractedProperty, newValue: string) => void;
  onCancelEdit: () => void;
}) {
  const StatusIcon = STATUS_ICONS[property.status];
  const [editValue, setEditValue] = useState(property.value);
  const inputRef = useRef<HTMLInputElement>(null);

  // Sync edit value when property changes externally
  if (!isEditing && editValue !== property.value) {
    setEditValue(property.value);
  }

  const handleChange = useCallback((e: ChangeEvent<HTMLInputElement>) => {
    setEditValue(e.target.value);
  }, []);

  const handleKeyDown = useCallback(
    (e: KeyboardEvent<HTMLInputElement>) => {
      if (e.key === "Enter") {
        e.preventDefault();
        onFinishEdit(property, editValue);
      } else if (e.key === "Escape") {
        e.preventDefault();
        setEditValue(property.value);
        onCancelEdit();
      }
    },
    [property, editValue, onFinishEdit, onCancelEdit],
  );

  const handleBlur = useCallback(() => {
    onFinishEdit(property, editValue);
  }, [property, editValue, onFinishEdit]);

  const handleRowClick = useCallback(() => {
    if (isEditing || isLocked) {
      return;
    }
    if (specGenerated) {
      onStartEdit(property);
    } else {
      onPropertyClick?.(property);
    }
  }, [
    property,
    isEditing,
    isLocked,
    specGenerated,
    onStartEdit,
    onPropertyClick,
  ]);

  if (isEditing) {
    return (
      <div
        className="brief-property-row editing"
        data-status={property.status}
        data-testid="brief-property-row-editing"
      >
        <span className="brief-property-label">{property.label}</span>
        <span className="brief-property-value">
          <input
            ref={inputRef}
            type="text"
            className="brief-property-input"
            value={editValue}
            onChange={handleChange}
            onKeyDown={handleKeyDown}
            onBlur={handleBlur}
            autoFocus
            disabled={isProcessing}
            data-testid="brief-property-edit-input"
          />
          {property.unit ? <small>{property.unit}</small> : null}
        </span>
        <span className="brief-property-meta">
          {isProcessing ? (
            <small className="brief-editing-spinner">Saving...</small>
          ) : (
            <>
              <StatusIcon aria-hidden="true" size={13} />
              {PROPERTY_STATUS_LABELS[property.status]}
            </>
          )}
        </span>
        <span className="brief-property-confidence">
          {Math.round(property.confidenceScore * 100)}%
        </span>
      </div>
    );
  }

  return (
    <button
      type="button"
      className={`brief-property-row${isLocked ? " locked" : ""}`}
      data-status={property.status}
      data-testid="brief-property-row"
      onClick={handleRowClick}
    >
      <span className="brief-property-label">
        {property.label}
        {specGenerated && !isLocked ? (
          <Pencil aria-hidden="true" size={11} className="brief-edit-icon" />
        ) : null}
        {isLocked ? (
          <Lock aria-hidden="true" size={11} className="brief-lock-icon" />
        ) : null}
      </span>
      <span className="brief-property-value">
        {property.value}
        {property.unit ? <small>{property.unit}</small> : null}
      </span>
      <span className="brief-property-meta">
        <StatusIcon aria-hidden="true" size={13} />
        {PROPERTY_STATUS_LABELS[property.status]}
      </span>
      <span className="brief-property-confidence">
        {Math.round(property.confidenceScore * 100)}%
      </span>
    </button>
  );
}

function groupByGroup(
  properties: ExtractedProperty[],
): Partial<Record<PropertyGroup, ExtractedProperty[]>> {
  const grouped: Partial<Record<PropertyGroup, ExtractedProperty[]>> = {};
  for (const property of properties) {
    grouped[property.group] ??= [];
    grouped[property.group]?.push(property);
  }
  return grouped;
}
