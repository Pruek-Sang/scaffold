import {
  AlertCircle,
  CheckCircle2,
  HelpCircle,
  SlidersHorizontal,
} from "lucide-react";
import type { FC } from "react";

import type {
  ExtractedProperty,
  PropertyDiscipline,
  PropertyStatus,
} from "./types";
import {
  DISCIPLINE_COLORS,
  DISCIPLINE_LABELS,
  PROPERTY_STATUS_LABELS,
} from "./types";

function cn(...classes: (string | false | null | undefined)[]): string {
  return classes.filter(Boolean).join(" ");
}

function capitalise(str: string): string {
  return str.charAt(0).toUpperCase() + str.slice(1);
}

const STATUS_ICONS: Record<PropertyStatus, typeof CheckCircle2> = {
  system_default: HelpCircle,
  user_provided: CheckCircle2,
  engineer_override: CheckCircle2,
  assumption: AlertCircle,
};

const STATUS_ICON_COLORS: Record<PropertyStatus, string> = {
  system_default: "text-amber-400",
  user_provided: "text-emerald-400",
  engineer_override: "text-purple-400",
  assumption: "text-slate-400",
};

const STATUS_BADGE_COLORS: Record<PropertyStatus, string> = {
  system_default: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  user_provided: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  engineer_override: "border-purple-500/30 bg-purple-500/10 text-purple-300",
  assumption: "border-slate-500/30 bg-slate-500/10 text-slate-400",
};

interface PropertyPanelProps {
  properties: ExtractedProperty[];
  unresolvedFields: string[];
  specGenerated: boolean;
  specId: string | null;
  isReady: boolean;
  onConfirmAll: () => void;
  onPropertyClick?: (property: ExtractedProperty) => void;
  mobile?: boolean;
}

