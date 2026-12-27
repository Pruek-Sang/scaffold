"""The 77 provinces of Thailand, their price and soil region, and the province that a Thai brief names."""
from __future__ import annotations

import re

# The six geographic regions of Thailand, in the codes of the price and soil profiles.
_REGIONS = {
    "north": "เชียงราย เชียงใหม่ น่าน พะเยา แพร่ แม่ฮ่องสอน ลำปาง ลำพูน อุตรดิตถ์",
    "northeast": "กาฬสินธุ์ ขอนแก่น ชัยภูมิ นครพนม นครราชสีมา บึงกาฬ บุรีรัมย์ มหาสารคาม มุกดาหาร ยโสธร ร้อยเอ็ด เลย "
                 "ศรีสะเกษ สกลนคร สุรินทร์ หนองคาย หนองบัวลำภู อำนาจเจริญ อุดรธานี อุบลราชธานี",
    "central_bkk": "กรุงเทพมหานคร กำแพงเพชร ชัยนาท นครนายก นครปฐม นครสวรรค์ นนทบุรี ปทุมธานี พระนครศรีอยุธยา พิจิตร "
                   "พิษณุโลก เพชรบูรณ์ ลพบุรี สมุทรปราการ สมุทรสงคราม สมุทรสาคร สระบุรี สิงห์บุรี สุโขทัย สุพรรณบุรี "
                   "อ่างทอง อุทัยธานี",
    "east": "จันทบุรี ฉะเชิงเทรา ชลบุรี ตราด ปราจีนบุรี ระยอง สระแก้ว",
    "west": "กาญจนบุรี ตาก ประจวบคีรีขันธ์ เพชรบุรี ราชบุรี",
    "south": "กระบี่ ชุมพร ตรัง นครศรีธรรมราช นราธิวาส ปัตตานี พังงา พัทลุง ภูเก็ต ยะลา ระนอง สงขลา สตูล สุราษฎร์ธานี",
}
PROVINCE_REGION = {name: region for region, names in _REGIONS.items() for name in names.split()}
PROVINCE_ALIASES = {
    "กทม": "กรุงเทพมหานคร", "กทม.": "กรุงเทพมหานคร", "กรุงเทพ": "กรุงเทพมหานคร", "กรุงเทพฯ": "กรุงเทพมหานคร",
    "bangkok": "กรุงเทพมหานคร", "อยุธยา": "พระนครศรีอยุธยา", "โคราช": "นครราชสีมา", "korat": "นครราชสีมา",
}
# These names are also everyday words, so they count only after จังหวัด or จ.
_WORDS = ("เลย", "ตาก", "น่าน", "แพร่")


def _choice(names: list[str]) -> str:
    return "(" + "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True)) + ")"


_LABEL = r"(?:จังหวัด|(?<![ก-๙])จ\.)\s*"
_EVERY = _choice([*PROVINCE_REGION, *PROVINCE_ALIASES])
_CLEAR = _choice([name for name in (*PROVINCE_REGION, *PROVINCE_ALIASES) if name not in _WORDS])
_NOT_HERE = re.compile(rf"ไม่(?:ได้|ต้องการ|อยาก)?\s*(?:สร้าง|ปลูก|อยู่)\s*(?:ที่|ใน)?\s*(?:{_LABEL}{_EVERY}|{_CLEAR})", re.I)
_LABELLED = re.compile(_LABEL + _EVERY, re.I)
_SITE = re.compile(rf"(?:(?:สร้าง|ปลูก)(?:บ้าน)?\s*(?:ที่|ใน)|ที่ดิน\s*(?:ตั้ง)?(?:อยู่)?\s*(?:ที่|ใน)?|ตั้งอยู่\s*(?:ที่|ใน)?)\s*{_CLEAR}", re.I)
_NEAR = re.compile(rf"(?:ที่|ใน|อยู่|แถว)\s*{_CLEAR}", re.I)


def find_province(text: str) -> str | None:
    """The province of the site in a brief. Two different answers leave it open for the owner."""
    text = _NOT_HERE.sub(" ", text)
    for patterns in ((_LABELLED, _SITE), (_NEAR,)):
        found = {PROVINCE_ALIASES.get(name.lower(), name) for pattern in patterns for name in pattern.findall(text)}
        if found:
            return found.pop() if len(found) == 1 else None
    return None
