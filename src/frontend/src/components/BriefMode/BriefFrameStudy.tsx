import { useEffect, useRef, useState } from "react";
import type { FrameStudy, StudyRoom } from "../../services/scaffoldApi";
import "./briefFrameStudy.css";

const roomsTh: Record<string, string> = {
  bathroom: "ห้องน้ำ",
  bedroom: "ห้องนอน",
  dining_room: "รับประทานอาหาร",
  hallway: "ทางเดิน",
  foyer: "โถงทางเข้า",
  lobby: "โถงพัก",
  kitchen: "ครัว",
  living_room: "รับแขก",
  parking: "โรงรถ",
  terrace: "เฉลียง",
  utility: "ซักล้าง",
  storage: "เก็บของ",
  balcony: "ระเบียง",
  courtyard: "ลานเปิดโล่ง",
  void: "ช่องโล่ง",
};

const plotTh = {
  NEEDS_REVIEW: "รอตรวจขนาดและรูปแปลงจริง",
  TOO_SMALL: "กรอบบ้านใหญ่เกินพื้นที่ว่างตามค่าร่นที่ใช้ทวน",
  CHECKED_RECTANGLE: "ขนาดแปลงสี่เหลี่ยมรองรับกรอบเบื้องต้น รอตรวจหน้างาน",
} as const;

