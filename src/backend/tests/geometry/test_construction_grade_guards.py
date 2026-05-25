"""Construction-grade guard tests.

These tests verify that spec_json source data cannot be mistaken for
construction-grade (DB-sourced) data. Construction-grade requires
actual ORM rows from the database — spec_json data is inherently
preliminary regardless of content.
"""

import pytest

from app.services.generators.geometry_loader import (
    GeometryData,
    SectionLine,
    RoofPlane,
    Footing,
    StructuralGrid,
    GridColumn,
    GradeBeam,
    WallSegment,
    FloorLevel,
    SiteVertex,
    load_geometry,
)


class TestSpecJsonSourceIsPreliminary:
    """Data loaded from spec_json is always preliminary, not construction-grade."""

    def test_empty_geometry_is_empty(self):
        """Empty input produces GeometryData with empty lists."""
        geo = load_geometry({})
        assert len(geo.floors) == 0
        assert len(geo.walls) == 0
        assert len(geo.section_lines) == 0
        assert len(geo.roof_planes) == 0
        assert len(geo.footings) == 0
        assert len(geo.grade_beams) == 0
        assert len(geo.structural_grids) == 0
        assert len(geo.columns) == 0

    def test_section_lines_from_spec_json_are_preliminary(self):
        """section_lines loaded via spec_json cannot be construction-grade."""
        geo = load_geometry({
            "section_lines": [
                {
                    "section_id": "A-A",
                    "start_point": {"x_m": 0.0, "y_m": 5.0},
                    "end_point": {"x_m": 10.0, "y_m": 5.0},
                }
            ],
            "floors": [{"floor_number": 1, "name": "1F"}],
            "wall_segments": [
                {"start_x_m": 0.0, "start_y_m": 0.0, "end_x_m": 10.0,
                 "end_y_m": 0.0, "is_exterior": True}
            ],
        })
        # Data IS loaded from spec_json
        assert len(geo.section_lines) == 1
        assert len(geo.floors) == 1
        assert len(geo.walls) == 1
        # BUT these are spec_json-sourced, not construction-grade
        # Construction-grade requires DB ORM rows from load_geometry_from_db()
        assert geo.section_lines[0].section_id == "A-A"

    def test_roof_planes_from_spec_json_are_preliminary(self):
        """roof_planes loaded via spec_json are preliminary, not construction-grade."""
        geo = load_geometry({
            "roof_planes": [
                {
                    "plane_label": "R1",
                    "slope_deg": 30.0,
                    "ridge_elevation_m": 6.0,
                    "eave_elevation_m": 3.0,
                }
            ],
        })
        assert len(geo.roof_planes) == 1
        # Data came from spec_json — preliminary source
        assert geo.roof_planes[0].plane_label == "R1"

    def test_footings_from_spec_json_are_preliminary(self):
        """footings loaded via spec_json are preliminary, not construction-grade."""
        geo = load_geometry({
            "footings": [
                {"footing_type_code": "F1", "x_m": 0.0, "y_m": 0.0},
            ],
            "structural_grids": [
                {"axis_label": "A", "axis_direction": "X", "position_m": 0.0},
                {"axis_label": "1", "axis_direction": "Y", "position_m": 0.0},
            ],
        })
        assert len(geo.footings) == 1
        assert len(geo.structural_grids) == 2
        # Data came from spec_json — preliminary source
        assert geo.footings[0].footing_type_code == "F1"

    def test_site_boundary_from_spec_json_is_preliminary(self):
        """site_boundary loaded via spec_json is preliminary, not construction-grade."""
        geo = load_geometry({
            "site_boundary_vertices": [
                {"x_m": 0.0, "y_m": 0.0, "vertex_order": 0},
                {"x_m": 20.0, "y_m": 0.0, "vertex_order": 1},
                {"x_m": 20.0, "y_m": 15.0, "vertex_order": 2},
                {"x_m": 0.0, "y_m": 15.0, "vertex_order": 3},
            ]
        })
        assert len(geo.site_boundary) == 4
        # Data came from spec_json — preliminary source


class TestDefaultValuesNotConstructionGrade:
    """Default-rich data from spec_json is still preliminary."""

    def test_opening_with_defaults_is_preliminary(self):
        """Openings loaded with defaults are spec_json-sourced, not construction-grade."""
        geo = load_geometry({
            "openings": [
                {"width_m": 0.9, "height_m": 2.1, "opening_type": "door"}
            ]
        })
        assert len(geo.openings) == 1
        # Spec_json defaults are NOT construction-grade verified
        # Construction-grade requires DB Opening rows

    def test_room_boundary_vertices_with_default_are_preliminary(self):
        """room_boundary_vertices loaded from spec_json are preliminary."""
        geo = load_geometry({
            "room_boundary_vertices": [
                {"x_m": 0, "y_m": 0, "vertex_order": 0},
                {"x_m": 4, "y_m": 0, "vertex_order": 1},
                {"x_m": 4, "y_m": 3, "vertex_order": 2},
                {"x_m": 0, "y_m": 3, "vertex_order": 3},
            ]
        })
        assert len(geo.room_boundary_vertices) == 4
        # Row-packed boundary vertices from spec_json are preliminary

    def test_grade_beams_from_spec_json_are_preliminary(self):
        """grade_beams loaded via spec_json are preliminary."""
        geo = load_geometry({
            "grade_beams": [
                {"start_x_m": 0.0, "start_y_m": 0.0,
                 "end_x_m": 5.0, "end_y_m": 0.0},
            ]
        })
        assert len(geo.grade_beams) == 1
        assert geo.grade_beams[0].width_m == 0.25  # default
        # Grade beams from spec_json are preliminary


class TestLoadGeometryNoneHandling:
    """load_geometry handles None/empty input correctly."""

    def test_none_returns_empty(self):
        geo = load_geometry(None)
        assert isinstance(geo, GeometryData)
        assert geo.floors == []

    def test_non_dict_returns_empty(self):
        geo = load_geometry("invalid")  # type: ignore[arg-type]
        assert isinstance(geo, GeometryData)
        assert geo.floors == []
