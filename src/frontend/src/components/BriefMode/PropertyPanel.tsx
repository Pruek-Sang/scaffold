import {
  AlertCircle,
  Calculator,
  CheckCircle2,
  HelpCircle,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import type { FC } from "react";

import type { ExtractedProperty, PropertyGroup, PropertyStatus } from "./types";
import { PROPERTY_GROUP_LABELS, PROPERTY_STATUS_LABELS } from "./types";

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
  specGenerated: boolean;
  specId: string | null;
  isReady: boolean;
  onConfirmAll: () => void;
  onPropertyClick?: (property: ExtractedProperty) => void;
}

export const PropertyPanel: FC<PropertyPanelProps> = ({
  properties,
  unresolvedFields,
  specGenerated,
  specId,
  isReady,
  onConfirmAll,
  onPropertyClick,
}) => {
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
          <span className="brief-lod-badge">LOD 100 Draft</span>
        ) : (
          <span className="brief-lod-badge muted">Preliminary</span>
        )}
      </header>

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
                {grouped[group]?.map((property) => (
                  <PropertyRow
                    key={property.id}
                    property={property}
                    onPropertyClick={onPropertyClick}
                  />
                ))}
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
          {isReady ? "Confirmed" : "Confirm all values"}
        </button>
      </footer>
    </div>
  );
};

function PropertyRow({
  property,
  onPropertyClick,
}: {
  property: ExtractedProperty;
  onPropertyClick?: (property: ExtractedProperty) => void;
}) {
  const StatusIcon = STATUS_ICONS[property.status];

  return (
    <button
      type="button"
      className="brief-property-row"
      data-status={property.status}
      data-testid="brief-property-row"
      onClick={() => onPropertyClick?.(property)}
    >
      <span className="brief-property-label">{property.label}</span>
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
