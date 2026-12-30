"""Reader-facing references. Preserve the complete keys in the original audit metadata."""
from __future__ import annotations

import re

# Match complete machine identifiers only. A part mark, date, amount or Thai name stays intact.
OPAQUE_ID = re.compile(
    r"(?<![0-9a-f])(?:[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
    r"|[0-9a-f]{64}|[0-9a-f]{40}|[0-9a-f]{32})(?![0-9a-f])", re.I | re.ASCII,
)


def short_ids(text: str) -> str:
    """Use the same eight characters as the run reference on printed drawings."""
    return OPAQUE_ID.sub(lambda match: match[0][:8].upper(), text) if text else text


def material_label(text: str) -> str:
    """Display the material, size and slip class without the internal catalog prefix."""
    text = re.sub(r"\bFLOOR-PORCELAIN-(\d+)X(\d+)-(R\d+)\b", r"พอร์ซเลน \1×\2 \3", text)
    return (text.replace("FLOOR-WASHED-GRAVEL", "กรวดล้าง")
            .replace("CEIL-GYP9-MOIST", "ฝ้ายิปซัมทนชื้น 9 มม. (CF1-M · B2013)")
            .replace("CEIL-GYP9-STD", "ฝ้ายิปซัมธรรมดา 9 มม. (CF1 · B2011)")
            .replace("CEIL-FC4-VENTED", "ฝ้าไฟเบอร์ซีเมนต์ 4 มม. ระบายอากาศ (B2019)")
            .replace("PILE-I22-21", "เสาเข็ม I-22 ยาว 21 ม. (เทียบสมมติฐาน)")
            .replace("STORM-CHAMBER-600", "บ่อพักท่อระบายน้ำฝน ค.ส.ล. 60×60 ซม. (เทียบสมมติฐาน)")
            .replace("JBOX-4X4", "บ็อกซ์พักสาย 4×4 นิ้ว")
            .replace("wall_brick_150_nonbearing", "ผนังอิฐ 150 มม. ไม่รับน้ำหนัก")
            .replace("finish.roof.", "ผิวหลังคา "))


def equipment_label(text: str) -> str:
    text = re.sub(r"th-equipment-(\d{4})(\d\d)(\d\d)\b",
                  lambda m: f"ข้อมูลอุปกรณ์ {m[3]}/{m[2]}/{int(m[1]) + 543}", text)
    return re.sub(r"FX-([A-F0-9]{8})-kitchen_sink-(\d+)\b", r"จุด \1/\2", short_ids(text))


def project_label(name: str, code: str) -> str:
    """Avoid printing the generated project key twice when it is already in the name."""
    title = short_ids(name)
    if not code or code == "-" or (OPAQUE_ID.search(code) and (name or "").endswith(code)):
        return title or short_ids(code)
    return f"{title} ({short_ids(code)})"


def price_edition(version: str) -> str:
    """Show the reference year and revision date instead of the internal catalog key."""
    match = re.fullmatch(r"TH-FY(\d{4})-OBEC-GOV-(\d{4})(\d{2})(\d{2})-v(\d+)", version)
    if match is None:
        return short_ids(version)
    year, yyyy, mm, dd, revision = match.groups()
    return f"ปี {year} · {dd}/{mm}/{int(yyyy) + 543} รุ่น {revision}"

