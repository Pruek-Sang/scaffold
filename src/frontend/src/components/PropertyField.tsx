import * as TooltipPrimitive from "@radix-ui/react-tooltip";
import {
  AlertCircle,
  Calculator,
  Check,
  Lock,
  Sparkles,
  type LucideIcon,
} from "lucide-react";
import * as React from "react";

type ClassValue = string | false | null | undefined;

function cn(...classes: ClassValue[]): string {
  return classes.filter(Boolean).join(" ");
}

const Input = React.forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement>
>(({ className, type = "text", ...props }, ref) => (
  <input
    ref={ref}
    type={type}
    className={cn(
      "flex h-8 w-full rounded-md border border-input bg-background px-2.5 py-1 text-sm text-foreground shadow-sm transition-colors",
      "placeholder:text-muted-foreground",
      "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1",
      "disabled:cursor-not-allowed disabled:opacity-50",
      type === "checkbox" &&
        "h-4 w-4 shrink-0 rounded border-border px-0 py-0 accent-foreground shadow-none",
      className,
    )}
    {...props}
  />
));
Input.displayName = "Input";

const Label = React.forwardRef<
  HTMLLabelElement,
  React.LabelHTMLAttributes<HTMLLabelElement>
>(({ className, ...props }, ref) => (
  <label
    ref={ref}
    className={cn(
      "text-xs font-medium leading-none text-muted-foreground",
      className,
    )}
    {...props}
  />
));
Label.displayName = "Label";

const TooltipProvider = TooltipPrimitive.Provider;
const Tooltip = TooltipPrimitive.Root;
const TooltipTrigger = TooltipPrimitive.Trigger;

const TooltipContent = React.forwardRef<
  React.ElementRef<typeof TooltipPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof TooltipPrimitive.Content>
>(({ className, sideOffset = 6, ...props }, ref) => (
  <TooltipPrimitive.Portal>
    <TooltipPrimitive.Content
      ref={ref}
      sideOffset={sideOffset}
      className={cn(
        "z-50 max-w-72 rounded-md border border-border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md",
        "data-[state=closed]:animate-out data-[state=open]:animate-in",
        className,
      )}
      {...props}
    />
  </TooltipPrimitive.Portal>
));
TooltipContent.displayName = TooltipPrimitive.Content.displayName;

export type PropertyValue = string | number | boolean;

export type PropertyStatus =
  | "confirmed"
  | "default"
  | "unknown"
  | "engineer_only"
  | "calculated"
  | "needs_data"
  | "inferred"
  | "preliminary"
  | "verified";

export type PropertySource =
  | "user"
  | "system_default"
  | "type_catalog"
  | "calculation"
  | "engineer";

export interface Property<T extends PropertyValue> {
  value: T;
  status: PropertyStatus;
  source: PropertySource;
  confidence: number;
  last_modified?: Date | string;
  modified_by?: string;
}

interface PropertyFieldBaseProps<T extends PropertyValue> {
  id?: string;
  label: string;
  property: Property<T>;
  unit?: string;
  disabled?: boolean;
  className?: string;
  inputClassName?: string;
  readOnlyClassName?: string;
  formatValue?: (value: T) => string;
  parseValue?: (value: string) => T;
  onBlur?: React.FocusEventHandler<HTMLInputElement>;
}

interface EditablePropertyFieldProps<
  T extends PropertyValue,
> extends PropertyFieldBaseProps<T> {
  editable: true;
  onChange: (value: T) => void;
}

interface ReadOnlyPropertyFieldProps<
  T extends PropertyValue,
> extends PropertyFieldBaseProps<T> {
  editable?: false;
  onChange?: never;
}

export type PropertyFieldProps<T extends PropertyValue> =
  | EditablePropertyFieldProps<T>
  | ReadOnlyPropertyFieldProps<T>;

interface StatusMeta {
  label: string;
  toneClassName: string;
  Icon: LucideIcon;
}

