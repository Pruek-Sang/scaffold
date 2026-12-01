import { useState } from "react";
import type { FC } from "react";

export type ColumnGridId = "C1" | "C2" | "C3" | "C4" | "C5" | "C6";

export interface ColumnGridNode {
  id: ColumnGridId;
  label: string;
  xPct: number;
  yPct: number;
}

const DEFAULT_GRID_NODES: ColumnGridNode[] = [
  { id: "C1", label: "Front-Left (C1)", xPct: 16, yPct: 78 },
  { id: "C2", label: "Front-Mid (C2)", xPct: 50, yPct: 78 },
  { id: "C3", label: "Front-Right (C3)", xPct: 84, yPct: 78 },
  { id: "C4", label: "Rear-Left (C4)", xPct: 16, yPct: 22 },
  { id: "C5", label: "Rear-Mid (C5)", xPct: 50, yPct: 22 },
  { id: "C6", label: "Rear-Right (C6)", xPct: 84, yPct: 22 },
];

export interface BriefColumnPickerProps {
  floorCount: number;
  isPending?: boolean;
  onApplySelection?: (
    briefInstruction: string,
    selectedIds: ColumnGridId[],
  ) => void;
}

/**
 * Interactive roof-column support picker for Brief Mode.
 *
 * Defaults to automatic preliminary placement so existing One-Brief -> New-Run
 * flows remain untouched unless the user explicitly taps column grid nodes.
 */
export const BriefColumnPicker: FC<BriefColumnPickerProps> = ({
  floorCount,
  isPending = false,
  onApplySelection,
}) => {
  const [mode, setMode] = useState<"auto" | "custom">("auto");
  const [selected, setSelected] = useState<ColumnGridId[]>([
    "C1",
    "C3",
    "C4",
    "C6",
  ]);

  if (!onApplySelection) {
    return null;
  }

  const toggleNode = (id: ColumnGridId) => {
    setMode("custom");
    setSelected((prev) => {
      if (prev.includes(id)) {
        // Keep at least 4 primary bearing columns for stable 2-row gable framing.
        return prev.length <= 4 ? prev : prev.filter((item) => item !== id);
      }
      return [...prev, id].sort();
    });
  };

  const handleApply = () => {
    const ids = mode === "auto" ? ([] as ColumnGridId[]) : [...selected].sort();
    const text =
      mode === "auto"
        ? "ใช้ตำแหน่งเสารับหลังคาแบบอัตโนมัติตามโครงสร้างเบื้องต้น (Level 2 auto column layout)"
        : `เลือกตำแหน่งหัวเสารับหลังคา ${ids.length} ต้น ที่จุดกริด ${ids.join(", ")} (ระดับชั้นบนสุดของบ้าน ${Math.max(1, Math.round(floorCount || 2))} ชั้น)`;
    onApplySelection(text, ids);
  };

  return (
    <section
      className="brief-mini-plan-card"
      data-testid="brief-column-picker"
      aria-label="Interactive roof support column picker"
    >
      <div className="brief-panel-heading">
        <div>
          <p className="eyebrow">Roof support heads</p>
          <h2>
            {mode === "auto"
              ? "Auto preliminary layout"
              : `${selected.length} columns picked`}
          </h2>
        </div>
        <button
          type="button"
          className="brief-secondary-action"
          data-testid="brief-column-picker-mode-toggle"
          disabled={isPending}
          onClick={() =>
            setMode((prev) => (prev === "auto" ? "custom" : "auto"))
          }
        >
          {mode === "auto" ? "Tap to pick" : "Reset auto"}
        </button>
      </div>

      {mode === "custom" ? (
        <div>
          <div
            role="group"
            aria-label="Tap grid nodes to toggle roof column heads"
            style={{
              position: "relative",
              width: "100%",
              height: 112,
              border: "1px dashed currentColor",
              borderRadius: 8,
              marginBlock: 8,
            }}
          >
            {DEFAULT_GRID_NODES.map((node) => {
              const active = selected.includes(node.id);
              return (
                <button
                  key={node.id}
                  type="button"
                  data-testid={`brief-col-node-${node.id}`}
                  aria-label={node.label}
                  aria-pressed={active}
                  disabled={isPending}
                  onClick={() => toggleNode(node.id)}
                  style={{
                    position: "absolute",
                    left: `${node.xPct}%`,
                    top: `${node.yPct}%`,
                    transform: "translate(-50%, -50%)",
                    minWidth: 34,
                    height: 26,
                    borderRadius: 6,
                    border: "1px solid currentColor",
                    background: active
                      ? "rgba(56, 189, 248, 0.35)"
                      : "transparent",
                    color: "inherit",
                    fontWeight: active ? 700 : 400,
                    cursor: "pointer",
                  }}
                >
                  {node.id}
                </button>
              );
            })}
          </div>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              gap: 8,
            }}
          >
            <small>Min 4 bearing columns · preliminary intent only</small>
            <button
              type="button"
              className="brief-secondary-action"
              data-testid="brief-column-picker-apply"
              disabled={isPending}
              onClick={handleApply}
            >
              Apply to Brief
            </button>
          </div>
        </div>
      ) : (
        <small>
          Automatic Level 2 column-head placement active (no manual override).
        </small>
      )}
    </section>
  );
};
