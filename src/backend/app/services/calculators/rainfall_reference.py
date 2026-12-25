"""Published short rain intensities that test a drafted roof drainage route.

The region of a Run is a reference location, not a surveyed site. A check here never changes the design rain,
never rates a receiver and never closes a gap. A region without a published formula gets no check.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.services.generators.roof_drainage_model import RoofDrainageHydraulics

# i (mm/h) = a * T^m / (t + b), with T in years and t in minutes.
RAIN_REFERENCES: dict[str, dict[str, Any]] = {
    "central_bkk": {
        "place": "กรุงเทพมหานคร", "a": 6291.61, "m": 0.14, "b": 44.22, "shortest_min": 15.0,
        # 48.0 mm in 15 minutes is the largest record of the same study.
        "record_mm_h": 192.0, "record_years": "พ.ศ. 2533-2553",
        "source": "วิศวกรรมสารฉบับวิจัยและพัฒนา วสท. ปีที่ 24 ฉบับที่ 4 พ.ศ. 2556 หน้า 30 ตารางที่ 1 และรูปที่ 1.1",
        "source_url": "https://ph02.tci-thaijo.org/index.php/eit-researchjournal/article/download/85160/67818/206649",
        "checked": "2026-12-25",
    },
}
RETURN_YEARS = (2, 5, 10, 25, 50, 100)


def rain_intensity(region: str, years: float, minutes: float) -> float:
    """Return mm/h from the published formula. A time below `shortest_min` is an extrapolation."""
    if years < 2 or minutes <= 0:
        raise ValueError("Return period must be at least 2 years and duration must be positive")
    row = RAIN_REFERENCES[region]
    return float(row["a"] * years ** row["m"] / (minutes + row["b"]))


def rain_check(report: RoofDrainageHydraulics, region: str) -> Mapping[str, Any] | None:
    """Compare each drafted capacity with the published rain. Flow grows in proportion to intensity."""
    source = RAIN_REFERENCES.get(region)
    if source is None:
        return None
    network = report.conveyance
    rated = [(row.outlet_id, row.design_flow_lpm, row.capacity_lpm) for row in report.outlets]
    if network is not None:
        rated += [(row.id, row.design_flow_lpm, row.capacity_lpm) for row in (*network.gutters, *network.runs)]
    limits = [(report.rainfall_intensity_mm_h * capacity / flow, name) for name, flow, capacity in rated]
    limit, weakest = min(limits)
    minutes = source["shortest_min"]
    storms = [{"years": years, "mm_h": rain_intensity(region, years, minutes),
               "passes": limit >= rain_intensity(region, years, minutes)} for years in RETURN_YEARS]
    short = rain_intensity(region, RETURN_YEARS[-1], 5.0)
    worst = max(storms[-1]["mm_h"], source["record_mm_h"])
    return {
        "status": "REFERENCE_ONLY", "roof_plane_id": report.roof_plane_id, "place": source["place"],
        "design_mm_h": report.rainfall_intensity_mm_h, "minutes": minutes, "storms": storms,
        "record_mm_h": source["record_mm_h"], "record_years": source["record_years"],
        "record_passes": limit >= source["record_mm_h"],
        "weakest": weakest, "limit_mm_h": limit,
        "short_mm_h": short, "short_passes": limit >= short,
        "receivers": [{"receiver_ref": row.receiver_ref, "rated": row.capacity_lpm is not None,
                       "flow_lpm": row.design_flow_lpm * worst / report.rainfall_intensity_mm_h}
                      for row in (network.receivers if network is not None else ())],
        "receiver_mm_h": worst, "source": source["source"], "source_url": source["source_url"],
        "checked": source["checked"],
        "remaining": "วิศวกรเลือกคาบฝนและเวลาฝน และตรวจกำลังรับของจุดรับน้ำ แนวน้ำล้น และท่อสาธารณะของที่ดินจริง",
    }
