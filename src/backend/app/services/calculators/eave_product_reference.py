"""Market products that match the catalogue rows of the eave boards.

A reference helps the owner choose and the engineer check. It is not a selected product, it does not change
a BOQ rate and it never closes a gap. Shop prices are for the board only and carry the date they were read.
"""
from __future__ import annotations

from typing import Any

CHECKED = "2026-12-25"
_GUIDES = "https://dam-production.scghome.com/%2Ffiles%2Fassets%2FProduct%20Application%20Media%2FInstallation%20Guide%2F"

# `size_mm` is the board of the catalogue row. A roof drawn with another size gets no reference.
EAVE_PRODUCTS: dict[str, dict[str, Any]] = {
    "ARCH-FASCIA-8": {
        "part": "fascia", "name": "ไม้เชิงชาย SCG หนา 16 มม. กว้าง 200 มม.", "size_mm": {"height": 200.0, "board": 16.0},
        "models": [
            {"sku": "8852404023756", "length_m": 4.0, "price_thb": 320.0, "unit": "แผ่น", "checked": CHECKED,
             "price_source": "sittiphanmixhome.com"},
            {"sku": "8852404112733", "length_m": 3.0, "price_thb": 265.0, "unit": "แผ่น", "checked": CHECKED,
             "price_source": "sittiphanmixhome.com"},
        ],
        "installation": [
            "ปลายจันทันเหล็กปิดด้วยเหล็กฉาก 50 x 50 x 2.3 มม.",
            "ยึดแผ่น 8 นิ้วด้วยตะปูเกลียวปลายสว่านมีปีก 45 มม. จุดละ 2 ตัว",
            "รอยต่อที่จันทันต้องเสริมเหล็กฉากเพิ่ม",
        ],
        "guide": "คู่มือติดตั้งไม้สังเคราะห์ SCG หัวข้อ 4.1 หน้า 12",
        "guide_url": _GUIDES + "3717%2Fscg-wood-sub-manual-6005.pdf#page=14",
        "remaining": "วิศวกรตรวจแรงลมที่ตัวยึด และวิธียึดที่ปลายแปซึ่งคู่มือไม่ได้แสดง",
    },
    "ARCH-SOFFIT-V3": {
        "part": "soffit", "name": "ฝ้าสมาร์ทบอร์ด SCG ระบายอากาศ ร่อง 3 นิ้ว 600 x 1200 x 4 มม.", "size_mm": {"board": 4.0},
        "models": [{"sku": "8852404026702", "area_m2": 0.72, "price_thb": 54.0, "unit": "แผ่น", "checked": CHECKED,
                    "price_source": "sathaponhomemart.com"}],
        "installation": [
            "โครงคร่าวหลักและชุดแขวนห่างไม่เกิน 800 มม. โครงคร่าวซอยห่างไม่เกิน 400 มม.",
            "โครงเหล็กใช้ตะปูเกลียวยึดฝ้าปลายสว่าน 18 มม. ห่าง 200 มม.",
            "เว้นร่องเท่าความหนาแผ่น หน้าโครงรับรอยต่ออย่างน้อย 42 มม. ถ้าแคบกว่าให้เสริมคู่",
        ],
        "guide": "คู่มือติดตั้งสมาร์ทบอร์ด SCG หัวข้อ 1.1 หน้า 4",
        "guide_url": "https://storage.googleapis.com/scgsmartliving/download/manual-smartboard-082564.pdf#page=7",
        "remaining": "วิศวกรตรวจหน้าตัดโครงคร่าว จุดแขวน และแรงลม",
    },
}


def eave_product(code: str, size_mm: dict[str, float] | None = None) -> dict[str, Any] | None:
    """Return the reference of one catalogue row, or nothing when the drawn board has another size."""
    product = EAVE_PRODUCTS.get(code)
    if product is None or any(product["size_mm"].get(key) != value for key, value in (size_mm or {}).items()):
        return None
    return {"code": code, "status": "REFERENCE_ONLY", **product}
