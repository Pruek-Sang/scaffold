"""Rules ask for traits of a house. A new catalog house must not need its name written into them."""
from __future__ import annotations

from pathlib import Path
import re

import pytest

from app.services import house_traits
from app.services.archetype_catalog import load_reference_catalog_v2
from app.services.calculators.public_price_reference import bundled_snapshot, public_rates

APP = Path(house_traits.__file__).resolve().parents[1]
# Places that still name a house. Layout templates, saved versions and appearance belong here. Lower a number
# when a rule moves to a trait. Do not raise one: ask house_traits for the property instead.
NAMED = {
    "api/brief.py": 1, "api/specs.py": 3, "services/bounded_relayout.py": 6, "services/brief_materialization.py": 1,
    "services/calculators/vehicle_opening_source.py": 1, "services/design_runs.py": 5,
    "services/electrical_placement_model.py": 1, "services/generators/ceiling_finish_model.py": 2,
    "services/hip_preliminary.py": 1, "services/house_traits.py": 2, "services/layout_gates.py": 1,
    "services/mep_design_basis.py": 1, "services/muji_preliminary.py": 1, "services/pilot_area_ledger.py": 1,
    "services/pilot_layout.py": 13, "services/pilot_stack_review.py": 1,
}


def test_every_catalog_template_gets_the_shared_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    ready = {key for key, row in load_reference_catalog_v2().items() if row["capabilities"]["pilot_layout_supported"]}
    assert ready and all(house_traits.has_template({"archetype_id": key}) for key in ready)
    assert not any(house_traits.has_template(row) for row in (None, {}, {"archetype_id": "SC-9F-NEW"}, "SC-2F-HIP"))
    # A house added to the catalog later needs no change in any rule.
    monkeypatch.setattr(house_traits, "_templates", lambda: frozenset({"SC-9F-NEW"}))
    new = {"archetype_id": "SC-9F-NEW", "frame_study": house_traits.FIXED_FRAME}
    assert house_traits.has_fixed_frame(new) and not house_traits.has_fixed_frame({**new, "frame_study": None})
    assert house_traits.house_style("SC-9F-NEW") == house_traits.HouseStyle()


def test_storeys_are_counted_from_the_plan() -> None:
    assert not house_traits.is_multi_storey({}) and not house_traits.is_multi_storey({"floors": [{"floor_number": 1}]})
    assert house_traits.is_multi_storey({"floors": [{"floor_number": 1}, {"floor_number": 2}]})


def test_rules_do_not_gain_house_names() -> None:
    ids = re.compile("|".join(re.escape(key) for key in load_reference_catalog_v2()))
    found = {path.relative_to(APP).as_posix(): count for path in APP.rglob("*.py")
             if (count := len(ids.findall(path.read_text(encoding="utf-8"))))}
    grown = {name: count for name, count in found.items() if count > NAMED.get(name, 0)}
    assert not grown, f"Ask house_traits instead of naming a house: {grown}"
    named = [row for row in public_rates(bundled_snapshot()).values()
             if re.search(r"HIP|MUJI|\bC-\d", f"{row['name']} {row['note']}")]
    assert not named, "A price row is read by every house"
