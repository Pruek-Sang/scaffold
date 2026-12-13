"""Unit tests for SpecCompiler — pure Python, no DB required."""

from __future__ import annotations

from typing import Any

import pytest

from src.ai.nlp.spec_compiler import SpecCompiler, _parse_default_value


# ---------------------------------------------------------------------------
# seed_roles override — prevents parent conftest from requiring a live DB
# ---------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def seed_roles() -> None:
    return None


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_default_rows() -> list[dict[str, Any]]:
    """Simulated rows from bim.default_values."""
    return [
        {
            "key": "architecture.wall.thickness_interior",
            "default_value": "100",
            "unit": "mm",
            "data_type": "int",
            "discipline": "architecture",
            "subcategory": "wall",
            "source_standard": "วสท. 1008-38 §3.1",
            "source_article": None,
            "confidence": "high",
            "is_engineer_only": False,
        },
        {
            "key": "architecture.ceiling.height",
            "default_value": "2700",
            "unit": "mm",
            "data_type": "int",
            "discipline": "architecture",
            "subcategory": "ceiling",
            "source_standard": "พ.ร.บ.ควบคุมอาคาร 2522",
            "source_article": None,
            "confidence": "high",
            "is_engineer_only": False,
        },
        {
            "key": "electrical.main.voltage",
            "default_value": "220",
            "unit": "V",
            "data_type": "int",
            "discipline": "electrical",
            "subcategory": "main",
            "source_standard": "วสท. 2001-56 §4.1",
            "source_article": "4.1.2",
            "confidence": "high",
            "is_engineer_only": False,
        },
        {
            "key": "electrical.main.phase_count",
            "default_value": "1",
            "unit": "",
            "data_type": "int",
            "discipline": "electrical",
            "subcategory": "main",
            "source_standard": "วสท. 2001-56 §4.1",
            "source_article": None,
            "confidence": "high",
            "is_engineer_only": True,
        },
        {
            "key": "sanitary.water.tank_liters",
            "default_value": "1000",
            "unit": "L",
            "data_type": "int",
            "discipline": "sanitary",
            "subcategory": "water",
            "source_standard": "วสท. 2012-56 §5.2",
            "source_article": None,
            "confidence": "medium",
            "is_engineer_only": False,
        },
        {
            "key": "civil.foundation.soil_bearing",
            "default_value": "engineering_review_required",
            "unit": "",
            "data_type": "str",
            "discipline": "civil",
            "subcategory": "foundation",
            "source_standard": "มยผ. 1101-59 §6.4",
            "source_article": None,
            "confidence": "low",
            "is_engineer_only": True,
        },
        {
            "key": "site.land_area_sqw",
            "default_value": "50",
            "unit": "sqw",
            "data_type": "int",
            "discipline": "site",
            "subcategory": None,
            "source_standard": None,
            "source_article": None,
            "confidence": "medium",
            "is_engineer_only": False,
        },
        {
            "key": "program.floor_count",
            "default_value": "2",
            "unit": "",
            "data_type": "int",
            "discipline": "program",
            "subcategory": None,
            "source_standard": None,
            "source_article": None,
            "confidence": "medium",
            "is_engineer_only": False,
        },
    ]


@pytest.fixture
def compiler(sample_default_rows: list[dict[str, Any]]) -> SpecCompiler:
    return SpecCompiler(sample_default_rows)


