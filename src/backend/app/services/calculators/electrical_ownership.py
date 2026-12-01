"""Resolve declared equipment destinations against actual source rooms only."""
from copy import deepcopy
from typing import Any
import unicodedata


def _key(value: Any) -> str:
    return "".join(char for char in unicodedata.normalize("NFKC", str(value)).casefold() if char.isalnum())


def resolve_explicit_load_owner(
    load: dict[str, Any], rooms: list[dict[str, Any]], policy: dict[str, Any],
) -> dict[str, Any]:
    result = deepcopy(load)
    if load.get("room_ids") or load.get("room_id") is not None:
        return result
    load_type = str(load.get("type") or "").strip().casefold()
    prefixes = policy["equipment_prefixes"].get(load_type)
    if prefixes is None:
        return result
    destination = load.get("room_name")
    if not destination:
        label = unicodedata.normalize("NFKC", str(load.get("name") or "")).strip().casefold()
        for prefix in sorted(prefixes, key=len, reverse=True):
            if label.startswith(prefix + " "):
                destination = label[len(prefix):].strip()
                break
    if not destination:
        return result
    candidates = [room for room in rooms if room.get("id")]
    if load.get("floor_number") is not None:
        candidates = [room for room in candidates if room.get("floor_number") == load["floor_number"]]
    matches = [room for room in candidates if _key(room.get("name", "")) == _key(destination)]
    method = "exact_source_room_name"
    if not matches:
        aliases = {_key(key): _key(value) for key, value in policy["room_type_aliases"].items()}
        target = aliases.get(_key(destination), _key(destination))
        matches = [room for room in candidates if _key(room.get("type", room.get("room_type", ""))) == target]
        method = "unique_source_room_type"
    source_ref = dict(result.get("source_ref") or {})
    source_ref.update(ownership_policy_id=policy["profile_id"],
                      ownership_source_field="electrical.loads[*].room_name|name",
                      ownership_status="needs_data")
    result["source_ref"] = source_ref
    if len(matches) != 1:
        source_ref["ownership_issue"] = "ambiguous_source_room" if matches else "source_room_not_found"
        return result
    owner = matches[0]
    if owner.get("floor_number") is None:
        source_ref["ownership_issue"] = "source_floor_missing"
        return result
    result["room_ids"] = [str(owner["id"])]
    result["floor_number"] = owner["floor_number"]
    source_ref.update(ownership_status="derived_preliminary", ownership_method=method,
                      ownership_room_id=str(owner["id"]), ownership_room_name=owner.get("name"))
    return result