const PROPERTY_STATUS_META: Record<PropertyStatus, StatusMeta> = {
  confirmed: {
    label: "Confirmed",
    toneClassName: "border-emerald-200 bg-emerald-50 text-emerald-700",
    Icon: Check,
  },
  default: {
    label: "Default",
    toneClassName: "border-amber-200 bg-amber-50 text-amber-700",
    Icon: Sparkles,
  },
  unknown: {
    label: "Unknown",
    toneClassName: "border-red-200 bg-red-50 text-red-700",
    Icon: AlertCircle,
  },
  engineer_only: {
    label: "Engineer review",
    toneClassName: "border-purple-200 bg-purple-50 text-purple-700",
    Icon: Lock,
  },
  calculated: {
    label: "Calculated",
    toneClassName: "border-blue-200 bg-blue-50 text-blue-700",
    Icon: Calculator,
  },
  needs_data: {
    label: "Missing",
    toneClassName: "border-red-200 bg-red-50 text-red-700",
    Icon: AlertCircle,
  },
  inferred: {
    label: "Inferred",
    toneClassName: "border-amber-200 bg-amber-50 text-amber-700",
    Icon: Sparkles,
  },
  preliminary: {
    label: "Preliminary",
    toneClassName: "border-blue-200 bg-blue-50 text-blue-700",
    Icon: Calculator,
  },
  verified: {
    label: "Verified",
    toneClassName: "border-emerald-200 bg-emerald-50 text-emerald-700",
    Icon: Check,
  },
};

const PROPERTY_SOURCE_LABELS: Record<PropertySource, string> = {
  user: "User",
  system_default: "System default",
  type_catalog: "Type catalog",
  calculation: "Calculation",
  engineer: "Engineer",
};

function clampConfidence(confidence: number): number {
  if (!Number.isFinite(confidence)) {
    return 0;
  }

  return Math.min(1, Math.max(0, confidence));
}

function getInputType(value: PropertyValue): React.HTMLInputTypeAttribute {
  if (typeof value === "number") {
    return "number";
  }

  if (typeof value === "boolean") {
    return "checkbox";
  }

  return "text";
}

function formatDefaultValue<T extends PropertyValue>(value: T): string {
  if (typeof value === "boolean") {
    return value ? "Yes" : "No";
  }

  return String(value);
}

function parseDefaultValue<T extends PropertyValue>(
  rawValue: string,
  currentValue: T,
  checked: boolean,
): T {
  if (typeof currentValue === "boolean") {
    return checked as T;
  }

  if (typeof currentValue === "number") {
    return Number(rawValue) as T;
  }

  return rawValue as T;
}

function getStatusDescription<T extends PropertyValue>(
  property: Property<T>,
): string {
  const confidence = Math.round(clampConfidence(property.confidence) * 100);
  return `${PROPERTY_STATUS_META[property.status].label}. Source: ${
    PROPERTY_SOURCE_LABELS[property.source]
  }. Confidence: ${confidence}%.`;
}