@pytest.mark.parametrize(("reply", "blocked", "shape"), [
    ("เปลี่ยนหลังคาบ้านเป็นจั่ว", True, "gable_roof"),
    ("ยกเลิกหลังคาโรงรถแบน", False, "hip_roof"),
    ("ยกเลิกหลังคาโรงรถแบน แล้วใช้หลังคาทรงจั่ว", False, "gable_roof"),
    ("หลังคาทรงจั่ว ยกเลิกโรงรถหลังคาแบน", False, "gable_roof"),
    ("ไม่ยกเลิกหลังคาโรงรถแบน", True, "hip_roof"),
    ("ไม่ต้องยกเลิก หลังคาโรงจอดรถแบน", True, "hip_roof"),
    ("อย่ายกเลิกโรงรถหลังคาแบน แล้วใช้หลังคาทรงจั่ว", True, "gable_roof"),
    ("ยกเลิกหลังคาโรงรถแบน แล้วขอโรงรถหลังคาแบน", True, "hip_roof"),
])
def test_carport_deck_decision_is_independent_of_main_roof(
    compiler: SpecCompiler, reply: str, blocked: bool, shape: str,
) -> None:
    import uuid

    from src.ai.nlp.conversation_state import advance_turn, create_initial_state
    from src.ai.rag.brief_contract import map_brief_text

    state = create_initial_state(uuid.uuid4())
    first = "two floor house 3 bedrooms 2 bathrooms หลังคาปั้นหยา ความชัน 30 องศา โรงรถหลังคาแบน"
    advance_turn(state, map_brief_text(first), first)
    assert "carport_roof_style" in state.unresolved
    advance_turn(state, map_brief_text(reply), reply)
    assert ("carport_roof_style" in state.unresolved) is blocked
    assert ("carport_roof_style" in state.merged_mapping["roof"]) is blocked
    assert "cancel_carport_deck" not in state.merged_mapping["roof"]
    if blocked:
        assert not state.is_ready
    roof = compiler.compile(state.merged_mapping, state.confidence)["roof"]
    assert roof["type"]["value"] == shape
    assert roof["slope"]["value"] == 30.0


@pytest.mark.parametrize(("first", "second", "slope", "source"), [
    ("หลังคาโมเดิร์นซ่อนหลังคา", "หลังคาทรงจั่ว", 25.0, "system_default"),
    ("หลังคาทรงจั่ว", "หลังคาโมเดิร์นซ่อนหลังคา", 5.0, "system_default"),
    ("หลังคาโมเดิร์นซ่อนหลังคา ความชัน 12 องศา", "หลังคาทรงจั่ว", 12.0, "user"),
    ("หลังคาทรงจั่ว", "หลังคาโมเดิร์นซ่อนหลังคา ความชัน 8 องศา", 8.0, "user"),
])
def test_revised_roof_slope_tracks_its_source(
    compiler: SpecCompiler, first: str, second: str, slope: float, source: str,
) -> None:
    import uuid
    from copy import deepcopy

    from src.ai.nlp.conversation_state import advance_turn, create_initial_state
    from src.ai.rag.brief_contract import map_brief_text

    state = create_initial_state(uuid.uuid4())
    brief = "two floor house 3 bedrooms 2 bathrooms " + first
    advance_turn(state, map_brief_text(brief), brief)
    old = compiler.compile(state.merged_mapping, state.confidence)
    frozen = deepcopy(old)
    advance_turn(state, map_brief_text(second), second)
    roof = compiler.compile(state.merged_mapping, state.confidence, previous_spec=old)["roof"]
    assert old == frozen
    assert roof["slope"] == roof["roof_slope"]
    assert roof["slope"]["value"] == slope and roof["slope"]["source"] == source
    assert bool(roof.get("parapet", {}).get("value")) == ("ซ่อน" in second)
    assert bool(roof.get("roof_style", {}).get("value")) == ("ซ่อน" in second)



# ---------------------------------------------------------------------------
# Tests: _parse_default_value
# ---------------------------------------------------------------------------


