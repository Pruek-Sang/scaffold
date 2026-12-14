import { useMemo } from "react";
import type { RoomLayoutDTO, FloorLayoutDTO } from "./types";
import { getRoomColor } from "./types";

interface PropertyPanelProps {
  selectedRoom: RoomLayoutDTO | null;
  floor: FloorLayoutDTO | null;
}

/**
 * PropertyPanel — right sidebar showing selected room properties.
 * Displays room name, type, dimensions, area, floor, and any relevant info.
 */
export default function PropertyPanel({
  selectedRoom,
  floor,
}: PropertyPanelProps) {
  // All hooks must be called BEFORE any early return (React Rules of Hooks).
  // We derive these unconditionally — the early return below simply ignores them.
  const color: string = selectedRoom
    ? getRoomColor(selectedRoom.room_type)
    : "";
  const warnings: string[] = useMemo(() => {
    if (!selectedRoom) return [];
    const list: string[] = [];
    if (selectedRoom.area_m2 < 3) {
      list.push("พื้นที่น้อยกว่า 3 ตร.ม. — อาจไม่เป็นไปตาม กฎหมาย");
    }
    if (selectedRoom.width < 1.5) {
      list.push("ความกว้างน้อยกว่า 1.5 ม.");
    }
    return list;
  }, [selectedRoom]);

  if (!selectedRoom || !floor) {
    return (
      <aside
        style={{
          padding: "14px",
          border: "1px solid var(--line, #2b313c)",
          borderRadius: "10px",
          background: "var(--panel, #101318)",
        }}
      >
        <div className="panel-heading">
          <h2 style={{ fontSize: "13px", margin: 0 }}>Selected object</h2>
        </div>
        <p style={{ fontSize: "12px", color: "var(--muted, #8b95a3)" }}>
          Click a room to inspect
        </p>
      </aside>
    );
  }
  return (
    <aside
      style={{
        padding: "14px",
        border: "1px solid var(--line, #2b313c)",
        borderRadius: "10px",
        background: "var(--panel, #101318)",
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: "12px",
        }}
      >
        <h2 style={{ fontSize: "13px", margin: 0 }}>Selected object</h2>
        <span
          className="status-badge tone-review"
          style={{
            fontSize: "10px",
            padding: "2px 6px",
            border: "1px solid var(--line, #2b313c)",
            borderRadius: "999px",
          }}
        >
          {selectedRoom.room_type}
        </span>
      </div>

      <RoomPropertyRow
        label="Name"
        value={selectedRoom.name}
        status="confirmed"
      />
      <RoomPropertyRow
        label="Type"
        value={selectedRoom.room_type}
        status="confirmed"
      />
      <RoomPropertyRow
        label="Width"
        value={`${selectedRoom.width.toFixed(2)} m`}
        status="calculated"
      />
      <RoomPropertyRow
        label="Length"
        value={`${selectedRoom.length.toFixed(2)} m`}
        status="calculated"
      />
      <RoomPropertyRow
        label={selectedRoom.net_area_m2 == null ? "Area" : "พื้นที่ตามแนวแกน"}
        value={`${selectedRoom.area_m2.toFixed(2)} m²`}
        status="calculated"
      />
      {selectedRoom.net_area_m2 != null && (
        <RoomPropertyRow
          label="พื้นที่สุทธิ"
          value={`${selectedRoom.net_area_m2.toFixed(2)} m²`}
          status="calculated"
        />
      )}
      <RoomPropertyRow
        label="Floor"
        value={floor.floor_name}
        status="confirmed"
      />
      <RoomPropertyRow
        label="Position"
        value={`(${selectedRoom.x.toFixed(2)}, ${selectedRoom.y.toFixed(2)})`}
        status="calculated"
      />

      {/* Colour indicator */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: "8px",
          borderTop: "1px solid var(--line, #2b313c)",
          paddingTop: "9px",
          marginTop: "8px",
        }}
      >
        <div
          style={{
            width: "14px",
            height: "14px",
            borderRadius: "3px",
            background: color,
            border: "1px solid #eef2f7",
          }}
        />
        <span style={{ fontSize: "11px", color: "var(--muted, #8b95a3)" }}>
          Room colour
        </span>
      </div>

      {/* Warnings */}
      {warnings.length > 0 && (
        <div style={{ marginTop: "12px" }}>
          {warnings.map((w, i) => (
            <div
              key={i}
              style={{
                fontSize: "11px",
                color: "#fb7185",
                padding: "4px 8px",
                border: "1px solid rgba(251, 113, 133, 0.3)",
                borderRadius: "6px",
                background: "rgba(251, 113, 133, 0.08)",
                marginTop: "4px",
              }}
            >
              {w}
            </div>
          ))}
        </div>
      )}
    </aside>
  );
}

function RoomPropertyRow({
  label,
  value,
  status,
}: {
  label: string;
  value: string;
  status: "confirmed" | "calculated" | "blocked" | "default";
}) {
  const statusColor =
    status === "confirmed"
      ? "var(--green, #4ade80)"
      : status === "calculated"
        ? "var(--gold, #d8a23a)"
        : status === "blocked"
          ? "var(--red, #fb7185)"
          : "var(--muted, #8b95a3)";

  return (
    <div
      style={{
        display: "flex",
        justifyContent: "space-between",
        alignItems: "center",
        gap: "8px",
        borderTop: "1px solid var(--line, #2b313c)",
        paddingTop: "9px",
        marginTop: "8px",
      }}
    >
      <span style={{ fontSize: "12px", color: "var(--text-soft, #c5ccd6)" }}>
        {label}
      </span>
      <strong
        style={{
          fontSize: "11px",
          color: "var(--text, #eef2f7)",
          fontFamily: "JetBrains Mono, monospace",
        }}
      >
        {value}
      </strong>
      <small style={{ fontSize: "10px", color: statusColor }}>{status}</small>
    </div>
  );
}
