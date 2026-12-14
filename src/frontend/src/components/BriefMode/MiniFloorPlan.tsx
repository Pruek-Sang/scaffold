import type { FC } from "react";
import type { BriefStats } from "./briefMappingAdapter";

interface MiniFloorPlanProps {
  isPending: boolean;
  stats: BriefStats;
}

export const MiniFloorPlan: FC<MiniFloorPlanProps> = ({ isPending, stats }) => {
  const floorCount = Math.max(
    1,
    Math.min(3, Math.round(stats.floorCount || 1)),
  );
  const floors = Array.from({ length: floorCount }, (_, index) => index + 1);

  return (
    <section className="brief-mini-plan-card" aria-label="Mini floor plan">
      <div className="brief-panel-heading">
        <div>
          <p className="eyebrow">Mini plan</p>
          <small>ภาพผังแนวคิดเท่านั้น ห้ามวัดระยะหรือยืนยันที่ดินจากภาพ</small>
          <h2>
            {stats.orientation !== "-"
              ? `Facing ${stats.orientation}`
              : "Waiting for orientation"}
          </h2>
        </div>
        {isPending ? <span className="brief-live-dot">rebuilding</span> : null}
      </div>
      <div className="brief-mini-plan">
        {floors.map((floor) => (
          <div className="brief-floor-plate" key={floor}>
            <span className="brief-floor-label">F{floor}</span>
            <div className="brief-plan-grid" aria-hidden="true" />
            <span className="brief-room living">Living</span>
            <span className="brief-room sleep">Bed {floor}</span>
            <span className="brief-room wet">Bath</span>
            {floor === 1 && stats.parkingCount > 0 ? (
              <span className="brief-room parking">Parking</span>
            ) : null}
            <span className="brief-stair">ST</span>
          </div>
        ))}
      </div>
    </section>
  );
};
