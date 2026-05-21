"""Current document-encoding tests that avoid scanning compressed raw bytes."""

from __future__ import annotations

import pytest

from tests.encoding.test_thai_encoding import assert_no_mojibake


pytestmark = [pytest.mark.current, pytest.mark.encoding]


def test_mojibake_guard_flags_common_corruption_markers() -> None:
    bad_samples = ["\ufffd", "????", "\u00e0\u00b8"]

    for sample in bad_samples:
        with pytest.raises(AssertionError):
            assert_no_mojibake(sample)


def test_mojibake_guard_accepts_readable_ascii_document_text() -> None:
    assert_no_mojibake("SCAFFOLD Owner Summary Report PRELIMINARY")
