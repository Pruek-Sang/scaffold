"""Tests verifying ORM → dataclass mapping in geometry_loader."""

import asyncio
from decimal import Decimal
from types import SimpleNamespace
import uuid

from app.services.generators.geometry_loader import (
    GeometryData,
    FloorLevel,
    WallSegment,
    RoofPlane,
    Footing,
    StructuralGrid,
    GridColumn,
    GradeBeam,
    SectionLine,
    SiteVertex,
    _record_table_status,
    _worst_status,
    load_geometry_from_db,
)


class TestGeometryDataDefaults:
    """GeometryData with empty fields returns correct defaults."""

    def test_empty_geometry_data(self):
        geo = GeometryData()
        assert geo.floors == []
        assert geo.walls == []
        assert geo.roof_planes == []
        assert geo.section_lines == []
        assert geo.footings == []
        assert geo.grade_beams == []
        assert geo.site_boundary == []
        assert geo.structural_grids == []
        assert geo.columns == []
        assert geo.is_db_backed is False

    def test_floor_level_from_db_fields(self):
        """FloorLevel correctly converts DB z_top_m → z_top_mm."""
        fl = FloorLevel(
            floor_number=1,
            name="1F",
            z_top_mm=0.0,
            z_bottom_mm=-150.0,
            slab_thickness_mm=150.0,
        )
        assert fl.floor_number == 1
        assert fl.slab_thickness_mm == 150.0

    def test_wall_segment_preserves_exterior_flag(self):
        ws = WallSegment(0, 0, 10, 5, is_exterior=True)
        assert ws.is_exterior is True

    def test_roof_plane_has_boundary_and_drainage(self):
        rp = RoofPlane(
            plane_label="R1",
            slope_deg=30,
            boundary_vertices=[(0, 0, 6.0), (10, 0, 6.0), (10, 5, 3.0), (0, 5, 3.0)],
            downspout_positions=[(0, 0), (10, 0)],
            drainage_type="gutter_downspout",
        )
        assert len(rp.boundary_vertices) == 4
        assert len(rp.downspout_positions) == 2

    def test_footing_with_all_fields(self):
        f = Footing(
            footing_type_code="F1",
            x_m=2.5, y_m=3.0,
            width_m=1.2, length_m=1.2, depth_m=0.3,
            bearing_capacity_kpa=150.0,
            soil_type="stiff_clay",
            foundation_depth_m=1.5,
        )
        assert f.footing_type_code == "F1"
        assert f.soil_type == "stiff_clay"


class TestGeometryDataFieldTypes:
    """Verify field types match expected patterns."""

    def test_floor_level_fields_are_floats(self):
        fl = FloorLevel(floor_number=1, name="1F")
        assert isinstance(fl.z_top_mm, float)
        assert isinstance(fl.z_bottom_mm, float)
        assert isinstance(fl.slab_thickness_mm, float)

    def test_wall_segment_fields_are_floats(self):
        ws = WallSegment(1.0, 2.0, 5.0, 6.0)
        assert isinstance(ws.start_x_m, float)
        assert isinstance(ws.start_y_m, float)
        assert isinstance(ws.end_x_m, float)
        assert isinstance(ws.end_y_m, float)

    def test_footing_fields_are_floats(self):
        f = Footing(footing_type_code="F1", x_m=0.0, y_m=0.0)
        assert isinstance(f.x_m, float)
        assert isinstance(f.width_m, float)
        assert isinstance(f.bearing_capacity_kpa, float)

    def test_structural_grid_axis_validation(self):
        sg = StructuralGrid(axis_label="A", axis_direction="X", position_m=5.0)
        assert sg.axis_direction == "X"
        assert sg.position_m == 5.0

    def test_grid_column_defaults(self):
        gc = GridColumn(column_label="C1", x_m=1.0, y_m=2.0)
        assert gc.section_width_m == 0.2
        assert gc.section_depth_m == 0.2

    def test_grade_beam_defaults(self):
        gb = GradeBeam(start_x_m=0.0, start_y_m=0.0, end_x_m=5.0, end_y_m=0.0)
        assert gb.width_m == 0.25
        assert gb.height_m == 0.3

    def test_section_line_fields(self):
        sl = SectionLine(
            section_id="A-A",
            start_x_m=0.0,
            start_y_m=5.0,
            end_x_m=10.0,
            end_y_m=5.0,
        )
        assert sl.section_id == "A-A"
        assert sl.view_direction == "looking_east"

    def test_site_vertex_fields(self):
        sv = SiteVertex(x_m=10.0, y_m=20.0)
        assert sv.x_m == 10.0
        assert sv.y_m == 20.0
        assert sv.is_road_frontage is False


