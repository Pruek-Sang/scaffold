import { useRef } from "react";

import type { FloorLayoutDTO } from "./types";

interface FloorTabBarProps {
  floors: FloorLayoutDTO[];
  activeFloorIndex: number;
  onSelectFloor: (index: number) => void;
}

/**
 * FloorTabBar — horizontal tab bar for switching between floors.
 * Each tab shows floor name and room count.
 */
export default function FloorTabBar({
  floors,
  activeFloorIndex,
  onSelectFloor,
}: FloorTabBarProps) {
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);

  const moveFocus = (index: number, direction: -1 | 1) => {
    const nextIndex = (index + direction + floors.length) % floors.length;
    onSelectFloor(nextIndex);
    tabRefs.current[nextIndex]?.focus();
  };

  return (
    <div
      role="tablist"
      aria-label="Building floors"
      style={{
        display: "flex",
        gap: "4px",
        padding: "0 0 8px 0",
        borderBottom: "1px solid var(--line, #2b313c)",
        marginBottom: "8px",
      }}
    >
      {floors.map((floor, index) => {
        const isActive = index === activeFloorIndex;
        return (
          <button
            ref={(element) => {
              tabRefs.current[index] = element;
            }}
            key={floor.floor_id}
            type="button"
            role="tab"
            aria-selected={isActive}
            aria-controls="canvas-floor-panel"
            id={`canvas-floor-tab-${index}`}
            tabIndex={isActive ? 0 : -1}
            data-testid={`canvas-floor-tab-${index}`}
            onClick={() => onSelectFloor(index)}
            onKeyDown={(event) => {
              if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
                event.preventDefault();
                moveFocus(index, -1);
              } else if (
                event.key === "ArrowRight" ||
                event.key === "ArrowDown"
              ) {
                event.preventDefault();
                moveFocus(index, 1);
              } else if (event.key === "Home") {
                event.preventDefault();
                onSelectFloor(0);
                tabRefs.current[0]?.focus();
              } else if (event.key === "End") {
                event.preventDefault();
                const lastIndex = floors.length - 1;
                onSelectFloor(lastIndex);
                tabRefs.current[lastIndex]?.focus();
              }
            }}
            style={{
              display: "flex",
              alignItems: "center",
              gap: "6px",
              padding: "6px 12px",
              border: `1px solid ${isActive ? "rgba(216, 162, 58, 0.5)" : "var(--line, #2b313c)"}`,
              borderRadius: "6px",
              background: isActive
                ? "rgba(216, 162, 58, 0.14)"
                : "var(--panel-2, #151922)",
              color: isActive ? "#d8a23a" : "var(--text-soft, #c5ccd6)",
              cursor: "pointer",
              fontFamily: "JetBrains Mono, monospace",
              fontSize: "12px",
              fontWeight: 700,
            }}
          >
            <span>{floor.floor_name}</span>
            <span style={{ color: "var(--muted, #8b95a3)", fontSize: "10px" }}>
              {floor.rooms.length} ห้อง
            </span>
          </button>
        );
      })}
    </div>
  );
}
