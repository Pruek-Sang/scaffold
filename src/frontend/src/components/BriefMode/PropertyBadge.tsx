import { Check, HelpCircle, MinusCircle } from "lucide-react";
import type { FC } from "react";

import type { ConfidenceLevel, ExtractedProperty } from "./types";
import { DISCIPLINE_ICON_LABELS } from "./types";

const CONFIDENCE_ICONS: Record<ConfidenceLevel, typeof Check> = {
  high: Check,
  medium: HelpCircle,
  low: MinusCircle,
};

interface PropertyBadgeProps {
  property: ExtractedProperty;
  onClick?: (property: ExtractedProperty) => void;
}

export const PropertyBadge: FC<PropertyBadgeProps> = ({
  property,
  onClick,
}) => {
  const ConfidenceIcon = CONFIDENCE_ICONS[property.confidence];

  return (
    <button
      type="button"
      className="brief-property-chip"
      data-confidence={property.confidence}
      data-discipline={property.discipline}
      data-property-value={property.value}
      data-testid="property-badge"
      title={`${property.label}: ${property.value}${property.unit ? ` ${property.unit}` : ""}`}
      aria-label={`${property.label}: ${property.value}${property.unit ? ` ${property.unit}` : ""}`}
      onClick={() => onClick?.(property)}
    >
      <span>{DISCIPLINE_ICON_LABELS[property.discipline]}</span>
      <strong>
        {property.value}
        {property.unit ? <small>{property.unit}</small> : null}
      </strong>
      <ConfidenceIcon aria-hidden="true" size={13} />
    </button>
  );
};
