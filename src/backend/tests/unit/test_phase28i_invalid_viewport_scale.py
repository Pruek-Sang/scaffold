"""Malformed real DXF viewport scales fail closed without a fabricated ratio."""
import ezdxf
import pytest

from app.services.generators.cad_rendered_drafting_gate import _model_metrics


@pytest.mark.parametrize("field", ["height", "view_height"])
@pytest.mark.parametrize("value", [0.0, -1.0, float("nan"), float("inf")])
def test_invalid_actual_viewport_scale_returns_blocking_diagnostic(field: str, value: float) -> None:
    document = ezdxf.new("R2010")
    paper = document.layouts.new("E-201")
    paper.page_setup(size=(420.0, 297.0))
    viewport = paper.add_viewport(center=(210.0, 150.0), size=(200.0, 150.0),
                                  view_center_point=(0.0, 0.0), view_height=15000.0)
    viewport.dxf.set(field, value)
    metrics = _model_metrics(document, {"sheet_id": "E-201", "model_kind": "power_plan", "scale": "1:100"})
    assert metrics["parallel_leader_ink_violation_count"] == 1
    assert "CAD_VIEWPORT_SCALE_INVALID" in metrics["parallel_leader_ink_violation_examples"][0]
    assert metrics["power_device_annotation_error_count"] >= 1
    assert "invalid actual power viewport scale" in " ".join(metrics["power_device_annotation_error_examples"])
