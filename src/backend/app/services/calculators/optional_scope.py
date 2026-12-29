"""Read-only alternatives for a specific frozen project, spec, run and BOQ edition."""
from __future__ import annotations

from collections import Counter
from decimal import Decimal
import unicodedata
from typing import TYPE_CHECKING, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from app.core.money import line_total_thb, sum_thb
from app.services.calculators.boq_selection import FLOOR_USES, floor_code
from app.services.communication_layout import scope_note

if TYPE_CHECKING:
    from app.services.generators.base import GeneratorInput


# No quantity, rate or purchase decision is inferred from another run.
_SCOPES = {
    "FENCE": ("รั้ว", "ม.", "หักช่องประตูออกจากความยาวรั้ว ระบุแนว วัสดุ ความสูงและฐาน"),
    "GATE": ("ประตูรั้ว", "ชุด", "ระบุช่องคนหรือรถ ระบบเปิด และหักจุดจ่ายมอเตอร์เดิม"),
    "YARD": ("ลานเพิ่มเติม", "ตร.ม.", "เฉพาะผิวใหม่นอกที่จอดรถและเฉลียง ระบุขอบเขตและแยกงานระบายน้ำ"),
    "LIGHT": ("ไฟภายนอก", "จุด", "หักโคม ลานจอด ระเบียงและวงจรที่แบบเดิมนับไว้"),
    "DATA": ("ระบบสื่อสาร", "จุด", "แยกจุดเครือข่าย ตู้ สาย และท่อร่วมกับกล้อง"),
    "CCTV": ("กล้องวงจรปิด", "จุด", "แยกตัวกล้องและเครื่องบันทึก หักสายและท่อที่นับในงานสื่อสาร"),
    "PV": ("โซลาร์", "ชุด", "แยกเตรียมท่อกับติดตั้ง หักงานตู้ ท่อและอินเวอร์เตอร์เดิม"),
    "EV": ("จุดชาร์จ EV", "จุด", "ทวนเครื่องชาร์จ พิกัด วงจรและเมนเดิม"),
    "BACKUP": ("ไฟสำรอง", "ชุด", "ระบุโหลดและเวลาสำรอง หักแบตเตอรี่และอินเวอร์เตอร์ที่รวมใน PV"),
    "LPS": ("ป้องกันฟ้าผ่า", "ชุด", "ให้วิศวกรประเมินความเสี่ยง แยกสายดินและอุปกรณ์ป้องกันที่มีอยู่"),
}


class ScopeLine(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)

    code: str
    decision: Literal["PENDING", "SKIP", "ADD"] = "PENDING"
    pv_stage: Literal["ready", "installed"] | None = None
    # One distinct work/location key per claimed asset, also for shared routes.
    refs: str = Field(default="", max_length=512)
    detail: str = Field(default="", max_length=280)
    quantity: Decimal | None = Field(default=None, gt=0, max_digits=9, decimal_places=3)
    rate: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    source: str = Field(default="", max_length=200)
    checked: StrictBool = False

    @model_validator(mode="after")
    def validate_line(self) -> ScopeLine:
        if self.code not in _SCOPES or (self.pv_stage and self.code != "PV"):
            raise ValueError("Invalid optional scope or PV choice")
        if self.quantity is not None and self.code not in {"FENCE", "YARD"} and self.quantity % 1:
            raise ValueError("Whole units required")
        if self.decision != "ADD" and (self.quantity or self.rate or self.checked or self.pv_stage):
            raise ValueError("Only a selected scope may have a cost decision")
        return self


class OptionalDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    spec_id: UUID
    run_id: UUID
    edition: str = Field(min_length=1, max_length=128)
    rows: list[ScopeLine] = Field(max_length=len(_SCOPES))

    @model_validator(mode="after")
    def unique_codes(self) -> OptionalDraft:
        if len({x.code for x in self.rows}) != len(self.rows):
            raise ValueError("Only one net addition per scope")
        return self