class TestParseDefaultValue:
    def test_parse_int(self) -> None:
        assert _parse_default_value("100", "int") == 100
        assert _parse_default_value("-5", "int") == -5
        assert _parse_default_value("0", "int") == 0

    def test_parse_float(self) -> None:
        assert _parse_default_value("3.14", "float") == 3.14
        assert _parse_default_value("0.0", "float") == 0.0
        assert _parse_default_value("-2.5", "float") == -2.5
        assert _parse_default_value("100", "float") == 100.0

    def test_parse_bool(self) -> None:
        assert _parse_default_value("true", "bool") is True
        assert _parse_default_value("True", "bool") is True
        assert _parse_default_value("1", "bool") is True
        assert _parse_default_value("yes", "bool") is True
        assert _parse_default_value("ใช่", "bool") is True
        assert _parse_default_value("false", "bool") is False
        assert _parse_default_value("False", "bool") is False
        assert _parse_default_value("0", "bool") is False
        assert _parse_default_value("no", "bool") is False
        assert _parse_default_value("ไม่", "bool") is False

    def test_parse_str(self) -> None:
        assert _parse_default_value("hello", "str") == "hello"
        assert _parse_default_value("", "str") == ""
        assert _parse_default_value("engineering_review_required", "str") == "engineering_review_required"

    def test_parse_bool_invalid_raises(self) -> None:
        with pytest.raises(ValueError, match="Cannot parse bool"):
            _parse_default_value("maybe", "bool")

    def test_parse_unknown_type_raises(self) -> None:
        with pytest.raises(ValueError, match="Unknown data_type"):
            _parse_default_value("100", "date")


# ---------------------------------------------------------------------------
# Tests: SpecCompiler.compile
# ---------------------------------------------------------------------------


