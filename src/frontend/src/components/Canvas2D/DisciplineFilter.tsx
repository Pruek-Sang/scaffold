import type { DisciplineFilter } from "./types";
import { DISCIPLINE_COLORS } from "./types";

interface DisciplineFilterProps {
  activeFilter: DisciplineFilter;
  onFilterChange: (filter: DisciplineFilter) => void;
}

/**
 * DisciplineFilter — toggle buttons for filtering canvas layers by discipline.
 * Architecture, Electrical, Sanitary, Civil, or All.
 */
const FILTER_OPTIONS: { value: DisciplineFilter; label: string }[] = [
  { value: "all", label: "ทั้งหมด" },
  { value: "architecture", label: "สถาปัตยกรรม" },
  { value: "electrical", label: "ไฟฟ้า" },
  { value: "sanitary", label: "สุขาภิบาล" },
  { value: "civil", label: "โครงสร้าง" },
];

export default function DisciplineFilter({
  activeFilter,
  onFilterChange,
}: DisciplineFilterProps) {
  return (
    <div
      style={{
        display: "flex",
        gap: "4px",
        flexWrap: "wrap",
        padding: "0 0 8px 0",
      }}
    >
      {FILTER_OPTIONS.map((opt) => {
        const isActive = activeFilter === opt.value;
        const color =
          opt.value === "all"
            ? "var(--text-soft, #c5ccd6)"
            : DISCIPLINE_COLORS[opt.value as keyof typeof DISCIPLINE_COLORS];

        return (
          <button
            key={opt.value}
            type="button"
            onClick={() => onFilterChange(opt.value)}
            style={{
              padding: "4px 10px",
              border: `1px solid ${isActive ? color : "var(--line, #2b313c)"}`,
              borderRadius: "999px",
              background: isActive
                ? `${color}1A`
                : "transparent",
              color: isActive ? color : "var(--muted, #8b95a3)",
              cursor: "pointer",
              fontFamily: "JetBrains Mono, monospace",
              fontSize: "10px",
              fontWeight: 700,
              whiteSpace: "nowrap",
            }}
          >
            {opt.label}
          </button>
        );
      })}
    </div>
  );
}