class ScopeDecision(ScopeLine):
    label: str
    unit: str
    status: Literal["PENDING", "SKIP", "PROVISIONAL", "REVIEW", "UNPRICED"]
    reason: str
    amount_thb: float | None = None


class OptionalReview(BaseModel):
    project_id: UUID
    spec_id: UUID
    run_id: UUID
    edition: str
    payable: Literal[False] = False
    status: Literal["PROVISIONAL", "INCOMPLETE"]
    rows: list[ScopeDecision]
    base_total_thb: float
    additional_before_vat_thb: float
    additional_vat_thb: float
    combined_total_thb: float


def _norm(value: str) -> str:
    return unicodedata.normalize("NFKC", value).strip().casefold()


def _value(value: Any) -> Any:
    return value.get("value") if isinstance(value, dict) else value


def _facts(data: GeneratorInput) -> tuple[str, str]:
    spec = data.spec_json
    solar = data.calc_results.get("solar") or {}
    sources = (data.calc_results.get("boq") or {}).get("items") or []
    sl = spec.get("solar") or {}
    intent = (_value(spec.get("solar_intent")) or _value(sl.get("intent") if isinstance(sl, dict) else None))
    modes = {str(x).lower() for x in (intent, solar.get("intent")) if x}
    pv = next(iter(modes)) if len(modes) == 1 else "unknown"
    if solar.get("installed") or any(
        row.get("system") == "solar_installed" or str(row.get("catalog_code")).startswith("ELEC-SOLAR-")
        for row in sources
    ):
        pv = "installed"
    program = spec.get("program") or {}
    ev = _value(spec.get("has_ev"))
    if ev is None and isinstance(program, dict):
        ev = _value(program.get("has_ev"))
    circuits = (data.calc_results.get("electrical") or {}).get("circuits") or []
    if data.has_ev or any(row.get("kind") == "ev_charger" or row.get("system") == "ev"
                          for row in sources) or any(
        (c.get("load_type") or c.get("type")) == "ev_charger" for c in circuits
    ):
        ev = True
    return pv, "yes" if ev is True else "no" if ev is False else "unknown"


def _cabling_priced(review: dict[str, Any]) -> bool:
    return any(str(row.get("ref")).startswith("communication.")
               for row in (review.get("boq_budget") or {}).get("items") or [])


def optional_context(data: GeneratorInput, review: dict[str, Any]) -> dict[str, Any] | None:
    if not data.spec_id or review.get("status") != "PRELIMINARY" or review.get("run") != str(data.design_run_id):
        return None
    pv, ev = _facts(data)
    points = (data.calc_results.get("electrical") or {}).get("communication_layout")
    budget = review.get("boq_budget") or {}
    refs = {row.get("ref") for row in budget.get("items") or []}
    gaps = set(budget.get("equipment_gaps") or [])
    required = {"communication.rack", "communication.outlet", "communication.cable",
                "communication.conduit", "communication.work"}
    priced = required <= refs and not any(gap == "communication" or gap.startswith("communication.") for gap in gaps)
    minimum = "communication.work.minimum_three_points" in gaps
    return {
        "project_id": str(data.project_id), "spec_id": str(data.spec_id), "run_id": str(data.design_run_id),
        "edition": review["edition"], "solar": pv, "ev": ev,
        "scopes": [{"code": code, "label": label, "unit": unit,
                    "hint": hint + scope_note(points, code, priced=priced, below_minimum=minimum)}
                   for code, (label, unit, hint) in _SCOPES.items()],
    }