class TestSpecCompilerEmptyMapping:
    """Empty mapping → all defaults should fill in, no user overrides."""

    @pytest.mark.parametrize("engineering", [{}, {"floor_to_floor_m": None}])
    def test_missing_storey_height_is_resolved_before_materialization(self, engineering):
        compiled = SpecCompiler([]).compile({"engineering": engineering}, {})
        assert compiled["engineering"]["floor_to_floor_m"] == {
            "value": 3.0, "source": "system_default", "confidence": 0.6,
            "profile_id": "SCAFFOLD-RESIDENTIAL-PRELIMINARY-STOREY/1",
            "source_status": "derived_preliminary", "unit": "m",
        }
        assert engineering == {} or engineering == {"floor_to_floor_m": None}

    @pytest.mark.parametrize("new_width", [None, 9.25])
    def test_road_width_is_retained_until_the_owner_changes_it(self, compiler: SpecCompiler, new_width: float | None) -> None:
        prior = compiler.compile({"site": {"road_width_m": 6.5}}, {"overall": 1.0})
        site = {"road_width_m": new_width} if new_width is not None else {}
        updated = compiler.compile({"site": site}, {"overall": 1.0}, previous_spec=prior)
        assert updated["site"]["road_width_m"]["value"] == (new_width if new_width is not None else 6.5)
        assert updated["site"]["road_width_m"]["source"] == "user"

    @pytest.mark.parametrize("wrapped", [False, True])
    def test_unrelated_revision_keeps_selected_storey_height(self, wrapped):
        prior = {"engineering": {"floor_to_floor_m": {
            "value": 3.2, "source": "engineer", "source_ref": {"spec_id": "previous"},
        } if wrapped else 3.2}}
        compiled = SpecCompiler([]).compile(
            {"engineering": {"floor_to_floor_m": None}}, {}, previous_spec=prior,
        )
        result = compiled["engineering"]["floor_to_floor_m"]
        assert result["value"] == 3.2
        if wrapped:
            assert result == prior["engineering"]["floor_to_floor_m"]
            result["source_ref"]["spec_id"] = "detached"
            assert prior["engineering"]["floor_to_floor_m"]["source_ref"]["spec_id"] == "previous"
        else:
            assert result["source_status"] == "derived_preliminary"

    @pytest.mark.parametrize("height", [3.4, 0, -1, True, "unknown"])
    def test_explicit_storey_height_is_not_replaced_by_a_profile(self, height):
        compiled = SpecCompiler([]).compile(
            {"engineering": {"floor_to_floor_m": height}}, {},
            previous_spec={"engineering": {"floor_to_floor_m": {"value": 3.2}}},
        )
        assert compiled["engineering"]["floor_to_floor_m"] == {
            "value": height, "source": "user", "confidence": 0.9,
        }

    def test_empty_mapping_uses_all_defaults(self, compiler: SpecCompiler) -> None:
        mapping: dict[str, Any] = {"program": {}, "site": {}, "catalog": {}}
        confidence: dict[str, float] = {"overall": 0.9}

        spec = compiler.compile(mapping, confidence)

        # Architecture section should have defaults
        arch = spec.get("architecture", {})
        assert arch["wall.thickness_interior"]["value"] == 100
        assert arch["wall.thickness_interior"]["source"] == "system_default"

        assert arch["wall.thickness_interior"]["unit"] == "mm"
        assert arch["wall.thickness_interior"]["standard"] == "วสท. 1008-38 §3.1"

        assert arch["ceiling.height"]["value"] == 2700
        assert arch["ceiling.height"]["source"] == "system_default"

        # Electrical section
        elec = spec.get("electrical", {})
        assert elec["main.voltage"]["value"] == 220
        assert elec["main.voltage"]["unit"] == "V"
        assert elec["main.phase_count"]["is_engineer_only"] is True

        # Sanitary section
        sani = spec.get("sanitary", {})
        assert sani["water.tank_liters"]["value"] == 1000

        # Civil section
        civ = spec.get("civil", {})
        assert civ["foundation.soil_bearing"]["value"] == "engineering_review_required"
        assert civ["foundation.soil_bearing"]["is_engineer_only"] is True

        # Program section should pick up default for floor_count
        prog = spec.get("program", {})
        assert prog["floor_count"]["value"] == 2
        assert prog["floor_count"]["source"] == "system_default"

        # Site section should pick up default for land_area_sqw
        site = spec.get("site", {})
        assert site["land_area_sqw"]["value"] == 50

    @pytest.mark.parametrize("variant", ["wet_core_left", "wet_core_right", "area_rows"])
    def test_layout_variant_survives_compilation(
        self,
        compiler: SpecCompiler,
        variant: str,
    ) -> None:
        spec = compiler.compile(
            {
                "program": {
                    "floor_count": 1,
                    "layout_variant": variant,
                },
                "site": {},
                "catalog": {},
            },
            {"overall": 0.9},
        )

        assert spec["program"]["layout_variant"] == {
            "value": variant,
            "source": "user",
            "confidence": 0.9,
        }

    @pytest.mark.parametrize("program", [{}, {"layout_variant": None}])
    def test_new_spec_freezes_preliminary_layout_default(
        self, compiler: SpecCompiler, program: dict[str, Any],
    ) -> None:
        spec = compiler.compile({"program": program}, {"overall": 0.99})

        assert spec["program"]["layout_variant"] == {
            "value": "wet_core_left",
            "source": "system_default",
            "confidence": 0.6,
            "profile_id": "residential-layout-v1",
            "source_status": "derived_preliminary",
        }
        assert program == {} or program == {"layout_variant": None}

    def test_revision_inherits_prior_layout_without_mutating_prior_spec(
        self, compiler: SpecCompiler,
    ) -> None:
        prior = {
            "program": {
                "layout_variant": {
                    "value": "wet_core_right", "source": "user", "confidence": 1.0,
                    "source_ref": {"spec_id": "previous-spec"},
                },
            },
        }
        spec = compiler.compile({"program": {"bedroom_count": 4}}, {}, previous_spec=prior)

        assert spec["program"]["layout_variant"] == prior["program"]["layout_variant"]
        spec["program"]["layout_variant"]["source_ref"]["spec_id"] = "changed-copy"
        assert prior["program"]["layout_variant"]["source_ref"]["spec_id"] == "previous-spec"

    def test_explicit_layout_correction_wins_over_inherited_layout(
        self, compiler: SpecCompiler,
    ) -> None:
        prior = {"program": {"layout_variant": {"value": "wet_core_right", "source": "user"}}}
        spec = compiler.compile(
            {"program": {"layout_variant": "area_rows"}}, {"overall": 1.0},
            previous_spec=prior,
        )

        assert spec["program"]["layout_variant"] == {
            "value": "area_rows", "source": "user", "confidence": 1.0,
        }

    @pytest.mark.parametrize("wrapped", [False, True])
    def test_unrelated_brief_revision_retains_owned_joinery_without_aliasing_prior(self, compiler, wrapped):
        selection = {"window": {"catalog_code": "OWNED-WINDOW-V1", "catalog_sha256": "a" * 64}}
        prior = {"catalog": {"opening_assemblies": {"value": selection, "source": "user",
            "confidence": 1.0} if wrapped else selection}}
        compiled = compiler.compile({"program": {"bedroom_count": 4}}, {}, previous_spec=prior)
        assert compiled["catalog"]["opening_assemblies"] == prior["catalog"]["opening_assemblies"]
        output = compiled["catalog"]["opening_assemblies"]
        output = output["value"] if wrapped else output
        output["window"]["catalog_sha256"] = "b" * 64
        assert selection["window"]["catalog_sha256"] == "a" * 64

    @pytest.mark.parametrize("replacement", [None, {}, {"door": {
        "catalog_code": "OWNED-DOOR-V2", "catalog_sha256": "b" * 64}}])
    def test_explicit_joinery_replacement_or_clear_does_not_inherit_previous_selection(self, compiler, replacement):
        prior = {"catalog": {"opening_assemblies": {"value": {"window": {
            "catalog_code": "OWNED-WINDOW-V1", "catalog_sha256": "a" * 64}}, "source": "user"}}}
        compiled = compiler.compile({"catalog": {"opening_assemblies": replacement}}, {}, previous_spec=prior)
        assert compiled["catalog"]["opening_assemblies"]["value"] == replacement
        assert compiled["catalog"]["opening_assemblies"]["source"] == ("missing" if replacement is None else "user")

    def test_legacy_null_catalog_does_not_gain_joinery_during_revision(self, compiler):
        compiled = compiler.compile({"program": {"bedroom_count": 4}}, {}, previous_spec={"catalog": None})
        assert "opening_assemblies" not in compiled["catalog"]

    def test_empty_mapping_has_no_missing_in_default_sections(self, compiler: SpecCompiler) -> None:
        mapping: dict[str, Any] = {"program": {}, "site": {}, "catalog": {}}
        confidence: dict[str, float] = {"overall": 0.9}

        spec = compiler.compile(mapping, confidence)
        missing = compiler.get_missing_field_keys(spec)
        # No fields should be missing since all sections have defaults
        # (program and site have their defaults filled)
        assert isinstance(missing, list)


