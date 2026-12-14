import type { FC } from "react";
import type {
  BriefTurnResponse,
  CardRow,
  CardValue,
} from "../../services/scaffoldApi";
import type { SiteAccessPlan } from "./types";
import { isRecord } from "./briefMappingAdapter";

const ACCESS_ANSWERS = {
  left: "เว้นทางรถเข้าฝั่งซ้าย",
  right: "เว้นทางรถเข้าฝั่งขวา",
} as const;

// Use only dimensions and source status returned on this authoritative
// accumulated turn. Do not derive geometry from the decorative MiniFloorPlan.
export function readSiteAccessPlan(
  response: BriefTurnResponse,
): SiteAccessPlan | undefined {
  const mapping = response.mapping;
  if (!isRecord(mapping) || !isRecord(mapping.site)) return undefined;
  const site = mapping.site;
  const width = site.plot_width_m;
  const depth = site.plot_depth_m;
  if (
    site.lot_dimension_status !== "user_provided" ||
    typeof width !== "number" ||
    !Number.isFinite(width) ||
    width <= 0 ||
    typeof depth !== "number" ||
    !Number.isFinite(depth) ||
    depth <= 0 ||
    response.source_status?.["site.plot_width_m"] !== "verified" ||
    response.source_status?.["site.plot_depth_m"] !== "verified" ||
    response.unresolved.some((field) =>
      [
        "plot_width",
        "plot_depth",
        "land_area_sqw",
        "site.plot_width_m",
        "site.plot_depth_m",
        "site.land_area_sqw",
      ].includes(field),
    )
  )
    return undefined;
  const selectedSide =
    site.vehicle_access_side === "left" || site.vehicle_access_side === "right"
      ? site.vehicle_access_side
      : null;
  if (site.vehicle_access_requested !== true && !selectedSide) return undefined;
  if (site.vehicle_access_requested === false) return undefined;
  if (!selectedSide && !response.unresolved.includes("vehicle_access_side"))
    return undefined;
  return { widthM: width, depthM: depth, selectedSide };
}

interface Props {
  plan: SiteAccessPlan;
  onAnswerChoice?: (answer: string) => void;
  pending?: boolean;
}

export const BriefSiteAccessPlan: FC<Props> = ({
  plan,
  onAnswerChoice,
  pending,
}) => {
  // Fit the exact rectangular aspect ratio within a compact viewport;
  // CSS sizes are presentation only. The stable answer is left/right
  // relative to the road, not a pixel coordinate or room identity.
  const scale = Math.min(240 / plan.widthM, 180 / plan.depthM);
  const interactive = !!onAnswerChoice && plan.selectedSide === null;
  return (
    <section
      data-testid="brief-site-access-plan"
      aria-label="Declared rectangular site access regions"
      className="brief-message-card"
    >
      <p>
        Declared site · {plan.widthM} × {plan.depthM} m
      </p>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "1fr 1fr",
          width: plan.widthM * scale,
          height: plan.depthM * scale,
          maxWidth: "100%",
          border: "1px solid currentColor",
          marginInline: "auto",
        }}
      >
        {(["left", "right"] as const).map((side) => {
          const selected = side === plan.selectedSide;
          const answer = ACCESS_ANSWERS[side];
          const style = {
            minWidth: 0,
            border: "1px solid currentColor",
            display: "grid",
            placeItems: "center",
            background: selected ? "rgba(60, 140, 180, .24)" : "transparent",
            color: "inherit",
          };
          return interactive ? (
            <button
              key={side}
              type="button"
              aria-label={answer}
              aria-pressed={selected}
              disabled={pending}
              style={style}
              onClick={() => onAnswerChoice(answer)}
            >
              {side}
            </button>
          ) : (
            <span key={side} style={style}>
              {side}
              {selected ? " ✓" : ""}
            </span>
          );
        })}
      </div>
      <p style={{ textAlign: "center" }}>Road / street frontage</p>
      {plan.selectedSide && <p>Selected: {plan.selectedSide}</p>}
      <small>
        Access intent only · no verified driveway, clearance or structural
        capacity.
      </small>
    </section>
  );
};

interface PadProps {
  rows: CardRow[];
  area: number | null;
  onEdit: (path: string, value: CardValue) => void;
}