def _existing(data: GeneratorInput, review: dict[str, Any]) -> set[str]:
    """Use identity, not equal areas (e.g. FL3 and FL4), to detect overlap."""
    budget = review.get("boq_budget") or {}
    refs: set[str] = set()
    for row in [*review["prices"], *review["pending"], *review["scope"],
                *budget.get("items", []), *budget.get("covered", [])]:
        for key in ("ref", "code"):
            if row.get(key):
                refs.add(_norm(str(row[key])))
    for source in (data.calc_results.get("boq") or {}).get("items", []):
        for key in ("item_id", "quantity_evidence_id", "catalog_code"):
            if source.get(key):
                refs.add(_norm(str(source[key])))
        for obj in source.get("quantity_source_ids") or []:
            refs.add(_norm(str(obj)))
    electrical = data.calc_results.get("electrical") or {}
    for device in electrical.get("coordination_devices") or []:
        for key in ("id", "label", "circuit_id"):
            if device.get(key):
                refs.add(_norm(str(device[key])))
    layout = electrical.get("communication_layout") or {}
    if layout.get("rack") and _cabling_priced(review):
        # The bodies of cameras and WiFi units are not in the budget, so their marks stay free to add.
        refs.update(_norm(row["mark"]) for row in [layout["rack"], *layout["points"]]
                    if row.get("kind", "rack") in {"rack", "data_tv"})
    for circuit in electrical.get("circuits") or []:
        if circuit.get("circuit_id"):
            refs.add(_norm(str(circuit["circuit_id"])))
    # Include both raw and prefixed device IDs on older snapshots.
    refs.update({r.removeprefix("device.") for r in refs if r.startswith("device.")})
    return refs


# A reader names an outdoor room by its use as often as by its code. The floor groups are those of the BOQ.
_OUTDOOR_USES = {
    "FL3": ("parking", "carport", "garage", "ที่จอดรถ", "ลานจอดรถ", "โรงจอดรถ", "โรงรถ"),
    "FL4": ("terrace", "balcony", "porch", "veranda", "เฉลียง", "ระเบียง"),
}


def _paved(data: GeneratorInput) -> set[str]:
    """Name every floor surface that the frozen BOQ already measures.

    A surface is known by its evidence, item or room identity, never by its area.
    """
    from app.services.generators.thai_boq_forms import estimate_room_label

    refs: set[str] = set()
    room_ids: set[str] = set()
    for source in (data.calc_results.get("boq") or {}).get("items", []):
        if "floor_finish" not in (source.get("section"), source.get("kind")):
            continue
        refs.update(_norm(str(source[key])) for key in ("item_id", "quantity_evidence_id")
                    if source.get(key))
        trace = source.get("quantity_trace")
        if isinstance(trace, dict):
            room_ids.update(_norm(str(key)) for key in trace)
    snapshot = data.spec_json.get("architecture_geometry")
    frozen = snapshot.get("rooms") if isinstance(snapshot, dict) else None
    for room in [*(getattr(data, "rooms", None) or []), *(frozen or [])]:
        if _norm(str(room.get("id") or room.get("room_id") or "")) not in room_ids:
            continue
        use = floor_code(room.get("room_type") or room.get("type")) or ""
        # The floor plan and BOQ-ARCH print the surface code, such as FL3, and the name of its use.
        names = (room.get("room_code"), room.get("name"), estimate_room_label(room),
                 estimate_room_label({"name": room.get("name")}), use, *FLOOR_USES.get(use, ())[1:2],
                 *_OUTDOOR_USES.get(use, ()))
        refs.update(_norm(str(name)) for name in names if name)
    return refs | room_ids


def _hold(row: ScopeLine, refs: list[str], existing: set[str],
          claims: Counter[str], pv: str, ev: str) -> str:
    if row.code == "EV" and ev != "no":
        return "มี EV ในแบบเดิมแล้ว" if ev == "yes" else "ยังตรวจสถานะ EV ของรุ่นนี้ไม่ได้"
    if row.code == "PV":
        if not row.pv_stage or pv not in {"ready", "installed", "none"}:
            return "ตรวจขอบเขตโซลาร์ที่เลือกกับระบบเดิมก่อน"
        if pv == "installed" or pv == row.pv_stage:
            return "แบบเดิมมีงานโซลาร์ระดับนี้แล้ว"
    if not refs or not all(refs) or not row.detail:
        return "ระบุรหัสงาน ตำแหน่งและขอบเขตที่เพิ่ม"
    for ref in refs:
        if ref in existing:
            return f"ซ้ำกับงานหรืออุปกรณ์เดิม · {ref}"
        if claims[ref] != 1:
            return f"รหัสซ้ำในงานเพิ่ม · {ref}"
    if not row.quantity or not row.checked:
        return "รอปริมาณสุทธิและการตรวจงานซ้ำ"
    return ""


