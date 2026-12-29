"""Exact persisted DXF records, not count-only or rendering acceptance."""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from io import StringIO
import json
import math
from pathlib import Path
from typing import Any

import ezdxf
from ezdxf.document import Drawing, WRITTEN_BY_EZDXF
from ezdxf.lldxf.tagger import ascii_tags_loader
from ezdxf.lldxf.tags import group_tags
from ezdxf.math import Vec2, Vec3

from tests.helpers.cad_archive_readback import assert_complete_inventory, read_bundle


# Observed writer bookkeeping only; fingerprint/project/source metadata stays exact.
WRITE_METADATA_HEADERS = frozenset({"$TDCREATE", "$TDUPDATE", "$HANDSEED", "$VERSIONGUID"})


def _value(value: Any) -> Any:
    if isinstance(value, float):
        assert math.isfinite(value), "DXF_ROUNDTRIP_NONFINITE_VALUE"
    if isinstance(value, (Vec2, Vec3, list, tuple)):
        return tuple(_value(item) for item in value)
    return value


@dataclass(frozen=True)
class NativeSnapshot:
    records: dict[str, tuple[tuple[int, Any], ...]]
    header: dict[str, Any]
    classes: tuple[tuple[tuple[int, Any], ...], ...]
    layouts: tuple[tuple[str, tuple[str, ...]], ...]
    blocks: tuple[tuple[str, tuple[str, ...]], ...]
    writer_metadata_handle: str | None
    unpersisted_reader_entities: int
    seqend_owner_aliases: tuple[tuple[str, str, str], ...]


def snapshot_native_dxf(content: bytes) -> tuple[Drawing, NativeSnapshot]:
    text = content.decode("utf-8-sig")
    document = ezdxf.read(StringIO(text))
    assert document.dxfversion == "AC1024", "DXF_ROUNDTRIP_VERSION_NOT_AC1024"
    assert document.units == 4, "DXF_ROUNDTRIP_UNITS_NOT_MM"
    raw_records = {}
    header = {}
    classes = []
    for group in group_tags(ascii_tags_loader(StringIO(text))):
        if group[0].value == "SECTION":
            if group[1].value == "HEADER":
                for variable in group_tags(group[2:], splitcode=9):
                    name = str(variable[0].value)
                    if name not in WRITE_METADATA_HEADERS:
                        header[name] = tuple((tag.code, _value(tag.value)) for tag in variable[1:])
            continue
        if group[0].value == "CLASS":
            classes.append(tuple((tag.code, _value(tag.value)) for tag in group))
        identities = [str(tag.value) for tag in group if tag.code in (5, 105)]
        if identities:
            handle = identities[0]
            assert handle not in raw_records, ("DXF_ROUNDTRIP_DUPLICATE_SERIALIZED_HANDLE", handle)
            raw_records[handle] = group
    handles = set(raw_records)
    assert handles and handles <= set(document.entitydb.keys()), "DXF_ROUNDTRIP_UNREAD_SERIALIZED_HANDLE"
    metadata = document.rootdict.get("EZDXF_META")
    writer = metadata.get(WRITTEN_BY_EZDXF) if metadata is not None else None
    writer_handle = writer.dxf.handle if writer is not None else None
    attribute_parents = {}
    sequence_parents = {}
    for entity in document.entitydb.values():
        if not entity.is_alive or entity.dxftype() not in {"INSERT", "POLYLINE"}:
            continue
        if entity.dxftype() == "INSERT":
            attribute_parents.update({row.dxf.handle: entity.dxf.handle for row in entity.attribs})
        if entity.seqend is not None and entity.seqend.dxf.handle in handles:
            sequence_parents[entity.seqend.dxf.handle] = (entity.dxf.handle, entity.dxf.owner)
    sequence_aliases = []
    records = {}
    for handle in handles:
        entity = document.entitydb[handle]
        assert entity.is_alive, ("DXF_ROUNDTRIP_DEAD_SERIALIZED_ENTITY", handle)
        if handle in attribute_parents or handle in sequence_parents:
            owners = [tag.value for tag in raw_records[handle] if tag.code == 330]
            assert len(owners) == 1, ("DXF_ROUNDTRIP_COMPOUND_OWNER_COUNT", handle, owners)
            if handle in attribute_parents:
                assert owners[0] == attribute_parents[handle], ("DXF_ROUNDTRIP_ATTRIB_OWNER", handle, owners[0], attribute_parents[handle])
            else:
                parent, layout_owner = sequence_parents[handle]
                assert owners[0] in {parent, layout_owner}, ("DXF_ROUNDTRIP_SEQEND_OWNER", handle, owners[0], parent, layout_owner)
                sequence_aliases.append((handle, str(owners[0]), parent))
        tags = []
        for tag in raw_records[handle]:
            value = _value(tag.value)
            if handle in sequence_parents and tag.code == 330:
                value = sequence_parents[handle][0]
            if handle == writer_handle and tag.code == 1:
                assert entity.dxftype() == "DICTIONARYVAR" and isinstance(value, str)
                assert value.startswith((f"{ezdxf.__version__}; SCAFFOLD snapshot_time=", f"{ezdxf.__version__} @ ")), (
                    "DXF_ROUNDTRIP_UNEXPECTED_WRITER_METADATA", value)
                value = "<EZDXF_WRITER_STAMP>"
            tags.append((tag.code, value))
        records[handle] = tuple(tags)
    snapshot = NativeSnapshot(
        records=records,
        header=header,
        classes=tuple(classes),
        layouts=tuple((layout.name, tuple(entity.dxf.handle for entity in layout)) for layout in document.layouts),
        blocks=tuple((block.name, tuple(entity.dxf.handle for entity in block)) for block in document.blocks),
        writer_metadata_handle=writer_handle,
        unpersisted_reader_entities=sum(entity.is_alive and handle not in handles
                                        for handle, entity in document.entitydb.items()),
        seqend_owner_aliases=tuple(sorted(sequence_aliases)),
    )
    return document, snapshot


