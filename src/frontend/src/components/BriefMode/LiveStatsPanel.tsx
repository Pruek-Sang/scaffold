import type { FC } from "react";
import type { BriefStats } from "./briefMappingAdapter";

interface LiveStatsPanelProps {
  latestSpec: { generated: boolean; specId: string | null };
  stats: BriefStats;
  unresolvedCount: number;
}

export const LiveStatsPanel: FC<LiveStatsPanelProps> = ({
  latestSpec,
  stats,
  unresolvedCount,
}) => {
  return (
    <section className="brief-live-stats" aria-label="Live model summary">
      <div className="brief-panel-heading">
        <div>
          <p className="eyebrow">Live preview</p>
          <h2>Initial BIM snapshot</h2>
        </div>
        <span
          className={
            latestSpec.generated ? "brief-live-dot ready" : "brief-live-dot"
          }
        >
          {latestSpec.generated ? "spec ready" : "drafting"}
        </span>
      </div>
      <dl>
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
          <dt>Land</dt>
          <dd>{stats.landAreaSqw ? `${stats.landAreaSqw} sq.wah` : "-"}</dd>
        </div>
        <div>
          <dt>Budget</dt>
          <dd>{stats.budgetMillion ? `${stats.budgetMillion}M THB` : "-"}</dd>
        </div>
        <div>
          <dt>Missing</dt>
          <dd>{unresolvedCount}</dd>
        </div>
      </dl>
    </section>
  );
};
