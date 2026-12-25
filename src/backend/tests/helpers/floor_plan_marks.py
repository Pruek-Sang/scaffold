"""Read the grid bubbles and the section badges back from the ink of a floor plan page."""

from math import hypot

PT_PER_MM = 72 / 25.4
BUBBLE_MM, BADGE_MM = 3.0, 2.6


def _circles(page, radius_mm: float) -> list[tuple[float, float]]:
    found = []
    for drawing in page.get_drawings():
        rect = drawing["rect"]
        if ([item[0] for item in drawing["items"]] == ["c"] * 4 and abs(rect.width - rect.height) < 0.1
                and abs(rect.width / PT_PER_MM - 2 * radius_mm) < 0.05):
            found.append(((rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2))
    return found


def badge_gaps_mm(page) -> tuple[int, int, float]:
    """Bubbles, badges, and the least paper distance between the edge of a badge and of a bubble."""
    bubbles, badges = _circles(page, BUBBLE_MM), _circles(page, BADGE_MM)
    least = min((hypot(x - u, y - v) / PT_PER_MM - BUBBLE_MM - BADGE_MM for x, y in badges for u, v in bubbles),
                default=float("inf"))
    return len(bubbles), len(badges), least
