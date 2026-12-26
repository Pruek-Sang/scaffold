import { useState } from "react";
import type { FrameStudy, StudyRoom } from "../../services/scaffoldApi";
import "./briefFrameStudy.css";

const roomsTh: Record<string, string> = {
  bathroom: "ห้องน้ำ",
  bedroom: "ห้องนอน",
  dining_room: "รับประทานอาหาร",
  hallway: "ทางเดิน",
  kitchen: "ครัว",
  living_room: "รับแขก",
  parking: "โรงรถ",
  terrace: "เฉลียง",
  utility: "ซักล้าง",
  storage: "เก็บของ",
};

const plotTh = {
  NEEDS_REVIEW: "รอตรวจขนาดและรูปแปลงจริง",
  TOO_SMALL: "กรอบบ้านใหญ่เกินพื้นที่ว่างตามค่าร่นที่ใช้ทวน",
  CHECKED_RECTANGLE: "ขนาดแปลงสี่เหลี่ยมรองรับกรอบเบื้องต้น รอตรวจหน้างาน",
} as const;

function label(room: StudyRoom) {
  const name = roomsTh[room.type] ?? room.code;
  if (!["bedroom", "bathroom", "terrace"].includes(room.type)) return name;
  return name + " " + Number(room.code.split("-")[1]);
}

function bounds(room: StudyRoom) {
  const xs = room.clear_polygon_m.map(([x]) => x);
  const ys = room.clear_polygon_m.map(([, y]) => y);
  return {
    x: (Math.min(...xs) + Math.max(...xs)) / 2,
    y: (Math.min(...ys) + Math.max(...ys)) / 2,
    width: Math.max(...xs) - Math.min(...xs),
    depth: Math.max(...ys) - Math.min(...ys),
  };
}

type Hand = keyof FrameStudy["sides"];

export function BriefFrameStudy({ study }: { study: FrameStudy }) {
  const [hand, setHand] = useState<Hand>("left");
  const [selected, setSelected] = useState<string>();
  const side = study.sides[hand];
  const active = side.rooms.find((room) => room.code === selected);
  const area = side.areas_m2;
  const width = study.width_m;
  const depth = study.depth_m;
  const orientation = hand === "left" ? "จอดซ้าย" : "จอดขวา";
  return (
    <details className="brief-study" open>
      <summary>
        {study.archetype_id} · พื้นที่ภายในสุทธิ {area.interior.toFixed(2)}{" "}
        ตร.ม.
      </summary>
      <small>
        HOLD · ผังร่างสมมติจากกรอบแคตตาล็อกสำหรับทวนพื้นที่
        ยังไม่ปรับตามห้องและขนาดผนังในโครงการ เมื่อส่ง Brief
        ระบบจะใช้เฉพาะภาพอ้างอิง โดยไม่บันทึกผังหรือด้านจอดที่ดูอยู่
      </small>
      <div className="study-grid">
        <figure>
          <div
            className="study-choice"
            role="group"
            aria-label="ด้านจอดรถในภาพตัวอย่าง"
          >
            <button
              type="button"
              aria-pressed={hand === "left"}
              onClick={() => setHand("left")}
            >
              จอดซ้าย
            </button>
            <button
              type="button"
              aria-pressed={hand === "right"}
              onClick={() => setHand("right")}
            >
              จอดขวา
            </button>
          </div>
          <svg
            viewBox={`0 0 ${width} ${depth}`}
            role="img"
            aria-label={`ผังร่าง${orientation} กว้าง ${width} ลึก ${depth} เมตร`}
          >
            <rect width={width} height={depth} fill="var(--ink)" />
            {side.rooms.map((room, index) => {
              const { x, y } = bounds(room);
              const hit = room.code === selected;
              return (
                <g key={room.code}>
                  <title>
                    {label(room)} · {room.net_m2.toFixed(2)} ตร.ม.
                  </title>
                  <polygon
                    fill={hit ? "var(--active)" : "var(--paper)"}
                    points={room.clear_polygon_m
                      .map(([u, v]) => `${u},${depth - v}`)
                      .join(" ")}
                  />
                  <text
                    x={x}
                    y={depth - y}
                    fill={hit ? "white" : "var(--ink)"}
                    textAnchor="middle"
                    dominantBaseline="central"
                    fontSize={0.5}
                  >
                    {index + 1}
                  </text>
                </g>
              );
            })}
            {side.openings.map(
              ({ axis_m: [[x, y], [endX, endY]], subtype }, index) => (
                <line
                  key={index}
                  x1={x}
                  y1={depth - y}
                  x2={endX}
                  y2={depth - endY}
                  stroke={
                    subtype.endsWith("window") ? "#39a2bc" : "var(--paper)"
                  }
                  strokeWidth={study.wall_mm / 1000 + 0.01}
                />
              ),
            )}
          </svg>
          <figcaption>
            ด้านหน้า · {width} × {depth} ม.
          </figcaption>
          <small>เส้นฟ้าคือหน้าต่าง ช่องสีพื้นคือทางผ่าน</small>
          <p aria-live="polite">
            {active ? (
              <>
                {label(active)} · {bounds(active).width.toFixed(2)} ×{" "}
                {bounds(active).depth.toFixed(2)} ม.
              </>
            ) : (
              "เลือกชื่อห้องเพื่อดูขนาดสุทธิในผัง"
            )}
          </p>
        </figure>
        <div>
          <strong>พื้นที่วัดจากผัง (ตร.ม.)</strong>
          <div className="study-rooms">
            {side.rooms.map((room, index) => (
              <button
                key={room.code}
                type="button"
                aria-pressed={room.code === selected}
                onClick={() =>
                  setSelected(room.code === selected ? undefined : room.code)
                }
              >
                <span>
                  {index + 1} · {label(room)}
                </span>
                <span>{room.net_m2.toFixed(2)}</span>
              </button>
            ))}
          </div>
        </div>
      </div>
      <p>
        ภายในรวมทางเดิน {area.interior.toFixed(2)} · โรงรถ {study.parking_count}{" "}
        คัน {area.carport.toFixed(2)} · เฉลียง {area.terrace.toFixed(2)} · ผนัง{" "}
        {area.walls.toFixed(2)} · ธรณีและช่องผ่าน {area.thresholds.toFixed(2)}{" "}
        ตร.ม.
      </p>
      <p>
        <strong>รวม {side.gross_m2.toFixed(2)} ตร.ม.</strong> · สมมติผนัง{" "}
        {study.wall_mm} มม. ใช้ค่าก่อนปัดเศษในการรวม
      </p>
      <p className="study-plot">
        {plotTh[study.lot]} · ขนาดแปลงสำหรับทวน {study.required_width_m} ×{" "}
        {study.required_depth_m} ม.
      </p>
      <small>
        PRELIMINARY / NOT FOR CONSTRUCTION · ยังไม่ใช้ถอดราคาหรือก่อสร้าง
      </small>
    </details>
  );
}
