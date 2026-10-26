"""Capture actual wet-frame failure locals after an existing pytest scenario fails."""
from __future__ import annotations

from dataclasses import asdict
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "scratch/phase28i-hosted-wet-regression-capture-20261027"
TEST = ("src/backend/tests/services/test_phase28_mep_dxf_mapper.py::"
        "test_dxf_sld_uses_the_same_topology_symbols_and_connections"
        "[none-expected_solar_types0-False]")


class Observer:
    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_makereport(self, item, call):
        yield
        if call.excinfo is None or call.when != "call":
            return
        tb = call.excinfo.value.__traceback__
        frames = []
        while tb is not None:
            frames.append(tb.tb_frame)
            tb = tb.tb_next
        target = next((frame for frame in frames if frame.f_code.co_name == "_normalize_text_for_scale"
                       and frame.f_locals.get("model_kind") == "wet_room_detail"), None)
        scenario = next((frame for frame in frames if frame.f_code.co_name ==
                         "test_dxf_sld_uses_the_same_topology_symbols_and_connections"), None)
        if target is None or scenario is None:
            raise AssertionError("Expected wet-frame failure locals are not present")
        if OUT.exists():
            raise ValueError("Never overwrite a captured failure")
        local = target.f_locals
        entities = local["entities"]
        stream = io.StringIO()
        entities[0].doc.write(stream)
        drawing = stream.getvalue().encode("utf-8")
        source = json.dumps(asdict(scenario.f_locals["input_data"]), sort_keys=True, default=str).encode()
        record = {"scope": "ACTUAL_EXISTING_REGRESSION_FAILURE_NOT_API_NATIVE_OR_DEPLOYED_CLOUD",
                  "nodeid": item.nodeid, "source_sha256": sha256(source).hexdigest(),
                  "dxf_sha256": sha256(drawing).hexdigest(),
                  "entity_handles": [row.dxf.handle for row in entities],
                  "display_scale": local["display_scale"], "viewport_bounds": local["viewport_bounds"],
                  "viewport_policy": asdict(local["viewport_policy"]),
                  "sheet_context": local["sheet_context"], "model_kind": local["model_kind"],
                  "bounds": local.get("bounds"), "scale": local.get("scale"),
                  "error": str(call.excinfo.value)}
        OUT.mkdir()
        (OUT / "source-input.json").write_bytes(source)
        (OUT / "actual-failed-frame.dxf").write_bytes(drawing)
        (OUT / "provenance.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        print("\nACTUAL_WET_FRAME_CAPTURE " + json.dumps({key: record[key]
              for key in ("scope", "source_sha256", "dxf_sha256", "viewport_bounds", "bounds", "error")}))


if __name__ == "__main__":
    os.chdir(ROOT)
    sys.exit(pytest.main([TEST, "-q", "-s", "--tb=short"], plugins=[Observer()]))
