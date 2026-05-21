"""Current tests for File 04 Thai and English text encoding safety."""

from __future__ import annotations

import json

import pytest


pytestmark = [pytest.mark.current, pytest.mark.encoding]


THAI_MARKER = (
    "\u0e1a\u0e49\u0e32\u0e19 2 \u0e0a\u0e31\u0e49\u0e19 "
    "\u0e2b\u0e31\u0e19\u0e2b\u0e19\u0e49\u0e32\u0e17\u0e34\u0e28\u0e40\u0e2b\u0e19\u0e37\u0e2d"
)


def assert_no_mojibake(text: str) -> None:
    assert "\ufffd" not in text
    assert "????" not in text
    assert "\u00e0\u00b8" not in text
    assert "\u00c3" not in text


def test_thai_text_round_trips_through_json() -> None:
    encoded = json.dumps({"message": THAI_MARKER}, ensure_ascii=False).encode("utf-8")
    decoded = json.loads(encoded.decode("utf-8"))

    assert decoded["message"] == THAI_MARKER
    assert_no_mojibake(decoded["message"])


def test_ascii_json_escape_round_trip_preserves_thai() -> None:
    encoded = json.dumps({"message": THAI_MARKER}, ensure_ascii=True)
    decoded = json.loads(encoded)

    assert decoded["message"] == THAI_MARKER
    assert_no_mojibake(decoded["message"])
