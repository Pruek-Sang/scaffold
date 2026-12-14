"""Opt-in Brief metadata. Keep it outside the NLP, RAG and calculator inputs."""

from copy import deepcopy
from typing import Any

from fastapi import HTTPException

from app.schemas.brief import HouseReference
from app.services.archetype_catalog import load_reference_catalog


def resolve_reference(reference: HouseReference) -> dict[str, Any]:
    row = load_reference_catalog().get(reference.archetype_id)
    if row is None or row["version"] != reference.catalog_version:
        raise HTTPException(status_code=422, detail="ไม่พบภาพหรือรุ่นคลังไม่ตรงกับร่าง")
    return {
        **reference.model_dump(),
        "source": "user_gallery_selection",
        "status": row["visual_reference_status"],
        "image_sha256": row["image_sha256"],
        "suggestions": deepcopy(row["inferred_engineering_defaults"]),
    }


def freeze_configuration(spec: dict[str, Any], configuration: dict[str, Any]) -> None:
    if not configuration:
        return
    frozen = deepcopy(configuration)
    if reference := frozen.get("reference"):
        defaults = reference["suggestions"]
        proposed = {
            "target_house_area_m2": defaults["target_usable_area_m2"],
            "parking_count": defaults["parking_count"],
        }
        reference["overrides"] = {
            key: deepcopy(leaf) for key, value in proposed.items()
            if (leaf := spec["program"].get(key)) and leaf.get("source") in {"user", "engineer"}
            and leaf.get("value") != value
        }
    spec["brief_configuration"] = frozen