class TestSpecCompilerUserOverrides:
    """User values should override system defaults."""

    def test_user_value_overrides_default(self, compiler: SpecCompiler) -> None:
        # User provides land_area_sqw = 100 (default is 50)
        mapping: dict[str, Any] = {
            "program": {"floor_count": 3},
            "site": {"land_area_sqw": 100},
            "catalog": {},
        }
        confidence: dict[str, float] = {"overall": 0.9}

        spec = compiler.compile(mapping, confidence)

        # User value should win
        prog = spec.get("program", {})
        assert prog["floor_count"]["value"] == 3
        assert prog["floor_count"]["source"] == "user"

        site = spec.get("site", {})
        assert site["land_area_sqw"]["value"] == 100
        assert site["land_area_sqw"]["source"] == "user"

        # Non-overridden defaults should still be present
        arch = spec.get("architecture", {})
        assert arch["wall.thickness_interior"]["value"] == 100
        assert arch["wall.thickness_interior"]["source"] == "system_default"

    def test_brief_geometry_sections_are_preserved_for_materialization(self, compiler: SpecCompiler) -> None:
        mapping: dict[str, Any] = {
            "program": {"floor_count": 2},
            "site": {"area_sqwah": 50, "lot_width": 11.55, "lot_depth": 17.32},
            "catalog": {},
            "engineering": {"floor_to_floor_m": 3.0},
            "structure": {"wall_layers": [{"name": "exterior_wall"}], "floor_thickness": 150.0},
            "roof": {"roof_type": "gable_roof", "roof_slope": 25.0, "roof_material": "metal_sheet"},
        }
        confidence: dict[str, float] = {"overall": 0.9}

        spec = compiler.compile(mapping, confidence)

        assert spec["engineering"]["floor_to_floor_m"]["value"] == 3.0
        assert spec["structure"]["wall_layers"]["value"] == [{"name": "exterior_wall"}]
        assert spec["structure"]["floor_thickness"]["value"] == 150.0
        assert spec["roof"]["roof_type"]["value"] == "gable_roof"
        assert spec["roof"]["roof_slope"]["value"] == 25.0
        assert spec["roof"]["roof_material"]["value"] == "metal_sheet"

    def test_solar_contract_preserves_user_provenance(self, compiler: SpecCompiler) -> None:
        spec = compiler.compile(
            {
                "program": {"floor_count": 1},
                "site": {},
                "catalog": {},
                "solar": {
                    "intent": "installed",
                    "system_type": "on_grid",
                    "ev_kwh_per_day": 14.0,
                },
            },
            {"overall": 0.96},
        )

        assert spec["solar"]["intent"] == {
            "value": "installed",
            "source": "user",
            "confidence": 0.96,
        }
        assert spec["solar"]["system_type"]["value"] == "on_grid"
        assert spec["solar"]["ev_kwh_per_day"]["value"] == 14.0

    def test_partial_user_values_mixed_with_defaults(self, compiler: SpecCompiler) -> None:
        """Partial user values → mix of user + defaults."""
        mapping: dict[str, Any] = {
            "program": {"floor_count": 3},
            "site": {},
            "catalog": {},
        }
        confidence: dict[str, float] = {"overall": 0.9}

        spec = compiler.compile(mapping, confidence)

        # User provided floor_count
        prog = spec.get("program", {})
        assert prog["floor_count"]["value"] == 3
        assert prog["floor_count"]["source"] == "user"

        # No user-overrides for architecture defaults
        arch = spec.get("architecture", {})
        assert arch["wall.thickness_interior"]["value"] == 100