def optional_review(data: GeneratorInput, review: dict[str, Any], draft: OptionalDraft) -> OptionalReview:
    """Compute a scenario against the replayed BOQ. Never post into a saved run."""
    from app.services.generators.estimate_scope import additional_vat

    context = optional_context(data, review)
    if (not context or (data.project_id, data.spec_id, data.design_run_id, context["edition"]) !=
            (draft.project_id, draft.spec_id, draft.run_id, draft.edition)):
        raise ValueError("Different or incomplete source BOQ")

    budget = review.get("boq_budget") or {}
    if budget and (budget.get("run") != str(data.design_run_id) or budget.get("payable") is not False
                   or budget.get("project_total_thb") != review["priced_total_thb"]):
        raise ValueError("Mismatched base budget")

    existing = _existing(data, review)
    paved = _paved(data)
    by_code = {row.code: row for row in draft.rows}
    keys = {row.code: [_norm(ref) for ref in row.refs.split(",")]
            for row in draft.rows if row.decision == "ADD"}
    claims = Counter(ref for refs in keys.values() for ref in refs)
    decisions: list[ScopeDecision] = []
    for code, (label, unit, _) in _SCOPES.items():
        row = by_code.get(code) or ScopeLine(code=code)
        result = ScopeDecision(**row.model_dump(), label=label, unit=unit, status="PENDING", reason="รอตัดสินใจ")
        if row.decision == "SKIP":
            result.status, result.reason = "SKIP", "ไม่เพิ่ม"
        elif row.decision == "ADD":
            # Only paving can repeat a floor finish. A lamp may still name the bay it lights.
            known = existing | paved if code == "YARD" else existing
            hold = _hold(row, keys[code], known, claims, context["solar"], context["ev"])
            if hold or row.quantity is None:
                result.status, result.reason = "REVIEW", hold
            elif not row.rate or not row.source:
                result.status, result.reason = "UNPRICED", "รอราคาและเอกสารอ้างอิง"
            else:
                amount = line_total_thb(row.quantity, row.rate)
                if amount > 0:
                    result.amount_thb = amount
                    result.status, result.reason = "PROVISIONAL", "ประมาณการก่อน VAT · รอยืนยัน"
                else:
                    result.status, result.reason = "REVIEW", "มูลค่าต่ำกว่าหน่วยสตางค์"
        decisions.append(result)

    extra = sum_thb(r.amount_thb for r in decisions if r.amount_thb is not None)
    base = budget.get("budget_total_thb", review["priced_total_thb"])
    subtotal = sum_thb((review["subtotal_thb"], budget.get("subtotal_thb", 0)))
    included = sum_thb((review["included_thb"], budget.get("vat_included_base_thb", 0)))
    vat = sum_thb((additional_vat(sum_thb((subtotal, extra)), included),
                   -review["vat_thb"], -budget.get("vat_thb", 0)))
    if sum_thb((subtotal, review["vat_thb"], budget.get("vat_thb", 0))) != base or vat < 0:
        raise ValueError("Invalid base budget")
    incomplete = (budget.get("status") == "INCOMPLETE" or
                  (not budget and (review["pending"] or review.get("scope_open_count"))) or
                  any(r.status in {"REVIEW", "UNPRICED"} for r in decisions))
    return OptionalReview(
        **draft.model_dump(exclude={"rows"}), rows=decisions,
        status="INCOMPLETE" if incomplete else "PROVISIONAL",
        base_total_thb=base, additional_before_vat_thb=extra, additional_vat_thb=vat,
        combined_total_thb=sum_thb((base, extra, vat)),
    )
