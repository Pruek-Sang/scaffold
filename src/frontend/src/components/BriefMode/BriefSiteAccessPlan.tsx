import type { FC } from "react";
import type { BriefTurnResponse } from "../../services/scaffoldApi";
import type { SiteAccessPlan } from "./types";
import { isRecord } from "./briefMappingAdapter";

export const ACCESS_QUESTION =
  "???????????????????????? ??????????????????????????";
const LEFT = "?????????????????????";
const RIGHT = "????????????????????";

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
  const options = response.follow_up_choices?.[ACCESS_QUESTION];
  if (!selectedSide && !(options?.includes(LEFT) && options.includes(RIGHT)))
    return undefined;
  return { widthM: width, depthM: depth, selectedSide };
}

interface Props {
  plan: SiteAccessPlan;
  choices?: string[];
  onAnswerChoice?: (answer: string) => void;
  pending?: boolean;
}

export const BriefSiteAccessPlan: FC<Props> = ({
  plan,
  choices,
  onAnswerChoice,
  pending,
}) => {
  // Fit the exact rectangular aspect ratio within a compact viewport;
  // CSS sizes are presentation only. The stable answer is left/right
  // relative to the road, not a pixel coordinate or room identity.
  const scale = Math.min(240 / plan.widthM, 180 / plan.depthM);
  const interactive =
    !!onAnswerChoice && choices?.includes(LEFT) && choices.includes(RIGHT);
  return (
    <section
      data-testid="brief-site-access-plan"
      aria-label="Declared rectangular site access regions"
      className="brief-message-card"
    >
      <p>
        Declared site ? {plan.widthM} ? {plan.depthM} m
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
          const answer = side === "left" ? LEFT : RIGHT;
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
              {selected ? " ?" : ""}
            </span>
          );
        })}
      </div>
      <p style={{ textAlign: "center" }}>Road / street frontage</p>
      {plan.selectedSide && <p>Selected: {plan.selectedSide}</p>}
      <small>
        Access intent only ? no verified driveway, clearance or structural
        capacity.
      </small>
    </section>
  );
};
