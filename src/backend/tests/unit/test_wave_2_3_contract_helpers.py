from __future__ import annotations

import pytest

from app.services.engineer_signoff import (
    CANONICAL_DISCIPLINES,
    SignoffServiceError,
    _engineer_only_defaults,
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


def test_review_uses_compiled_engineer_fields_once_with_provenance() -> None:
    entry = {"value": 0, "is_engineer_only": True, "unit": "m", "source": "user",
             "standard": "test", "source_article": "A", "status": "preliminary"}
    spec = {"site": {"depth": entry, "other": {"value": 1}},
            "engineer_defaults": {"site.depth": 2, "legacy": 3}}
    fields = _engineer_only_defaults(spec)
    assert [row["key"] for row in fields] == ["legacy", "site.depth"]
    assert fields[0]["value"] == 3 and fields[1]["value"] == 0
    assert all(fields[1][key] == entry[key] for key in ("unit", "source", "standard", "source_article", "status"))


def test_package_bundle_counts_match_contract() -> None:
    assert len(PACKAGE_DOCUMENT_CODES["owner"]) == 6
    assert len(PACKAGE_DOCUMENT_CODES["engineer"]) == 16
    assert len(PACKAGE_DOCUMENT_CODES["contractor"]) == 10


def test_package_role_visibility_contract() -> None:
    assert user_can_download_package("owner", {"Project Owner"})
    assert user_can_download_package("engineer", {"Engineer"})
    assert user_can_download_package("contractor", {"Contractor"})
    assert not user_can_download_package("engineer", {"Project Owner"})
    assert user_can_download_package("contractor", {"Project Owner"})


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
