from __future__ import annotations

import logging
from pathlib import Path
from reportlab.pdfbase import pdfmetrics
from app.services.generators.thai_pdf_font import ThaiTTFont

logger = logging.getLogger("scaffold.generators.pdf_fonts")

THAI_FONT_NAME = "Sarabun"
THAI_FONT_BOLD_NAME = "Sarabun-Bold"
FALLBACK_FONT_NAME = "Helvetica"
FALLBACK_FONT_BOLD_NAME = "Helvetica-Bold"

GENERATOR_DIR = Path(__file__).resolve().parent
APP_DIR = GENERATOR_DIR.parents[1]

THAI_FONT_CANDIDATES: tuple[Path, ...] = (
    APP_DIR / "assets" / "fonts" / "Sarabun-Regular.ttf",
    APP_DIR / "assets" / "fonts" / "THSarabunNew.ttf",
    Path("/usr/share/fonts/truetype/sarabun/Sarabun-Regular.ttf"),
    Path("/usr/share/fonts/truetype/thai/Sarabun-Regular.ttf"),
)

THAI_BOLD_FONT_CANDIDATES: tuple[Path, ...] = (
    APP_DIR / "assets" / "fonts" / "Sarabun-Bold.ttf",
    APP_DIR / "assets" / "fonts" / "THSarabunNew-Bold.ttf",
    Path("/usr/share/fonts/truetype/sarabun/Sarabun-Bold.ttf"),
    Path("/usr/share/fonts/truetype/thai/Sarabun-Bold.ttf"),
)


def register_font_once(font_name: str, candidates: tuple[Path, ...]) -> str | None:
    """Register Sarabun if a packaged/system TTF exists; otherwise return None."""
    try:
        if font_name in pdfmetrics.getRegisteredFontNames():
            return font_name
    except Exception:
        pass
    for font_path in candidates:
        if not font_path.exists():
            continue
        try:
            pdfmetrics.registerFont(ThaiTTFont(font_name, str(font_path)))
            logger.info("registered_pdf_font", extra={"font": font_name, "path": str(font_path)})
            return font_name
        except Exception as exc:
            logger.warning(
                "failed_register_pdf_font",
                extra={"font": font_name, "path": str(font_path), "error": str(exc)},
            )
    return None


def get_pdf_font_name(*, bold: bool = False) -> str:
    """Return Sarabun font when available, otherwise explicit Helvetica fallback."""
    if bold:
        return register_font_once(THAI_FONT_BOLD_NAME, THAI_BOLD_FONT_CANDIDATES) or FALLBACK_FONT_BOLD_NAME
    return register_font_once(THAI_FONT_NAME, THAI_FONT_CANDIDATES) or FALLBACK_FONT_NAME