def assert_native_dxf_equal(before: NativeSnapshot, after: NativeSnapshot, name: str) -> dict[str, Any]:
    assert before.records.keys() == after.records.keys(), (
        "DXF_ROUNDTRIP_RECORD_INVENTORY", name,
        sorted(before.records.keys() - after.records.keys()), sorted(after.records.keys() - before.records.keys()))
    for handle, expected in before.records.items():
        actual = after.records[handle]
        assert expected == actual, ("DXF_ROUNDTRIP_RECORD_CHANGED", name, handle, expected, actual)
    for field in ("header", "classes", "layouts", "blocks", "writer_metadata_handle"):
        assert getattr(before, field) == getattr(after, field), ("DXF_ROUNDTRIP_" + field.upper(), name)
    types = Counter(tags[0][1] for tags in before.records.values())
    return {"file": name, "serialized_records": len(before.records), "entity_types": dict(sorted(types.items())),
            "layouts": len(before.layouts), "blocks": len(before.blocks),
            "xdata_records": sum(any(code == 1001 for code, _ in tags) for tags in before.records.values()),
            "volatile_header_fields": sorted(WRITE_METADATA_HEADERS),
            "volatile_writer_metadata_handle": before.writer_metadata_handle,
            "unpersisted_reader_entities_before": before.unpersisted_reader_entities,
            "unpersisted_reader_entities_after": after.unpersisted_reader_entities,
            "validated_seqend_owner_aliases_before": before.seqend_owner_aliases,
            "validated_seqend_owner_aliases_after": after.seqend_owner_aliases}


def serialize_native_dxf(document: Drawing) -> bytes:
    stream = StringIO()
    document.write(stream)
    return stream.getvalue().encode("utf-8")


def verify_dxf_roundtrip_archive(content: bytes, directory: Path) -> dict[str, Any]:
    assert_complete_inventory(content)
    bundle = read_bundle(content)
    manifest = json.loads(bundle["manifest.json"])
    names = {name for name in bundle if name.lower().endswith(".dxf")}
    declared = {row["dxf_file"] for row in manifest["floors"]} | {
        row["file_name"] for row in manifest["cad_package_contract"]["discipline_files"]} | {
        row["file_name"] for row in manifest.get("system_drawings", [])}
    assert names and names == declared, ("DXF_ROUNDTRIP_NATIVE_INVENTORY", sorted(names), sorted(declared))
    checks = []
    for name in sorted(names):
        document, before = snapshot_native_dxf(bundle[name])
        output = serialize_native_dxf(document)
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(output)
        _, after = snapshot_native_dxf(path.read_bytes())
        check = assert_native_dxf_equal(before, after, name)
        check.update({"source_sha256": sha256(bundle[name]).hexdigest(),
                      "reopened_sha256": sha256(path.read_bytes()).hexdigest()})
        checks.append(check)
    result = {"scope": "ALL_SERIALIZED_DXF_RECORDS_NOT_NATIVE_EDITING_OR_CLOUD", "verdict": "PASS",
              "reader": "RAW_SERIALIZED_TAGS_NOT_REPAIRED_OBJECT_REEXPORT",
              "archive_sha256": sha256(content).hexdigest(), "files": checks,
              "binary_dws_scope": "Separate native DWG/DWS gate; not parsed as ASCII DXF"}
    (directory / "roundtrip-readback.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
