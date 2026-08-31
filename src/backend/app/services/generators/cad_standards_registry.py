"""Versioned authority references used by the Phase 28I CAD contracts.

This registry is deliberately descriptive.  An authority URL does not activate
an engineering number: numeric rules remain inactive until a calculator formula
maps to an exact clause and carries regression evidence.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


REGISTRY_SCHEMA = "scaffold.cad_standards_registry/1"


@dataclass(frozen=True)
class StandardsAuthorityRef:
    authority_id: str
    title: str
    discipline: str
    version: str
    url: str
    authority_tier: str
    applicability: str
    clause: str | None = None
    numeric_rules_active: bool = False
    activation_status: str = "REFERENCE_ONLY"

    def to_payload(self) -> dict[str, Any]:
        return asdict(self)


AUTHORITY_REFS: tuple[StandardsAuthorityRef, ...] = (
    StandardsAuthorityRef(
        authority_id="EIT-022001-22-2564",
        title="มาตรฐานการติดตั้งทางไฟฟ้าสำหรับประเทศไทย พ.ศ. 2564",
        discipline="electrical",
        version="วสท. 022001-22 พ.ศ. 2564",
        url="https://eit.or.th/api/public/file/book/66",
        authority_tier="OFFICIAL_AUTHORITY",
        applicability="Electrical installation design-basis reference.",
        clause=None,
        numeric_rules_active=False,
        activation_status="CLAUSE_MAPPING_REQUIRED",
    ),
    StandardsAuthorityRef(
        authority_id="EIT-SOLAR-PV-CURRENT",
        title="มาตรฐานการติดตั้งระบบผลิตไฟฟ้าจากพลังงานแสงอาทิตย์",
        discipline="electrical",
        version="current catalog reference",
        url="https://www.eit.or.th/order/book/view/236",
        authority_tier="OFFICIAL_AUTHORITY",
        applicability="Solar PV design-basis reference; exact edition and clauses must be recorded by the calculator profile.",
        clause=None,
        numeric_rules_active=False,
        activation_status="EDITION_AND_CLAUSE_MAPPING_REQUIRED",
    ),
    StandardsAuthorityRef(
        authority_id="AUTODESK-DXF-2023",
        title="AutoCAD DXF Reference",
        discipline="cad",
        version="AutoCAD 2023 reference",
        url="https://help.autodesk.com/cloudhelp/2023/ENU/AutoCAD-DXF/files/GUID-D939EA11-0CEC-4636-91A8-756640A031D3.htm",
        authority_tier="OFFICIAL_VENDOR",
        applicability="DXF section, table, block, entity, object and thumbnail structure.",
        clause="DXF file structure",
        numeric_rules_active=True,
        activation_status="ACTIVE_FORMAT_CONTRACT",
    ),
    StandardsAuthorityRef(
        authority_id="ISO-13567-1-2017",
        title="Technical product documentation - Organization and naming of layers for CAD - Part 1",
        discipline="cad",
        version="ISO 13567-1:2017",
        url="https://www.iso.org/standard/70181.html",
        authority_tier="OFFICIAL_STANDARD",
        applicability="Layer organization principles. Project layer names remain governed by the SCAFFOLD convention registry.",
        clause="scope and layer organization principles",
        numeric_rules_active=True,
        activation_status="ACTIVE_NAMING_CONTRACT",
    ),
    StandardsAuthorityRef(
        authority_id="DPT-RESIDENTIAL-SAMPLE-SET",
        title="Department of Public Works and Town & Country Planning residential sample set",
        discipline="reference",
        version="retrieved reference set",
        url="https://townsquare.dpt.go.th/common-api/files/public/091220/091220-6aca31d5abd243688cc290b462d47abf.pdf",
        authority_tier="REFERENCE_ONLY",
        applicability="Sheet-family and feature-coverage reference only; project numbers and geometry are never runtime inputs.",
        clause=None,
        numeric_rules_active=False,
        activation_status="REFERENCE_ONLY",
    ),
)


def authority_refs_for(*disciplines: str) -> tuple[StandardsAuthorityRef, ...]:
    requested = {item.strip().lower() for item in disciplines if item.strip()}
    return tuple(
        reference
        for reference in AUTHORITY_REFS
        if reference.discipline in requested
        or reference.discipline in {"cad", "reference"}
    )

def standards_registry_payload() -> dict[str, Any]:
    return {
        "schema": REGISTRY_SCHEMA,
        "authorities": [reference.to_payload() for reference in AUTHORITY_REFS],
        "activation_rule": (
            "An authority reference cannot activate an engineering numeric rule "
            "without an exact clause, formula/profile version and regression evidence."
        ),
    }
