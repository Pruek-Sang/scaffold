import type { FC } from "react";
import type { BriefStats } from "./briefMappingAdapter";

interface MiniFloorPlanProps {
  isPending: boolean;
  stats: BriefStats;
}

export const MiniFloorPlan: FC<MiniFloorPlanProps> = ({ isPending, stats }) => {
  // The Brief supplies house totals, without room positions or floor assignments.
  return (
    <section className="brief-mini-plan-card" aria-label="House totals">
      <div className="brief-panel-heading">
        <div>
          <p className="eyebrow">House totals</p>
          <h2>
            {stats.orientation !== "-" && stats.orientation !== "?"
              ? `Facing ${stats.orientation}`
              : "Waiting for orientation"}
          </h2>
        </div>
        {isPending ? <span className="brief-live-dot">rebuilding</span> : null}
      </div>
      <dl className="brief-house-totals">
        <div>
          <dt>Floors</dt>
          <dd>{stats.floorCount || "-"}</dd>
        </div>
        <div>
          <dt>Bedrooms</dt>
          <dd>{stats.bedroomCount || "-"}</dd>
        </div>
        <div>
          <dt>Bathrooms</dt>
          <dd>{stats.bathroomCount || "-"}</dd>
        </div>
        <div>
          <dt>Parking spaces</dt>
          <dd>{stats.parkingCount ?? "-"}</dd>
        </div>
      </dl>
      <small>See Canvas for room locations once the draft is calculated.</small>
    </section>
  );
};