export const PropertyPanel: FC<PropertyPanelProps> = ({
  properties,
  unresolvedFields,
  specGenerated,
  specId,
  isReady,
  onConfirmAll,
  onPropertyClick,
  mobile,
}) => {
  const grouped = groupByDiscipline(properties);
  const disciplines = Object.keys(grouped) as PropertyDiscipline[];

  return (
    <div
      className={cn(
        "flex h-full flex-col",
        mobile
          ? ""
          : "overflow-y-auto",
      )}
      role="complementary"
      aria-label="แผงคุณสมบัติของอาคาร"
    >
      {/* Header */}
      <div className="flex items-center justify-between border-b border-slate-700 px-4 py-3">
        <div>
          <p className="text-[11px] font-semibold uppercase text-emerald-500">
            Properties
          </p>
          <h2 className="text-sm font-bold text-gray-100">
            ค่าพารามิเตอร์อาคาร
          </h2>
        </div>
        {specGenerated && specId ? (
          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/15 px-2.5 py-0.5 text-[11px] font-medium text-emerald-300">
            LOD 100 Draft
          </span>
        ) : null}
      </div>

      {/* Unresolved fields warning */}
      {unresolvedFields.length > 0 ? (
        <div className="mx-4 mt-3 rounded-lg border border-amber-500/20 bg-amber-500/5 p-3">
          <div className="flex items-start gap-2">
            <HelpCircle
              aria-hidden="true"
              className="mt-0.5 h-4 w-4 shrink-0 text-amber-400"
            />
            <div>
              <p className="text-xs font-semibold text-amber-300">
                รอรอการยืนยัน {unresolvedFields.length} รายการ
              </p>
              <ul className="mt-1 list-inside list-disc space-y-0.5">
                {unresolvedFields.map((field) => (
                  <li
                    key={field}
                    className="text-[11px] text-amber-400/70"
                  >
                    {capitalise(field)}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      ) : null}

      {/* Discipline groups */}
      <div className={cn("flex-1 space-y-3", mobile ? "p-4" : "p-4")}>
        {disciplines.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-8 text-center">
            <SlidersHorizontal
              aria-hidden="true"
              className="mb-2 h-6 w-6 text-slate-600"
            />
            <p className="text-xs text-slate-500">
              ยังไม่มีค่าพารามิเตอร์
            </p>
            <p className="text-[11px] text-slate-600">
              พิมพ์รายละเอียดอาคารเพื่อเริ่มต้น
            </p>
          </div>
        ) : (
          disciplines.map((discipline) => (
            <DisciplineGroup
              key={discipline}
              discipline={discipline}
              properties={grouped[discipline]!}
              onPropertyClick={onPropertyClick}
            />
          ))
        )}
      </div>

      {/* Confirm all button */}
      <div className="border-t border-slate-700 px-4 py-3">
        <button
          type="button"
          onClick={onConfirmAll}
          disabled={isReady}
          className={cn(
            "flex w-full items-center justify-center gap-2 rounded-lg px-4 py-2.5 text-sm font-bold transition-colors",
            isReady
              ? "bg-emerald-600/30 text-emerald-400/50 cursor-not-allowed"
              : "bg-emerald-600 text-white hover:bg-emerald-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500",
          )}
          aria-label="ยืนยันค่าทั้งหมด"
        >
          <CheckCircle2 aria-hidden="true" className="h-4 w-4" />
          {isReady ? "ยืนยันแล้ว" : "ยืนยันค่าทั้งหมด"}
        </button>
      </div>
    </div>
  );
};

/* ─── Discipline Group ─── */

interface DisciplineGroupProps {
  discipline: PropertyDiscipline;
  properties: ExtractedProperty[];
  onPropertyClick?: (property: ExtractedProperty) => void;
}

const DisciplineGroup: FC<DisciplineGroupProps> = ({
  discipline,
  properties,
  onPropertyClick,
}) => {
  return (
    <section
      className="rounded-lg border border-slate-700/60 bg-slate-800/40"
      aria-label={DISCIPLINE_LABELS[discipline]}
    >
      <div
        className={cn(
          "flex items-center gap-2 border-b border-slate-700/40 px-3 py-2",
          DISCIPLINE_COLORS[discipline].split(" ")[0],
        )}
      >
        <span
          className={cn(
            "h-2 w-2 rounded-full",
            discipline === "arch" && "bg-blue-400",
            discipline === "elec" && "bg-amber-400",
            discipline === "sanitary" && "bg-cyan-400",
            discipline === "civil" && "bg-stone-400",
            discipline === "legal" && "bg-purple-400",
          )}
          aria-hidden="true"
        />
        <span className="text-xs font-bold text-gray-200">
          {DISCIPLINE_LABELS[discipline]}
        </span>
        <span className="ml-auto text-[10px] font-mono text-slate-500">
          {properties.length}
        </span>
      </div>
      <div className="divide-y divide-slate-700/30">
        {properties.map((prop) => {
          const StatusIcon = STATUS_ICONS[prop.status];
          const statusIconColor = STATUS_ICON_COLORS[prop.status];
          const statusBadge = STATUS_BADGE_COLORS[prop.status];

          return (
            <button
              key={prop.id}
              type="button"
              onClick={() => onPropertyClick?.(prop)}
              className="flex w-full items-center gap-2 px-3 py-2 text-left transition-colors hover:bg-slate-700/30 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-inset focus-visible:ring-emerald-500"
              aria-label={`${prop.label}: ${prop.value}${prop.unit}`}
            >
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs text-slate-400">
                  {prop.label}
                </p>
                <p className="truncate text-sm font-semibold text-gray-100">
                  {prop.value}
                  {prop.unit ? (
                    <span className="ml-1 text-[11px] font-mono text-slate-500">
                      {prop.unit}
                    </span>
                  ) : null}
                </p>
              </div>
              <div className="flex shrink-0 items-center gap-1.5">
                <span
                  className={cn(
                    "rounded-full border px-1.5 py-0.5 text-[10px] font-medium",
                    statusBadge,
                  )}
                >
                  {PROPERTY_STATUS_LABELS[prop.status]}
                </span>
                <StatusIcon
                  aria-hidden="true"
                  className={cn("h-3.5 w-3.5", statusIconColor)}
                />
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
};

/* ─── Helpers ─── */

function groupByDiscipline(
  properties: ExtractedProperty[],
): Partial<Record<PropertyDiscipline, ExtractedProperty[]>> {
  const grouped: Partial<Record<PropertyDiscipline, ExtractedProperty[]>> = {};
  for (const prop of properties) {
    if (!grouped[prop.discipline]) {
      grouped[prop.discipline] = [];
    }
    grouped[prop.discipline]!.push(prop);
  }
  return grouped;
}
