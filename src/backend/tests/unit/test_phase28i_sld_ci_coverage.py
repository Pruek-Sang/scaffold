"""The bounded CAD canary must not omit actual electrical display readbacks."""
from scratch.ci.cad_shards import SOURCE_PATHS, SUITES


def test_cad_canary_covers_sld_pdf_and_real_phase_downloads() -> None:
    assert "scratch/verify_live_sld_cad_parity.py" in SOURCE_PATHS
    required = {
        "src/backend/tests/services/test_phase28i_report_sld_pdf.py",
        "src/backend/tests/services/test_phase28i_report_solar_sld.py",
        "src/backend/tests/test_generators.py::TestSLDGenerator",
    }
    assert required <= set(SUITES["cad"]), sorted(required - set(SUITES["cad"]))
    module = "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::"
    required_api = {module + name for name in (
        "test_phase28i_report_actual_panel_download_and_cad_component",
        "test_phase28i_report_actual_sld_pdf_readability_and_ports",
        "test_phase28i_report_actual_solar_sld_limits",
    )}
    assert required_api <= set(SUITES["api"]), sorted(required_api - set(SUITES["api"]))
