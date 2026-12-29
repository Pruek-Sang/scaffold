"""A pipe in front of a switch, an outlet or a fan is found on every wall direction, and a clear one is not."""
from __future__ import annotations

import pytest

from tests.helpers.wall_device_readback import pipes_over_wall_devices, pipes_over_windows


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """These checks use no database."""


@pytest.mark.parametrize("normal", [(0.0, -1.0), (0.0, 1.0), (1.0, 0.0), (-1.0, 0.0)])
@pytest.mark.parametrize("kind, along, out, blocked", [
    ("switch", 0.029, 0.035, True), ("receptacle", 0.079, 0.035, True), ("switch", 0.140, 0.035, False),
    ("switch", 0.0, 0.260, False), ("ventilation_fan", 0.200, 0.0, True), ("ventilation_fan", 0.230, 0.0, False),
    # The whole 310 mm unit comes out of the wall with 40 mm to spare. The point stands 165 mm off the wall axis.
    ("ventilation_fan", 0.0, 0.280, True), ("ventilation_fan", 0.0, 0.300, False),
])
def test_a_riser_in_front_of_a_wall_device_is_named(normal, kind, along, out, blocked):
    nx, ny = normal
    device = {"id": "d", "label": "D-1", "type": kind, "floor_id": "f2", "x_m": 5.0, "y_m": 5.0,
              "mounting_height_m": 1.2, "inward_normal_xy": list(normal)}
    x, y = 5.0 + nx * out - ny * along, 5.0 + ny * out + nx * along
    pipe = {"mark": "VT-1", "missing_z": 0, "dn_mm": 50, "outer_diameter_mm": 60, "points": [[x, y, 3.0], [x, y, 5.4]]}
    layers = {"power": [device], "lighting": [], "xyz": [pipe]}
    assert pipes_over_wall_devices(layers, {"f2": 3.2}) == ([("D-1", "VT-1")] if blocked else [])
    # The same riser one storey below stays clear.
    pipe["points"] = [[x, y, 0.0], [x, y, 2.6]]
    assert pipes_over_wall_devices(layers, {"f2": 3.2}) == []


@pytest.mark.parametrize("angle, across", [(0.0, (0.0, 1.0)), (90.0, (1.0, 0.0)), (180.0, (0.0, 1.0)), (-90.0, (1.0, 0.0))])
@pytest.mark.parametrize("side", [1, -1])
def test_a_pipe_that_passes_a_window_is_named(angle, across, side):
    window = {"id": "w", "opening_type": "window", "center_m": [5.0, 5.0], "angle_deg": angle, "width_m": 0.6,
              "height_m": 0.6, "z_bottom_m": 1.5}
    nx, ny = across

    def marks(along, z0=0.0, z1=2.8, opening=window):
        x, y = 5.0 + nx * 0.17 * side + ny * along, 5.0 + ny * 0.17 * side + nx * along
        pipe = {"mark": "DR-1", "missing_z": 0, "dn_mm": 100, "outer_diameter_mm": 114, "points": [[x, y, z0], [x, y, z1]]}
        return pipes_over_windows({"xyz": [pipe]}, [opening])

    assert marks(0.2) == marks(0.35) == marks(-0.35) == [("w", "DR-1")]
    # Beside the window, below its sill, above its head, or in a door the same pipe is not reported.
    assert marks(0.36) == marks(-0.36) == marks(0.2, 0.0, 1.4) == marks(0.2, 2.2, 2.8) == []
    assert marks(0.2, opening={**window, "opening_type": "door"}) == []
