"""Lossless archival serialization for internally generated PDFs.

Conformance is independently checked with veraPDF in acceptance tests; adding
an identification packet alone is never a validation result.
"""
from __future__ import annotations

from collections.abc import Mapping
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from xml.dom import minidom

from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject, BooleanObject, ByteStringObject, DecodedStreamObject, DictionaryObject,
    NameObject, NumberObject, StreamObject, TextStringObject,
)

from app.services.generators.artifact_render import current_artifact_render

ICC_PATH = Path(__file__).resolve().parents[2] / "assets/color_profiles/sRGB2014.icc"
ICC_SHA256 = "384b832de3412066743b52a75ee906b6fb9fb8d9e09e936fc2c43223815c6e0a"
NS = {"x": "adobe:ns:meta/", "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
      "dc": "http://purl.org/dc/elements/1.1/", "pdf": "http://ns.adobe.com/pdf/1.3/",
      "xmp": "http://ns.adobe.com/xap/1.0/", "pdfaid": "http://www.aiim.org/pdfa/ns/id/"}


def _archival_metadata(reader: PdfReader, *, part: str = "2") -> bytes:
    catalog = reader.trailer["/Root"]
    if not isinstance(catalog, DictionaryObject):
        raise ValueError("PDF_ARCHIVAL: invalid document catalog")
    previous = catalog.get("/Metadata")
    if previous is not None:
        stream = previous.get_object()
        if not isinstance(stream, StreamObject):
            raise ValueError("PDF_ARCHIVAL: invalid existing XML metadata stream")
        data = stream.get_data()
        if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
            raise ValueError("PDF_ARCHIVAL: unsafe existing XML metadata")
        doc = minidom.parseString(data)
    else:
        doc = minidom.parseString(f'<x:xmpmeta xmlns:x="{NS["x"]}"/>')
    matches = doc.getElementsByTagNameNS(NS["rdf"], "RDF")
    rdf = matches[0] if matches else doc.createElementNS(NS["rdf"], "rdf:RDF")
    if not matches:
        if doc.documentElement is None:
            raise ValueError("PDF_ARCHIVAL: XML metadata has no root")
        doc.documentElement.appendChild(rdf)
    rdf.setAttribute("xmlns:rdf", NS["rdf"])
    description = doc.createElementNS(NS["rdf"], "rdf:Description")
    description.setAttributeNS(NS["rdf"], "rdf:about", "")
    for prefix, uri in NS.items():
        description.setAttribute("xmlns:" + prefix, uri)
    rdf.appendChild(description)

    def set_value(prefix: str, field: str, value: str, container: str | None = None) -> None:
        for owner in rdf.getElementsByTagNameNS(NS["rdf"], "Description"):
            if owner.hasAttributeNS(NS[prefix], field):
                owner.removeAttributeNS(NS[prefix], field)
            for old in list(owner.childNodes):
                if old.namespaceURI == NS[prefix] and old.localName == field:
                    owner.removeChild(old)
        element = doc.createElementNS(NS[prefix], prefix + ":" + field)
        description.appendChild(element)
        if container is not None:
            sequence = doc.createElementNS(NS["rdf"], "rdf:" + container)
            element.appendChild(sequence)
            element = doc.createElementNS(NS["rdf"], "rdf:li")
            sequence.appendChild(element)
            if container == "Alt":
                element.setAttributeNS("http://www.w3.org/XML/1998/namespace", "xml:lang", "x-default")
        element.appendChild(doc.createTextNode(value))

    set_value("pdfaid", "part", part)
    set_value("pdfaid", "conformance", "B")
    info = reader.metadata
    if info is not None:
        for key, prefix, field, container in (
            ("/Title", "dc", "title", "Alt"), ("/Author", "dc", "creator", "Seq"),
            ("/Subject", "dc", "description", "Alt"), ("/Keywords", "pdf", "Keywords", None),
            ("/Producer", "pdf", "Producer", None), ("/Creator", "xmp", "CreatorTool", None),
        ):
            value = info.get(key)
            if value is not None:
                set_value(prefix, field, str(value), container)
        for value, field in ((info.creation_date, "CreateDate"), (info.modification_date, "ModifyDate")):
            if value is not None:
                set_value("xmp", field, value.isoformat())
    encoded = doc.toxml(encoding="utf-8")
    assert isinstance(encoded, bytes)
    return encoded


