from __future__ import annotations

import pytest

from app.services.engineer_signoff import (
    CANONICAL_DISCIPLINES,
    SignoffServiceError,
    decode_signoff_notes,
    discipline_field_path,
    encode_signoff_notes,
    normalize_discipline,
    user_is_admin,
    user_is_engineer,
)
from app.services.package_bundles import (
    PACKAGE_DOCUMENT_CODES,
    normalize_audience,
    user_can_download_package,
)


def test_package_bundle_counts_match_contract() -> None:
    assert len(PACKAGE_DOCUMENT_CODES["owner"]) == 6
    assert len(PACKAGE_DOCUMENT_CODES["engineer"]) == 20  # 17 generators + VALIDATION-REPORT + AUDIT-PACK + CALC-APPENDIX
    assert len(PACKAGE_DOCUMENT_CODES["contractor"]) == 10


def test_package_role_visibility_contract() -> None:
    assert user_can_download_package("owner", {"Project Owner"})
    assert user_can_download_package("engineer", {"Engineer"})
    assert user_can_download_package("contractor", {"Contractor"})
    assert not user_can_download_package("engineer", {"Project Owner"})
    assert not user_can_download_package("contractor", {"Project Owner"})


def test_normalize_audience_accepts_zip_suffix() -> None:
    assert normalize_audience("engineer.zip") == "engineer"
    with pytest.raises(SignoffServiceError):
        normalize_discipline("landscape")


def test_signoff_disciplines_and_aliases() -> None:
    assert CANONICAL_DISCIPLINES == ("architecture", "electrical", "sanitary", "civil")
    assert normalize_discipline("arch") == "architecture"
    assert normalize_discipline("elec") == "electrical"
    assert normalize_discipline("sani") == "sanitary"
    assert normalize_discipline("civ") == "civil"
    assert discipline_field_path("civil") == "discipline:civil"


def test_signoff_role_helpers() -> None:
    assert user_is_engineer({"Engineer"})
    assert user_is_engineer({"Design Engineer"})
    assert user_is_admin({"Admin"})
    assert not user_is_engineer({"Project Owner"})


def test_signoff_notes_round_trip() -> None:
    encoded = encode_signoff_notes(
        discipline="architecture",
        license_number="วส-1234",
        comment="Reviewed and accepted",
        event="approved",
    )
    decoded = decode_signoff_notes(encoded)
    assert decoded["discipline"] == "architecture"
    assert decoded["license_number"] == "วส-1234"
    assert decoded["comment"] == "Reviewed and accepted"
    assert decoded["event"] == "approved"