export function PropertyField<T extends PropertyValue>({
  id,
  label,
  property,
  unit,
  editable = false,
  disabled = false,
  className,
  inputClassName,
  readOnlyClassName,
  formatValue = formatDefaultValue,
  parseValue,
  onChange,
  onBlur,
}: PropertyFieldProps<T>) {
  const generatedId = React.useId();
  const fieldId = id ?? generatedId;
  const labelId = `${fieldId}-label`;
  const tooltipId = `${fieldId}-status`;
  const descriptionId = `${fieldId}-description`;
  const statusMeta = PROPERTY_STATUS_META[property.status];
  const StatusIcon = statusMeta.Icon;
  const confidence = Math.round(clampConfidence(property.confidence) * 100);
  const renderedValue = formatValue(property.value);
  const inputType = getInputType(property.value);
  const isBoolean = typeof property.value === "boolean";
  const isNumber = typeof property.value === "number";
  const isEditable =
    editable && !disabled && property.status !== "engineer_only";
  const [draftValue, setDraftValue] = React.useState(renderedValue);

  React.useEffect(() => {
    setDraftValue(renderedValue);
  }, [renderedValue]);

  const handleChange = React.useCallback(
    (event: React.ChangeEvent<HTMLInputElement>) => {
      if (!isEditable || !onChange) {
        return;
      }

      if (isBoolean) {
        onChange(
          parseDefaultValue("", property.value, event.currentTarget.checked),
        );
        return;
      }

      const rawValue = event.currentTarget.value;
      setDraftValue(rawValue);

      if (isNumber && !parseValue) {
        const nextNumber = Number(rawValue);
        if (rawValue.trim() === "" || !Number.isFinite(nextNumber)) {
          return;
        }

        onChange(nextNumber as T);
        return;
      }

      const nextValue = parseValue
        ? parseValue(rawValue)
        : parseDefaultValue(rawValue, property.value, false);

      onChange(nextValue);
    },
    [isBoolean, isEditable, isNumber, onChange, parseValue, property.value],
  );

  const handleBlur = React.useCallback(
    (event: React.FocusEvent<HTMLInputElement>) => {
      if (isNumber) {
        const nextNumber = Number(event.currentTarget.value);
        if (
          event.currentTarget.value.trim() === "" ||
          !Number.isFinite(nextNumber)
        ) {
          setDraftValue(renderedValue);
        }
      }

      onBlur?.(event);
    },
    [isNumber, onBlur, renderedValue],
  );

  return (
    <div
      className={cn(
        "grid grid-cols-[6.5rem_minmax(0,1fr)] items-center gap-2 py-1.5",
        className,
      )}
    >
      {isEditable ? (
        <Label id={labelId} htmlFor={fieldId} className="truncate">
          {label}
        </Label>
      ) : (
        <span
          id={labelId}
          className="truncate text-xs font-medium leading-none text-muted-foreground"
        >
          {label}
        </span>
      )}

      <div className="flex min-w-0 items-center gap-2">
        {isEditable ? (
          <div
            className={cn(
              "flex min-w-0 flex-1 items-center gap-2",
              isBoolean && "justify-start",
            )}
          >
            <Input
              id={fieldId}
              type={inputType}
              value={
                isBoolean ? undefined : isNumber ? draftValue : renderedValue
              }
              checked={isBoolean ? Boolean(property.value) : undefined}
              aria-labelledby={labelId}
              aria-describedby={descriptionId}
              disabled={disabled}
              onChange={handleChange}
              onBlur={handleBlur}
              className={cn(
                property.status === "default" && "text-muted-foreground italic",
                property.status === "unknown" && "border-red-300 text-red-700",
                property.status === "calculated" &&
                  "border-blue-200 text-blue-700",
                inputClassName,
              )}
            />
            {unit && !isBoolean ? (
              <span className="shrink-0 font-mono text-xs text-muted-foreground">
                {unit}
              </span>
            ) : null}
          </div>
        ) : (
          <span
            id={fieldId}
            role="text"
            aria-labelledby={labelId}
            aria-describedby={descriptionId}
            className={cn(
              "min-w-0 flex-1 truncate text-sm text-foreground",
              property.status === "default" && "text-muted-foreground italic",
              property.status === "unknown" && "text-red-700",
              property.status === "engineer_only" && "text-purple-700",
              property.status === "calculated" && "text-blue-700",
              readOnlyClassName,
            )}
          >
            {renderedValue}
            {unit && !isBoolean ? (
              <span className="ml-1 font-mono text-xs text-muted-foreground">
                {unit}
              </span>
            ) : null}
          </span>
        )}

        <span id={descriptionId} className="sr-only">
          {getStatusDescription(property)}
        </span>

        <TooltipProvider delayDuration={150}>
          <Tooltip>
            <TooltipTrigger asChild>
              <button
                id={tooltipId}
                type="button"
                className={cn(
                  "inline-flex h-6 w-6 shrink-0 items-center justify-center rounded border transition-colors",
                  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1",
                  statusMeta.toneClassName,
                )}
                aria-label={getStatusDescription(property)}
              >
                <StatusIcon aria-hidden="true" className="h-3.5 w-3.5" />
              </button>
            </TooltipTrigger>
            <TooltipContent side="top" align="end">
              <div className="space-y-1">
                <p className="font-medium">{statusMeta.label}</p>
                <p>Source: {PROPERTY_SOURCE_LABELS[property.source]}</p>
                <p>Confidence: {confidence}%</p>
                {property.modified_by ? (
                  <p>Modified by: {property.modified_by}</p>
                ) : null}
              </div>
            </TooltipContent>
          </Tooltip>
        </TooltipProvider>
      </div>
    </div>
  );
}