def _add_view_layers(writer: PdfWriter, layers: Mapping[str, str]) -> None:
    """Bind marked content to document-wide PDF optional content groups, all visible by default."""
    if "/OCProperties" in writer.root_object:
        raise ValueError("PDF_ARCHIVAL: existing optional content cannot be replaced")
    groups = DictionaryObject()
    order = ArrayObject()
    for key, title in layers.items():
        ref = writer._add_object(DictionaryObject({
            NameObject("/Type"): NameObject("/OCG"), NameObject("/Name"): TextStringObject(title),
        }))
        groups[NameObject("/" + key)] = ref
        order.append(ref)
    writer.root_object[NameObject("/OCProperties")] = DictionaryObject({
        NameObject("/OCGs"): order,
        NameObject("/D"): DictionaryObject({
            NameObject("/Name"): TextStringObject("All drawing layers"),
            NameObject("/Order"): order,
            NameObject("/ON"): order,
            NameObject("/BaseState"): NameObject("/ON"),
        }),
    })
    for page in writer.pages:
        resources = page["/Resources"]
        if not isinstance(resources, DictionaryObject) or "/Properties" in resources:
            raise ValueError("PDF_ARCHIVAL: expected fresh drawing resources")
        resources[NameObject("/Properties")] = groups


def _attach_embedded_files(
    writer: PdfWriter,
    embedded_files: Mapping[str, tuple[str, bytes]],
) -> None:
    """Attach machine-readable files (e.g. JSON) as PDF/A-3 Associated Files (/EmbeddedFiles + /AF)."""
    names_array = ArrayObject()
    af_array = ArrayObject()
    for filename, (mime_type, payload) in embedded_files.items():
        ef_stream = DecodedStreamObject()
        ef_stream.set_data(payload)
        subtype_escaped = "/" + mime_type  # The writer escapes the slash.
        ef_stream.update({
            NameObject("/Type"): NameObject("/EmbeddedFile"),
            NameObject("/Subtype"): NameObject(subtype_escaped),
            NameObject("/Params"): DictionaryObject({
                NameObject("/Size"): NumberObject(len(payload)),
            }),
        })
        ef_ref = writer._add_object(ef_stream)
        filespec = DictionaryObject({
            NameObject("/Type"): NameObject("/Filespec"),
            NameObject("/F"): TextStringObject(filename),
            NameObject("/UF"): TextStringObject(filename),
            NameObject("/Desc"): TextStringObject(f"SCAFFOLD machine-readable register ({filename})"),
            NameObject("/AFRelationship"): NameObject("/Data"),
            NameObject("/EF"): DictionaryObject({
                NameObject("/F"): ef_ref,
                NameObject("/UF"): ef_ref,
            }),
        })
        fs_ref = writer._add_object(filespec)
        names_array.append(TextStringObject(filename))
        names_array.append(fs_ref)
        af_array.append(fs_ref)
    names_dict = writer.root_object.get("/Names")
    if not isinstance(names_dict, DictionaryObject):
        names_dict = DictionaryObject()
    names_dict[NameObject("/EmbeddedFiles")] = DictionaryObject({
        NameObject("/Names"): names_array,
    })
    writer.root_object[NameObject("/Names")] = names_dict
    writer.root_object[NameObject("/AF")] = af_array


