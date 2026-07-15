"""Static guards for the additive Phase 27G migration and ORM surface."""

from pathlib import Path

from app.models.discipline import ElectricalCircuit, ElectricalLoad, PlumbingFixture, PlumbingSegment


def test_phase27g_migration_is_additive_and_has_run_indexes() -> None:
    path = Path(__file__).parents[3] / "database" / "migrations" / "versions" / "023_mep_engineer_handoff_data.py"
    source = path.read_text(encoding="utf-8")
    upgrade = source.split("def upgrade() -> None:", 1)[1].split("def downgrade() -> None:", 1)[0]
    assert "drop_column" not in upgrade
    assert "drop_table" not in upgrade
    assert "UPDATE bim.standard_profiles" in upgrade
    assert "mep_profile_patch" in upgrade
    assert "COALESCE(rules_json->'electrical', '{}'::jsonb)" in upgrade
    assert "COALESCE(rules_json->'sanitary', '{}'::jsonb)" in upgrade
    assert "CAST(:patch AS jsonb)->'electrical'" in upgrade
    assert "CAST(:patch AS jsonb)->'sanitary'" in upgrade
    assert "_migration_023_rules_backup" in upgrade
    assert "COALESCE(rules_json, '{}'::jsonb) || CAST(:patch AS jsonb)" not in upgrade
    for index in (
        "ix_bim_electrical_loads_run_room",
        "ix_bim_electrical_circuits_run_panel",
        "ix_bim_plumbing_fixtures_run_room",
        "ix_bim_plumbing_segments_run_room",
    ):
        assert index in upgrade
    downgrade = source.split("def downgrade() -> None:", 1)[1]
    assert "SET rules_json = rules_json->'_migration_023_rules_backup'" in downgrade
    assert "rules_json ? '_migration_023_rules_backup'" in downgrade


def test_mep_models_expose_engineer_handoff_fields() -> None:
    for name in ("connected_load_va", "demand_factor", "demand_load_va", "source_status"):
        assert hasattr(ElectricalLoad, name)
    for name in ("panel_id", "phase", "wire_size_mm2", "route_length_m", "voltage_drop_pct", "result_json"):
        assert hasattr(ElectricalCircuit, name)
    for name in ("fixture_code", "wsfu", "dfu", "supply_size_mm", "drain_size_mm", "vent_size_mm"):
        assert hasattr(PlumbingFixture, name)
    for name in ("slope_percent", "flow_basis", "source_status"):
        assert hasattr(PlumbingSegment, name)


def test_sanitary_slope_profile_migration_is_additive_and_reversible() -> None:
    path = Path(__file__).parents[3] / "database" / "migrations" / "versions" / "024_sanitary_slope_profile.py"
    source = path.read_text(encoding="utf-8")
    upgrade = source.split("def upgrade() -> None:", 1)[1].split("def downgrade() -> None:", 1)[0]
    assert 'down_revision = "023_mep_engineer_handoff"' in source
    assert "drop_column" not in upgrade
    assert "drop_table" not in upgrade
    assert "slope_by_diameter_mm" in upgrade
    assert "CAST(:slope_map AS jsonb)" in upgrade
    assert "rules_json->'sanitary'->'slope_by_diameter_mm'" in upgrade
    assert "_migration_024_rules_backup" in upgrade
    downgrade = source.split("def downgrade() -> None:", 1)[1]
    assert "SET rules_json = rules_json->'_migration_024_rules_backup'" in downgrade
    assert "rules_json ? '_migration_024_rules_backup'" in downgrade


def test_standard_profile_seed_contains_same_diameter_slope_policy() -> None:
    path = Path(__file__).parents[3] / "database" / "seeds" / "seed_standard_profiles.py"
    source = path.read_text(encoding="utf-8")
    assert '"slope_by_diameter_mm"' in source
    for diameter, slope in (("50", "1:50"), ("75", "1:100"), ("100", "1:100")):
        assert f'"{diameter}": "{slope}"' in source
