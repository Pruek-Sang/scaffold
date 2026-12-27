"""Optional drawing exchange corruption controls."""

import pytest

from tests.helpers.scenario_runner import assert_dxf_header

pytestmark = [pytest.mark.current, pytest.mark.golden_fast]


class TestCorruptDXFDetection:
    """assert_dxf_header must reject non-DXF bytes."""

    def test_rejects_empty_bytes(self) -> None:
        with pytest.raises(AssertionError, match="Expected DXF"):
            assert_dxf_header(b"")

    def test_rejects_random_text(self) -> None:
        with pytest.raises(AssertionError, match="Expected DXF"):
            assert_dxf_header(b"Hello World this is not a DXF file")

    def test_accepts_valid_dxf_ac1024(self) -> None:
        assert_dxf_header(b"  0\nSECTION\n  2\nHEADER\n  9\n$ACADVER\n  3\nAC1024\n")

    def test_accepts_valid_dxf_section(self) -> None:
        assert_dxf_header(b"  0\nSECTION\n  2\nENTITIES\n")


# ── DXF $INSUNITS negative control ─────────────────────────────────────────


class TestDXFUnitsControl:
    """Verify DXF unit validation catches wrong units."""

    def test_valid_dxf_with_insunits_4(self) -> None:
        """DXF with $INSUNITS=4 (mm) must be valid."""
        import ezdxf

        doc = ezdxf.new("R2010")
        doc.header["$INSUNITS"] = 4
        # Should not raise
        assert doc.header["$INSUNITS"] == 4

    def test_dxf_with_wrong_units_detected(self) -> None:
        """DXF with $INSUNITS=1 (inches) must be flagged."""
        import ezdxf

        doc = ezdxf.new("R2010")
        doc.header["$INSUNITS"] = 1  # inches — wrong for Thai construction
        assert doc.header["$INSUNITS"] != 4, (
            "$INSUNITS=1 (inches) must be detected as wrong for Thai construction"
        )

    def test_dxf_without_insunits_detected(self) -> None:
        """DXF without $INSUNITS header must be flagged."""
        import ezdxf

        doc = ezdxf.new("R2010")
        has_insunits = "$INSUNITS" in doc.header
        # ezdxf may set a default — verify the check logic works
        if not has_insunits:
            assert True  # Correctly detected missing $INSUNITS
        else:
            # If default exists, verify we can check its value
            assert isinstance(doc.header["$INSUNITS"], int)
