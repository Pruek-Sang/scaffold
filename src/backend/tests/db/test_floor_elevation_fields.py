"""Verify Floor model has construction-grade elevation fields."""

from app.models.bim_core import Floor


class TestFloorElevationFields:
    """Floor model must have level_z_m, z_top_m, slab_thickness_m."""

    def test_floor_has_level_z_m(self):
        assert hasattr(Floor, "level_z_m")

    def test_floor_has_z_top_m(self):
        assert hasattr(Floor, "z_top_m")

    def test_floor_has_slab_thickness_m(self):
        assert hasattr(Floor, "slab_thickness_m")

    def test_floor_level_z_m_is_numeric(self):
        from sqlalchemy import Numeric
        col = Floor.__table__.columns["level_z_m"]
        assert isinstance(col.type, Numeric)

    def test_floor_slab_thickness_has_default(self):
        col = Floor.__table__.columns["slab_thickness_m"]
        assert col.server_default is not None