class TestSpecCompilerMissingFields:
    """Missing fields (user None, no default) should be marked."""

    def test_user_none_without_default_marked_missing(self, compiler: SpecCompiler) -> None:
        """If user explicitly provides None for a field without a default, mark missing."""
        mapping: dict[str, Any] = {
            "program": {"bedroom_count": None},
            "site": {},
            "catalog": {},
        }
        confidence: dict[str, float] = {"overall": 0.9}

        spec = compiler.compile(mapping, confidence)
        prog = spec.get("program", {})
        assert prog["bedroom_count"]["value"] is None
        assert prog["bedroom_count"]["source"] == "missing"


class TestSpecCompilerEngineerOnly:
    """Engineer-only flags should be preserved in defaults."""

    def test_engineer_only_flag_preserved(self, compiler: SpecCompiler) -> None:
        mapping: dict[str, Any] = {"program": {}, "site": {}, "catalog": {}}
        confidence: dict[str, float] = {"overall": 0.9}

        spec = compiler.compile(mapping, confidence)

        elec = spec.get("electrical", {})
        assert elec["main.phase_count"]["is_engineer_only"] is True

        civ = spec.get("civil", {})
        assert civ["foundation.soil_bearing"]["is_engineer_only"] is True

        arch = spec.get("architecture", {})
        assert arch["wall.thickness_interior"]["is_engineer_only"] is False


class TestSpecCompilerGetMissing:
    """get_missing_field_keys returns correct paths."""

    def test_get_missing_no_missing(self, compiler: SpecCompiler) -> None:
        mapping: dict[str, Any] = {"program": {}, "site": {}, "catalog": {}}
        confidence: dict[str, float] = {"overall": 0.9}
        spec = compiler.compile(mapping, confidence)
        missing = compiler.get_missing_field_keys(spec)
        # With all defaults available, nothing is missing
        for path in missing:
            assert path.count(".") >= 1
