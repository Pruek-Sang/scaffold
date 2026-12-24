"""Source-bound CAD metadata without process-global clock or library switches."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import io
import json
from uuid import NAMESPACE_URL, uuid5

import ezdxf
from ezdxf.document import Drawing
from ezdxf.entities import Dictionary
from ezdxf.lldxf.tagger import ascii_tags_loader
from ezdxf.lldxf.tags import DXFTag
from ezdxf.lldxf.tags import group_tags
from ezdxf.lldxf.tagwriter import TagWriter
from ezdxf.tools.juliandate import juliandate

from app.services.generators.base import GeneratorInput
from app.services.generators.cad_label_width import hold_label_widths


_DATE_HEADERS = frozenset(("$TDCREATE", "$TDUPDATE", "$TDUCREATE", "$TDUUPDATE"))
_GUID_HEADERS = frozenset(("$FINGERPRINTGUID", "$VERSIONGUID"))
_LIBRARY_METADATA = frozenset(("CREATED_BY_EZDXF", "WRITTEN_BY_EZDXF"))


def _sort_class_records(tags: list[DXFTag]) -> None:
    """Canonicalize complete records in owned output tags,not library globals."""
    seen = False
    for index in range(len(tags)-1):
        if not (tags[index].code == 0 and tags[index].value == "SECTION"
                and tags[index+1].code == 2 and tags[index+1].value == "CLASSES"):
            continue
        if seen:
            raise ValueError("CAD_SERIALIZATION_SOURCE: duplicate CLASSES section")
        seen = True
        end = next((at for at in range(index+2, len(tags))
                    if tags[at].code == 0 and tags[at].value == "ENDSEC"), None)
        if end is None:
            raise ValueError("CAD_SERIALIZATION_SOURCE: unclosed CLASSES section")
        records: dict[tuple[str, str], list[DXFTag]] = {}
        for group in group_tags(iter(tags[index+2:end])):
            names = [tag.value for tag in group if tag.code == 1]
            cpp_names = [tag.value for tag in group if tag.code == 2]
            if (group[0].value != "CLASS" or len(names) != 1 or len(cpp_names) != 1
                    or not isinstance(names[0], str) or not names[0].strip()
                    or not isinstance(cpp_names[0], str) or not cpp_names[0].strip()):
                raise ValueError("CAD_SERIALIZATION_SOURCE: invalid CLASS identity")
            # Equal DXF names with distinct C++ classes are legal identities.
            key = names[0], cpp_names[0]
            if key in records:
                raise ValueError(f"CAD_SERIALIZATION_SOURCE: duplicate CLASS identity {key}")
            records[key] = list(group)
        tags[index+2:end] = [tag for key in sorted(records) for tag in records[key]]


def cad_snapshot_time(input_data: GeneratorInput | None) -> datetime | None:
    """Read the input snapshot's observed time,not a guessed export completion."""
    if input_data is None or not input_data.house_manifest:
        return None
    manifest = input_data.house_manifest
    for field in ("project_id", "spec_id", "design_run_id"):
        expected = getattr(input_data, field)
        if expected is None or manifest.get(field) != str(expected):
            raise ValueError(f"CAD_SERIALIZATION_SOURCE: house_manifest.{field} differs from input")
    value = manifest.get("generated_at")
    if not isinstance(value, str) or not value.strip():
        raise ValueError("CAD_SERIALIZATION_SOURCE: house_manifest.generated_at is missing or invalid")
    try:
        observed = datetime.fromisoformat(value)
    except ValueError as error:
        raise ValueError("CAD_SERIALIZATION_SOURCE: house_manifest.generated_at is invalid") from error
    if observed.tzinfo is None or observed.utcoffset() is None:
        raise ValueError("CAD_SERIALIZATION_SOURCE: house_manifest.generated_at needs a timezone")
    return observed.astimezone(timezone.utc)


def serialize_cad_document(document: Drawing, input_data: GeneratorInput | None = None) -> bytes:
    """Finalize new output tags before hashing;never rewrite saved evidence."""
    observed = cad_snapshot_time(input_data)
    source_time = observed.isoformat() if observed is not None else "NOT PROVIDED"
    marker = f"{ezdxf.__version__}; SCAFFOLD snapshot_time={source_time}"
    hold_label_widths(document)
    buffer = io.StringIO()
    document.write(buffer)
    library_handles: set[str] = set()
    if "EZDXF_META" in document.rootdict:
        metadata = document.rootdict["EZDXF_META"]
        if not isinstance(metadata, Dictionary):
            raise ValueError("CAD_SERIALIZATION_SOURCE: EZDXF_META is not a dictionary")
        for name, entity in metadata.items():
            if name in _LIBRARY_METADATA:
                library_handles.add(str(entity.dxf.handle))

    # Use raw tags:loading a Drawing would itself reset its creation timestamp.
    normalized: list[DXFTag] = []
    in_header = False
    next_section = False
    header_name = ""
    entity_handle = ""
    for tag in ascii_tags_loader(io.StringIO(buffer.getvalue())):
        if tag.code == 0:
            entity_handle = ""
            if tag.value == "SECTION":
                next_section = True
            elif tag.value == "ENDSEC":
                in_header, header_name = False, ""
        elif next_section and tag.code == 2:
            in_header = tag.value == "HEADER"
            next_section = False
        if in_header:
            if tag.code == 9:
                header_name = str(tag.value)
            if header_name in _DATE_HEADERS:
                if observed is None:
                    continue
                if tag.code == 40:
                    tag = DXFTag(40, str(juliandate(observed.replace(tzinfo=None))))
            elif header_name in _GUID_HEADERS and tag.code == 2:
                tag = DXFTag(2, "SCAFFOLD_CONTENT_ID_PENDING")
        elif tag.code == 5:
            entity_handle = str(tag.value)
        elif entity_handle in library_handles and tag.code == 1:
            tag = DXFTag(1, marker)
        normalized.append(tag)

    _sort_class_records(normalized)
    lineage = ({key: str(getattr(input_data, key))
                for key in ("project_id", "spec_id", "design_run_id", "export_id")}
               if input_data is not None else {})
    digest = sha256(json.dumps({"schema": "scaffold.cad.serialization/1", "lineage": lineage,
                               "tags": [(tag.code, tag.value) for tag in normalized]},
                              sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    identities = {name: "{" + str(uuid5(NAMESPACE_URL, f"urn:scaffold:cad:{name}:{digest}")).upper() + "}"
                  for name in _GUID_HEADERS}
    output = io.StringIO()
    writer = TagWriter(output, dxfversion=document.dxfversion)
    in_header = False
    next_section = False
    header_name = ""
    for tag in normalized:
        if tag.code == 0 and tag.value == "SECTION":
            next_section = True
        elif next_section and tag.code == 2:
            in_header = tag.value == "HEADER"
            next_section = False
        elif tag.code == 0 and tag.value == "ENDSEC":
            in_header, header_name = False, ""
        if in_header:
            if tag.code == 9:
                header_name = str(tag.value)
            elif header_name in identities and tag.code == 2:
                tag = DXFTag(2, identities[header_name])
        writer.write_tag(tag)
    return output.getvalue().encode("utf-8")
