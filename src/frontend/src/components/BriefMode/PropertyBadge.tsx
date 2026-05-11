import type { FC } from "react";

import { Check, HelpCircle, MinusCircle } from "lucide-react";

import type {
  ConfidenceLevel,
  ExtractedProperty,
  PropertyDiscipline,
} from "./types";
import { DISCIPLINE_COLORS, DISCIPLINE_ICON_LABELS } from "./types";

function cn(...classes: (string | false | null | undefined)[]): string {
  return classes.filter(Boolean).join(" ");
}

const CONFIDENCE_INDICATORS: Record<
  ConfidenceLevel,
  { icon: typeof Check; className: string }
> = {
  high: { icon: Check, className: "text-emerald-400" },
  medium: { icon: HelpCircle, className: "text-amber-400" },
  low: { icon: MinusCircle, className: "text-red-400" },
};

interface PropertyBadgeProps {
  property: ExtractedProperty;
  onClick?: (property: ExtractedProperty) => void;
}

export const PropertyBadge: FC<PropertyBadgeProps> = ({
  property,
  onClick,
}) => {
  const color = DISCIPLINE_COLORS[property.discipline];
  const IconIcon = CONFIDENCE_INDICATORS[property.confidence].icon;
  const iconLabel = DISCIPLINE_ICON_LABELS[property.discipline];

  return (
    <button
      type="button"
      onClick={() => onClick?.(property)}
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium transition-colors",
        "hover:brightness-125 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500",
        color,
        property.confidence === "low" && "border-dashed opacity-70",
        property.confidence === "medium" && "opacity-85",
      )}
      title={`${property.label}: ${property.value}${property.unit ? ` ${property.unit}` : ""}`}
      aria-label={`${property.discipline}: ${property.label} = ${property.value}${property.unit}`}
    >
      <span className="font-mono text-[10px] font-bold uppercase">
        {iconLabel}
      </span>
      <span className="max-w-[120px] truncate">
        {property.value}
        {property.unit ? (
          <span className="ml-0.5 font-mono text-[10px] opacity-70">
            {property.unit}
          </span>
        ) : null}
      </span>
      <IconIcon
        aria-hidden="true"
        className={cn(
          "h-3 w-3",
          CONFIDENCE_INDICATORS[property.confidence].className,
        )}
      />
    </button>
  );
};

export function disciplineColor(discipline: PropertyDiscipline): string {
  return DISCIPLINE_COLORS[discipline];
}
