"""Physical pipe series corresponding to the purchased products, separate from hydraulic DN.

PVC 2 and 4 inches use TIS sizes 55 and 100. The route register's historical
DN50 is the 2 inch purchase, not an assertion that its outside diameter is 50 mm.
"""

from typing import NamedTuple

PROFILE = "scaffold.pipe_dimensions_th/1"
PVC = "https://www.tisi.go.th/data/standard/fulltext/TIS-17-2561m.pdf#page=11"
PPR = "https://thaippr.com/wp-content/uploads/2023/06/Thai-PPR-Technical-Data.pdf#page=10"


class PipeSize(NamedTuple):
    outside_mm: float
    price_code: str
    source: str


SIZES: dict[tuple[str, float], PipeSize] = {
    ("PPR", 20): PipeSize(20, "CMU-H", PPR),
    ("PPR", 32): PipeSize(32, "CMU-1", PPR),
    ("PVC", 50): PipeSize(60, "SAN-PVC-2", PVC),
    ("PVC", 100): PipeSize(114, "SAN-PVC-4", PVC),
}


def pipe_size(material: str, dn_mm: float) -> PipeSize:
    try:
        return SIZES[material, dn_mm]
    except KeyError as exc:
        raise ValueError(f"Missing pipe series for {material} DN{dn_mm}") from exc
