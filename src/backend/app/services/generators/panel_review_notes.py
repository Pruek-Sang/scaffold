"""One description of the saved panel obstruction for E4 and the owner report."""

from typing import Any


def panel_swing_warning(panel: Any) -> tuple[str, str] | None:
    if not isinstance(panel, dict):
        return None
    screen = panel.get("placement_review")
    if not isinstance(screen, dict) or "door_swing" not in screen.get("obstacles", []):
        return None
    if (screen.get("status") != "review_obstruction" or screen.get("installation_verified")
            or any(not panel.get(k) or screen.get(k) != panel[k]
                   for k in ("panel_id", "floor_id", "host_wall_segment_id"))):
        raise ValueError("Panel door review does not match the issued location")
    zones = set(screen.get("door_swing_zones", []))
    names = {"cabinet": "ตัวตู้", "working_space": "พื้นที่ทำงานหน้าตู้"}
    target = "และ".join(name for key, name in names.items() if key in zones)
    return (f"{panel['panel_id']} / DOOR SWING",
            f"ชั้น {panel['floor_number']} วงเปิดประตูทับ{target or 'เขตตรวจสอบตู้ไฟ'}")