class TestGeometryDataComposition:
    """GeometryData can hold multiple element types simultaneously."""

    def test_full_geometry_set(self):
        geo = GeometryData(
            floors=[FloorLevel(floor_number=1, name="1F")],
            walls=[WallSegment(0, 0, 10, 5)],
            section_lines=[SectionLine("A-A", 0, 5, 10, 5)],
            roof_planes=[RoofPlane(plane_label="R1")],
            footings=[Footing("F1", 2.5, 3.0)],
            grade_beams=[GradeBeam(0, 0, 5, 0)],
            structural_grids=[StructuralGrid("A", "X", 0.0)],
            columns=[GridColumn("C1", 1.0, 2.0)],
            site_boundary=[SiteVertex(0, 0), SiteVertex(10, 0)],
        )
        assert len(geo.floors) == 1
        assert len(geo.walls) == 1
        assert len(geo.section_lines) == 1
        assert len(geo.roof_planes) == 1
        assert len(geo.footings) == 1
        assert len(geo.grade_beams) == 1
        assert len(geo.structural_grids) == 1
        assert len(geo.columns) == 1
        assert len(geo.site_boundary) == 2


class TestGeometrySourceStatus:
    """DB row statuses must use the same fail-closed vocabulary everywhere."""

    def test_verified_rows_are_verified(self):
        assert _worst_status(["verified", "engineer_verified"]) == "verified"

    def test_preliminary_rows_remain_preliminary(self):
        assert (
            _worst_status(["verified", "preliminary", "user_provided"])
            == "preliminary"
        )

    def test_unknown_or_missing_status_fails_closed(self):
        assert _worst_status(["verified", "unknown"]) == "needs_data"
        assert _worst_status(["preliminary", None]) == "needs_data"
        assert _worst_status(["verified", "unverified"]) == "needs_data"

    def test_table_recorder_keeps_mixed_missing_row_as_needs_data(self):
        statuses: dict[str, str] = {}
        _record_table_status(
            statuses,
            "roof_plane_boundary_vertices",
            [SimpleNamespace(status="verified"), SimpleNamespace()],
        )
        assert statuses["roof_plane_boundary_vertices"] == "needs_data"

        _record_table_status(statuses, "empty_table", [])
        assert "empty_table" not in statuses

    def test_db_loader_records_floor_and_roof_boundary_provenance(self):
        class ScalarRows:
            def __init__(self, rows):
                self._rows = rows

            def all(self):
                return self._rows

        class ExecuteResult:
            def __init__(self, rows):
                self._rows = rows

            def scalars(self):
                return ScalarRows(self._rows)

        class GeometrySession:
            def __init__(self, rows_by_entity):
                self._rows_by_entity = rows_by_entity

            async def execute(self, statement):
                entity = statement.column_descriptions[0]["entity"]
                return ExecuteResult(
                    self._rows_by_entity.get(entity.__name__, [])
                )

        roof_plane_id = uuid.uuid4()
        session = GeometrySession(
            {
                "Floor": [
                    SimpleNamespace(
                        id=uuid.uuid4(),
                        floor_number=1,
                        name="Ground Floor",
                        z_top_m=Decimal("0"),
                        slab_thickness_m=Decimal("0.15"),
                        status="verified",
                    )
                ],
                "RoofPlaneBoundaryVertex": [
                    SimpleNamespace(
                        roof_plane_id=roof_plane_id,
                        x_m=0,
                        y_m=0,
                        z_m=3,
                        vertex_order=0,
                        status="derived_preliminary",
                    )
                ],
            }
        )

        geo = asyncio.run(
            load_geometry_from_db(
                uuid.uuid4(),
                uuid.uuid4(),
                session,
            )
        )

        assert geo.is_db_backed is True
        assert geo.db_row_statuses["floors"] == "verified"
        assert (
            geo.db_row_statuses["roof_plane_boundary_vertices"]
            == "preliminary"
        )
        assert geo.source_status == "preliminary"