def finalize_archival_pdf(
    content: bytes,
    *,
    layers: Mapping[str, str] | None = None,
    embedded_files: Mapping[str, tuple[str, bytes]] | None = None,
) -> bytes:
    """Preserve all page/vector/text streams; add archival metadata and colour basis."""
    reader = PdfReader(BytesIO(content), strict=True)
    if reader.is_encrypted:
        raise ValueError("PDF_ARCHIVAL: encrypted source must not be rewritten")
    root = reader.trailer["/Root"]
    if not isinstance(root, DictionaryObject):
        raise ValueError("PDF_ARCHIVAL: invalid document catalog")
    form_ref = root.get("/AcroForm")
    form = form_ref.get_object() if form_ref is not None else DictionaryObject()
    if not isinstance(form, DictionaryObject):
        raise ValueError("PDF_ARCHIVAL: invalid form dictionary")
    pending = list(form.get("/Fields", []))
    signature = False
    while pending:
        entry = pending.pop().get_object()
        if not isinstance(entry, DictionaryObject):
            raise ValueError("PDF_ARCHIVAL: invalid form field")
        signature = signature or entry.get("/FT") == "/Sig"
        pending.extend(entry.get("/Kids", []))
    if "/Perms" in root or signature:
        raise ValueError("PDF_ARCHIVAL: signed/signature-bearing source must not be rewritten")
    profile = ICC_PATH.read_bytes()
    if sha256(profile).hexdigest() != ICC_SHA256:
        raise ValueError("PDF_ARCHIVAL: pinned ICC profile checksum mismatch")
    render = current_artifact_render.get()
    if render is not None:
        info_ref = reader.trailer.get("/Info")
        info = info_ref.get_object() if info_ref is not None else DictionaryObject()
        if not isinstance(info, DictionaryObject):
            raise ValueError("PDF_ARCHIVAL: invalid document information")
        if info_ref is None:
            reader.trailer[NameObject("/Info")] = info
        stamp = TextStringObject(render.source_time.strftime("D:%Y%m%d%H%M%S+00'00'"))
        for key in ("/CreationDate", "/ModDate"):
            info[NameObject(key)] = stamp
        content_digest = sha256(render.export_id.bytes)
        for field in ("/Title", "/Subject", "/Creator"):
            content_digest.update(str(info.get(field, "")).encode("utf-8") + b"\x00")
        for page in reader.pages:
            contents = page.get_contents()
            content_digest.update(sha256(contents.get_data() if contents is not None else b"").digest())
            content_digest.update(str((list(page.mediabox), list(page.cropbox), page.rotation)).encode("ascii"))
        identity = ByteStringObject(content_digest.digest()[:16])
        reader.trailer[NameObject("/ID")] = ArrayObject([identity, identity])
    # Clone the actual source trailer identity. Seed it on the in-memory
    # reader when absent, rather than relying on a private writer attribute
    # whose name changed in pypdf 7.2.
    if "/ID" not in reader.trailer:
        identity = ByteStringObject(sha256(content).digest()[:16])
        reader.trailer[NameObject("/ID")] = ArrayObject([identity, identity])
    writer = PdfWriter()
    writer.clone_document_from_reader(reader)
    writer.pdf_header = "%PDF-1.7"
    if layers:
        _add_view_layers(writer, layers)
    if embedded_files:
        _attach_embedded_files(writer, embedded_files)
    metadata = DecodedStreamObject()
    metadata.set_data(_archival_metadata(reader, part="3" if embedded_files else "2"))
    metadata.update({NameObject("/Type"): NameObject("/Metadata"), NameObject("/Subtype"): NameObject("/XML")})
    writer.root_object[NameObject("/Metadata")] = writer._add_object(metadata)
    icc = DecodedStreamObject()
    icc.set_data(profile)
    icc[NameObject("/N")] = NumberObject(3)
    intent = DictionaryObject({NameObject("/Type"): NameObject("/OutputIntent"),
        NameObject("/S"): NameObject("/GTS_PDFA1"),
        NameObject("/OutputConditionIdentifier"): TextStringObject("sRGB2014"),
        NameObject("/Info"): TextStringObject("sRGB2014 (International Color Consortium)"),
        NameObject("/DestOutputProfile"): writer._add_object(icc)})
    writer.root_object[NameObject("/OutputIntents")] = ArrayObject([writer._add_object(intent)])
    for page in writer.pages:
        if "/Group" not in page:
            page[NameObject("/Group")] = DictionaryObject({
                NameObject("/S"): NameObject("/Transparency"),
                NameObject("/CS"): NameObject("/DeviceRGB"),
                NameObject("/I"): BooleanObject(True),
            })
    output = BytesIO()
    writer.write(output)
    result = output.getvalue()
    reopened = PdfReader(BytesIO(result), strict=True)
    source_ids = reader.trailer.get("/ID")
    actual_ids = reopened.trailer.get("/ID")
    if (not isinstance(source_ids, ArrayObject) or not isinstance(actual_ids, ArrayObject)
            or len(source_ids) != 2 or len(actual_ids) != 2
            or any(not isinstance(item, (ByteStringObject, TextStringObject))
                   for item in (*source_ids, *actual_ids))
            or [item.original_bytes for item in actual_ids if isinstance(item, (ByteStringObject, TextStringObject))]
            != [item.original_bytes for item in source_ids if isinstance(item, (ByteStringObject, TextStringObject))]):
        raise ValueError("PDF_ARCHIVAL: document identity changed")
    if len(reopened.pages) != len(reader.pages):
        raise ValueError("PDF_ARCHIVAL: page inventory changed")
    for before, after in zip(reader.pages, reopened.pages, strict=True):
        a, b = before.get_contents(), after.get_contents()
        if ((a.get_data() if a is not None else b"") != (b.get_data() if b is not None else b"")
                or before.mediabox != after.mediabox or before.cropbox != after.cropbox
                or before.rotation != after.rotation):
            raise ValueError("PDF_ARCHIVAL: page stream, boxes or rotation changed")
    return result