// Use only declared dimensions. A compass click is a front preference, not
// survey evidence. The independent true-north bearing remains editable.
export function SitePad({ rows, area, onEdit }: PadProps) {
  const read = (name: string) =>
    rows.find((row) => row.path === "site." + name);
  const width = read("plot_width_m")?.value;
  const depth = read("plot_depth_m")?.value;
  const road = read("road_width_m")?.value;
  const front = read("front_orientation");
  const access = read("vehicle_access_side")?.value;
  const tank = read("wastewater_tank_side")?.value;
  const selected =
    front?.options.findIndex(([option]) => option === front.value) ?? -1;
  const scale =
    typeof width === "number" &&
    width > 0 &&
    typeof depth === "number" &&
    depth > 0
      ? Math.min(202 / width, 148 / depth)
      : 0;
  const w = Number(width) * scale,
    h = Number(depth) * scale;
  const from = (key: string) => {
    const row = read(key);
    if (!row || row.value === null) return "รอข้อมูล";
    return row.value === row.text
      ? "ข้อความ"
      : row.value === row.saved
        ? "Brief เดิม"
        : "การ์ด";
  };
  return (
    <section className="config-pad" aria-label="ผังแปลงเบื้องต้น">
      <div>
        {scale > 0 ? (
          <svg
            viewBox="0 0 260 210"
            role="img"
            aria-label={`แปลง ${width} × ${depth} เมตร`}
          >
            <rect
              x={130 - w / 2}
              y={166 - h}
              width={w}
              height={h}
              fill="#84ad8a33"
              stroke="currentColor"
            />
            <text x="130" y="12" textAnchor="middle">
              {width} × {depth} ม.
            </text>
            <rect x="10" y="172" width="240" height="30" fill="#8496ae40" />
            <text x="130" y="192" textAnchor="middle">
              ถนน {road ?? "รอข้อมูล"} {road != null && "ม."}
            </text>
            {access && (
              <path
                d={`M${130 + ((access === "left" ? -1 : 1) * w) / 4} 175 v-17 l-5 5 m5 -5 l5 5`}
                stroke="currentColor"
                fill="none"
                strokeWidth="3"
              />
            )}
            {tank && (
              <circle
                cx={
                  130 +
                  ((tank === "left" ? -1 : tank === "right" ? 1 : 0) * w) / 3
                }
                cy={
                  166 -
                  h * (tank === "rear" ? 0.8 : tank === "front" ? 0.2 : 0.5)
                }
                r="6"
                fill="#cc8841"
              />
            )}
          </svg>
        ) : (
          <p>รอหน้ากว้างและความลึกจริง</p>
        )}
        <small>
          กว้างจาก{from("plot_width_m")} · ลึกจาก{from("plot_depth_m")}
          {area !== null && ` · คำนวณจากสี่เหลี่ยม ${area} ตร.ว.`}
        </small>
      </div>
      <div>
        <button
          type="button"
          className="config-compass"
          aria-label="หมุนทิศหน้าบ้าน 45 องศา"
          onClick={() =>
            front &&
            onEdit(front.path, front.options[(selected + 1) % 8]?.[0] ?? null)
          }
        >
          <span
            style={{ transform: `rotate(${Math.max(0, selected) * 45}deg)` }}
          >
            ↑
          </span>
          หน้าบ้าน · {front?.options[selected]?.[1] ?? "เลือกทิศ"}
        </button>
        {(["left", "right"] as const).map((side) => (
          <div key={side}>
            <button
              type="button"
              aria-pressed={side === access}
              onClick={() => onEdit("site.vehicle_access_side", side)}
            >
              ประตู{side === "left" ? "ซ้าย" : "ขวา"}
            </button>
            <button
              type="button"
              aria-pressed={side === tank}
              onClick={() => onEdit("site.wastewater_tank_side", side)}
            >
              ถัง{side === "left" ? "ซ้าย" : "ขวา"}
            </button>
          </div>
        ))}
        <small>
          มองจากถนน · ลูกศรแสดงทางเข้า จุดสีส้มแสดงฝั่งถัง
          ตำแหน่งเป็นเพียงแนวคิด รอตรวจแนวเขตและทิศเหนือจริง
        </small>
      </div>
    </section>
  );
}