function label(room: StudyRoom) {
  const name = roomsTh[room.type] ?? room.code;
  if (!["bedroom", "bathroom", "terrace", "balcony"].includes(room.type))
    return name;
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

// Long names without a space, split where a Thai reader would split them.
const nameLines: Record<string, string[]> = {
  รับประทานอาหาร: ["รับประทาน", "อาหาร"],
  โถงทางเข้า: ["โถง", "ทางเข้า"],
  ลานเปิดโล่ง: ["ลาน", "เปิดโล่ง"],
};

// Screen pixels. A name that does not fit at the smaller size goes to the key.
const LABEL_SIZES = [16, 14];
// The plan on a 320 px wide screen, used until the real width is known.
const NARROW_PLAN_PX = 277;

// Clear pixels between a label and both sides of its room, dashed lines included.
const LABEL_GAP = 4;
const LABEL_WEIGHT = 700;

/** The width of a text for a font size of 1. */
type TextWidth = (text: string) => number;

/** Only for a browser that cannot measure the font. */
const estimateWidth: TextWidth = (text) => {
  // Thai vowels and tone marks above or below a letter take no width of their own.
  const letters = text.replace(/[\u0e31\u0e34-\u0e3a\u0e47-\u0e4e]/g, "");
  return letters.length * 0.65;
};

/** Measure with the font family and weight that the plan is drawn with. */
function fontWidth(plan: Element): TextWidth {
  const context = document.createElement("canvas").getContext("2d");
  if (!context) return estimateWidth;
  context.font = `${LABEL_WEIGHT} 100px ${getComputedStyle(plan).fontFamily}`;
  // A canvas keeps its former font when it cannot read the new one.
  if (!context.font.includes("100px")) return estimateWidth;
  return (text) => {
    const width = context.measureText(text).width / 100;
    return Number.isFinite(width) && width > 0 ? width : estimateWidth(text);
  };
}

type PlanLabel = {
  lines: string[];
  size: number;
  named: boolean;
  upright?: boolean;
};

/** The number and full name if the clear room holds them, otherwise the number. */
function planLabel(
  room: StudyRoom,
  number: number,
  pixelsPerMetre: number,
  textWidth: TextWidth,
): PlanLabel {
  const { width, depth } = bounds(room);
  const across = width * pixelsPerMetre - LABEL_GAP;
  const along = depth * pixelsPerMetre - LABEL_GAP;
  const name = label(room);
  // Keep the room-list index first. On its own line it needs a marker so
  // it cannot be read as another digit of a name such as "ห้องนอน 1".
  const marker = `#${number}`;
  const options = [[`${number} · ${name}`], [marker, name]];
  if (nameLines[name]) options.push([marker, ...nameLines[name]]);
  // The centre and the full width are only certain in a rectangular room.
  if (Math.abs(width * depth - room.net_m2) < 0.01)
    for (const size of LABEL_SIZES)
      for (const lines of options)
        if (
          Math.max(...lines.map(textWidth)) * size <= across &&
          lines.length * 1.5 * size <= depth * pixelsPerMetre
        )
          return { lines, size, named: true };
  const lines = [String(number)];
  const digits = textWidth(lines[0]!);
  for (const upright of [false, true])
    for (const size of LABEL_SIZES) {
      const length = upright ? along : across;
      const height = upright ? across : along;
      if (digits * size <= length && size <= height)
        return { lines, size, named: false, upright };
    }
  // Not even the number fits. The key still names the room.
  return { lines: [], size: LABEL_SIZES[1]!, named: false };
}

type Hand = keyof FrameStudy["sides"];

export function BriefFrameStudy({ study }: { study: FrameStudy }) {
  const [hand, setHand] = useState<Hand>(study.primary_hand);
  const [selected, setSelected] = useState<string>();
  const [floor, setFloor] = useState<1 | 2>(1);
  const plan = useRef<SVGSVGElement>(null);
  const [planPx, setPlanPx] = useState(NARROW_PLAN_PX);
  useEffect(() => {
    const element = plan.current;
    if (!element || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => {
      // A closed study has no width. Keep the last one that was on screen.
      if (entry && entry.contentRect.width > 0)
        setPlanPx(entry.contentRect.width);
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  const [textWidth, setTextWidth] = useState<TextWidth>(() => estimateWidth);
  useEffect(() => {
    const element = plan.current;
    const fonts: FontFaceSet | undefined = document.fonts;
    if (!element || !fonts) return;
    let shown = true;
    const measure = () => {
      if (shown) setTextWidth(() => fontWidth(element));
    };
    void fonts.ready.then(measure);
    // The Thai and Latin parts of a web font may arrive one after the other.
    fonts.addEventListener("loadingdone", measure);
    return () => {
      shown = false;
      fonts.removeEventListener("loadingdone", measure);
    };
  }, []);
  const ground = study.sides[hand];
  const side = floor === 2 && ground.upper ? ground.upper : ground;
  const stair = side.stair;
  const points = (polygon: [number, number][]) =>
    polygon.map(([x, y]) => `${x},${study.depth_m - y}`).join(" ");
  const active = side.rooms.find((room) => room.code === selected);
  const area = side.areas_m2;
  const width = study.width_m;
  const depth = study.depth_m;
  const pixelsPerMetre = planPx / width;
  const labels = side.rooms.map((room, index) =>
    planLabel(room, index + 1, pixelsPerMetre, textWidth),
  );
  const orientation = hand === "left" ? "จอดซ้าย" : "จอดขวา";
  const opening = floor === 2 && stair ? stair.slab_opening_polygon_m : [];
  const tall = side.rooms.findIndex((room) => room.category === "void") + 1;
  const noHeadroomData =
    stair && "headroom" in stair && stair.headroom === "needs_data";
  // Each dashed line is explained only on the floor where it is drawn.
  const notes = [
    opening.length > 0 &&
      "เส้นประในกรอบบันไดคือช่องเปิดพื้นชั้นบน หักออกจากพื้นที่ภายในแล้ว",
    tall > 0 &&
      `เส้นประที่หมายเลข ${tall} คือช่องโถงสูง แยกจากช่องบันได หักออกจากพื้นที่ภายในแล้ว`,
    study.profile === "loft" && "ชั้นลอยยังต้องตรวจความสูงใต้จั่ว",
    noHeadroomData &&
      "ยังไม่มีข้อมูลพื้น คาน และหลังคาเหนือบันได จึงยังวัดระยะเหนือศีรษะไม่ได้",
  ];
  return (
    <details className="brief-study" open>
      <summary>
        {study.archetype_id} · พื้นที่ภายในสุทธิ{" "}
        {ground.interior_total_m2.toFixed(2)} ตร.ม.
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
          {ground.upper && (
            <div className="study-choice" role="group" aria-label="ชั้นที่แสดง">
              {([1, 2] as const).map((n) => (
                <button
                  key={n}
                  type="button"
                  aria-pressed={floor === n}
                  onClick={() => {
                    setSelected(undefined);
                    setFloor(n);
                  }}
                >
                  ชั้น {n}
                </button>
              ))}
            </div>
          )}
          <svg
            ref={plan}
            viewBox={`0 0 ${width} ${depth}`}
            role="img"
            aria-label={`ผังร่าง${orientation} กว้าง ${width} ลึก ${depth} เมตร`}
          >
            <path d={`M${points(side.outline_m)} Z`} fill="var(--ink)" />
            {stair && (
              <g>
                <polygon
                  points={points(stair.reservation_polygon_m)}
                  fill="var(--line)"
                  stroke="var(--ink)"
                  strokeWidth={study.wall_mm / 1000}
                />
                {opening.length > 0 && (
                  <polygon
                    points={points(opening)}
                    fill="var(--paper)"
                    stroke="#bf8535"
                    strokeDasharray="0.14 0.08"
                    strokeWidth={0.06}
                  />
                )}
                {stair.treads_m.map((quad, i) => (
                  <polygon
                    key={i}
                    points={points(quad)}
                    fill="none"
                    stroke="var(--ink)"
                    strokeWidth={0.035}
                  />
                ))}
              </g>
            )}
            {side.rooms.map((room, index) => {
              const { x, y } = bounds(room);
              const { lines, size, upright } = labels[index]!;
              const fontSize = size / pixelsPerMetre;
              const hit = room.code === selected;
              const open =
                room.category === "courtyard" || room.category === "void";
              return (
                <g key={room.code}>
                  <title>
                    {label(room)} · {room.net_m2.toFixed(2)} ตร.ม.
                  </title>
                  <polygon
                    fill={
                      hit
                        ? "var(--active)"
                        : open
                          ? "var(--line)"
                          : "var(--paper)"
                    }
                    stroke={open ? "var(--ink)" : "none"}
                    strokeWidth={0.06}
                    strokeDasharray="0.16 0.09"
                    points={points(room.clear_polygon_m)}
                  />
                  {lines.map((line, i) => (
                    <text
                      key={line}
                      x={x}
                      y={
                        depth -
                        y +
                        (i - (lines.length - 1) / 2) * 1.5 * fontSize
                      }
                      fill={hit ? "white" : "var(--ink)"}
                      textAnchor="middle"
                      dominantBaseline="central"
                      fontSize={fontSize}
                      fontWeight={LABEL_WEIGHT}
                      transform={
                        upright ? `rotate(-90 ${x} ${depth - y})` : undefined
                      }
                    >
                      {line}
                    </text>
                  ))}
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
          {labels.some(({ named }) => !named) && (
            // For the eye only. A screen reader gets every name from the room list.
            <ul
              aria-hidden="true"
              style={{
                display: "flex",
                flexWrap: "wrap",
                justifyContent: "center",
                gap: "4px 16px",
                listStyle: "none",
                margin: "8px 0",
                padding: 0,
                fontSize: 16,
              }}
            >
              {side.rooms.map(
                (room, index) =>
                  !labels[index]!.named && (
                    <li key={room.code}>
                      <strong>{index + 1}</strong> · {label(room)}
                    </li>
                  ),
              )}
            </ul>
          )}
          <figcaption>
            ด้านหน้า · กรอบชั้นล่าง {width} × {depth} ม.
          </figcaption>
          <small>
            เส้นฟ้าคือหน้าต่าง ช่องสีพื้นคือทางผ่าน
            {area.courtyard > 0 && " ลานเปิดถึงท้องฟ้าแยกจากพื้นที่ภายใน"}
          </small>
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
          <strong>พื้นที่วัดจากผังชั้น {floor} (ตร.ม.)</strong>
          <div className="study-rooms">
            {side.rooms.map((room, index) => (
              <button
                key={room.code}
                type="button"
                aria-pressed={room.code === selected}
                style={{ fontSize: 16 }}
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
        ภายในรวมทางเดิน {area.interior.toFixed(2)}
        {floor === 1 && (
          <>
            {" "}
            · โรงรถ {study.parking_count} คัน {area.carport.toFixed(2)}
          </>
        )}
        {area.terrace > 0 && <> · เฉลียงและระเบียง {area.terrace.toFixed(2)}</>}
        {area.courtyard > 0 && <> · ลานเปิดโล่ง {area.courtyard.toFixed(2)}</>}
        {area.stairs > 0 && <> · บันไดและชานพัก {area.stairs.toFixed(2)}</>}
        {area.void > 0 && <> · ช่องโล่ง {area.void.toFixed(2)}</>} · ผนัง{" "}
        {area.walls.toFixed(2)} · ธรณีและช่องผ่าน {area.thresholds.toFixed(2)}{" "}
        ตร.ม.
      </p>
      <p>
        <strong>
          กรอบชั้น {floor} รวม {side.gross_m2.toFixed(2)} ตร.ม.
        </strong>{" "}
        · สมมติผนัง {study.wall_mm} มม. ใช้ค่าก่อนปัดเศษในการรวม
      </p>
      {stair && (
        <p>
          สมมติระหว่างชั้น {stair.level_mm} มม. · บันได {stair.riser_count}{" "}
          ลูกตั้ง สูง {stair.rise_mm} มม. ลูกนอน {stair.going_mm} มม.
          ทางเข้ากว้าง {stair.access_width_mm} มม. ยังต้องตรวจระยะเหนือศีรษะ
          ราวกันตกและโครงสร้าง
        </p>
      )}
      {notes.map((note) => note && <p key={note}>{note}</p>)}
      {study.profile === "split_wings" && (
        <p>
          ชั้นบนอยู่เฉพาะปีกโรงรถ สมมติพื้นชั้นล่างสองปีกเสมอกัน
          ต้องทวนพื้นต่างระดับและรอยต่อหลังคาก่อนพัฒนาแบบ
        </p>
      )}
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
