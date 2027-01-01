from __future__ import annotations

import hashlib
import io
import json
import uuid
from dataclasses import dataclass
from datetime import timedelta
from zipfile import ZIP_DEFLATED, ZipFile

from sqlalchemy import BigInteger, String, and_, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer, load_only

from app.models.bim_core import Floor, Project, ProjectSpec, Room
from app.models.drawing_export import Export
from app.models.layout_draft import LayoutDraft
from app.models.run_results import DesignRun
from app.services import export_store
from app.services.cross_artifact_trace import build_engineer_package_parity
from app.services.engineer_signoff import SignoffServiceError, has_complete_project_signoff, has_preliminary_basis
from app.services.generators.archive_serialization import write_archive_member
from app.services.generators.artifact_render import (
    CONSTRUCTION_NOTICE,
    artifact_render_scope, current_artifact_render, design_run_source_time, render_source_time,
)
from app.services.generators.cover_sheet_content import DOCUMENTS
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.pdf_design_system import project_lines

# reportlab is already a project dependency
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas as pdf_canvas

MIN_PACKAGE_EXPORT_CONTENT_BYTES = 100
PREVIEW_WARNING = "แบบตัวอย่างสำหรับดูและแก้ไขต่อเท่านั้น ห้ามใช้ยื่นขออนุญาตก่อสร้างหรือใช้ก่อสร้าง"


DOCUMENT_GENERATOR_CODES: tuple[str, ...] = (
    "BOQ-ARCH",
    "BOQ-ELEC",
    "BOQ-SAN",
    "BOQ-CONC",
    "BOQ-DW",
    "LOAD-SCHEDULE",
    "FIXTURE-SCHEDULE",
    "REBAR-SCHEDULE",
    "OWNER-SUMMARY",
    "STR-CALC",
    "PUMP-CALC",
    "SLD",
    "FLR-PLAN-PDF",
    "FLR-PLAN-DXF",
    "PIPE-LAYOUT",
)

PACKAGE_DOCUMENT_CODES: dict[str, tuple[str, ...]] = {
    "preview": (),  # Include only finished exports, even while the full batch is running.
    "owner": (
        "FLR-PLAN-PDF",
        "BOQ-ARCH",
        "BOQ-ELEC",
        "BOQ-SAN",
        "BOQ-CONC",
        "OWNER-SUMMARY",
    ),
    "engineer": DOCUMENT_GENERATOR_CODES,
    "contractor": (
        "FLR-PLAN-PDF",
        "FLR-PLAN-DXF",
        "BOQ-ARCH",
        "BOQ-ELEC",
        "BOQ-SAN",
        "BOQ-CONC",
        "BOQ-DW",
        "LOAD-SCHEDULE",
        "FIXTURE-SCHEDULE",
    ),
}

# Supplemental documents automatically bundled when present in run exports
# without changing the required PACKAGE_DOCUMENT_CODES contract (P2-05).
OPTIONAL_PACKAGE_DOCUMENT_CODES: dict[str, tuple[str, ...]] = {
    "preview": (
        "FLR-PLAN-PDF", "FLR-PLAN-DXF", "BIM-MODEL", "OWNER-SUMMARY",
        "A2", "A3", "A4", "A6", "A7", "A-11", "A-12", "A-24", "C4", "E3", "E4",
        "PIPE-LAYOUT", "SLD", "BOQ-ARCH", "BOQ-ELEC", "BOQ-SAN", "BOQ-CONC",
        "BOQ-DW", "LOAD-SCHEDULE", "FIXTURE-SCHEDULE", "REBAR-SCHEDULE",
        "A-00", "C3", "PUMP-CALC", "STR-CALC", "X2", "X3", "ASSUMPTION-REGISTER",
    ),
    "owner": ("BOQ-DW", "A2", "A3", "A4", "A6", "A7", "X3", "A-00", "A-11", "A-12", "BIM-MODEL", "ASSUMPTION-REGISTER"),
    "engineer": ("A2", "A3", "A4", "A6", "A7", "C3", "C4", "E3", "E4", "X2", "X3", "A-00", "A-11", "A-12", "A-24", "BIM-MODEL", "ASSUMPTION-REGISTER"),
    "contractor": ("A2", "A3", "A4", "A6", "A7", "C4", "E3", "E4", "PIPE-LAYOUT", "SLD", "X3", "A-00", "A-11", "A-12", "A-24", "BIM-MODEL", "ASSUMPTION-REGISTER"),
}

PACKAGE_ROLE_ALLOWLIST: dict[str, set[str]] = {
    "preview": {"Project Owner", "Engineer", "Design Engineer", "Admin", "Superuser"},
    "owner": {"Project Owner", "Engineer", "Design Engineer", "Admin", "Superuser"},
    "engineer": {"Engineer", "Design Engineer", "Admin", "Superuser"},
    "contractor": {"Project Owner", "Contractor", "Engineer", "Design Engineer", "Admin", "Superuser"},
}

DOC_DISCIPLINE: dict[str, str] = {
    "BOQ-ARCH": "architecture",
    "BOQ-ELEC": "electrical",
    "BOQ-SAN": "sanitary",
    "BOQ-CONC": "civil",
    "BOQ-DW": "architecture",
    "LOAD-SCHEDULE": "electrical",
    "FIXTURE-SCHEDULE": "sanitary",
    "REBAR-SCHEDULE": "civil",
    "OWNER-SUMMARY": "architecture",
    "STR-CALC": "civil",
    "PUMP-CALC": "sanitary",
    "SLD": "electrical",
    "FLR-PLAN-PDF": "architecture",
    "FLR-PLAN-DXF": "architecture",
    "PIPE-LAYOUT": "sanitary",
    "VALIDATION-REPORT": "validation",
    "AUDIT-PACK": "audit",
    "CALC-APPENDIX": "calculation",
    "ASSUMPTION-REGISTER": "architecture",
    "A-00": "architecture",
    "A-11": "architecture",
    "A-12": "architecture",
    "A-24": "architecture",
    "A2": "architecture",
    "A3": "architecture",
    "A4": "architecture",
    "A6": "architecture",
    "A7": "architecture",
    "C3": "civil",
    "C4": "civil",
    "E3": "electrical",
    "E4": "electrical",
    "X2": "validation",
    "X3": "architecture",
    "BIM-MODEL": "bim",
}


@dataclass(frozen=True)
class PackageBundle:
    content: bytes
    filename: str
    content_type: str = "application/zip"


class PackageBundleError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        missing_codes: list[str] | None = None,
        *,
        lock_reason: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.missing_codes = missing_codes or []
        self.lock_reason = lock_reason

    def to_detail(self) -> dict[str, object]:
        return {
            "code": self.code,
            "message": self.message,
            "missing_codes": self.missing_codes,
            **({"lock_reason": self.lock_reason} if self.lock_reason else {}),
        }


def normalize_audience(audience: str) -> str:
    normalized = audience.lower().removesuffix(".zip")
    if normalized not in PACKAGE_DOCUMENT_CODES:
        raise PackageBundleError(
            422,
            "invalid_package_audience",
            f"Unknown package audience: {audience}",
        )
    return normalized


def user_can_download_package(audience: str, role_names: set[str]) -> bool:
    return bool(PACKAGE_ROLE_ALLOWLIST[audience].intersection(role_names))


def _draw_cover_title(c: pdf_canvas.Canvas, name: str, font: str, page_width: float, page_height: float) -> None:
    """Print the whole project name at the largest size that fits between the page top and the project code."""
    # The pitch keeps a raised Thai tone mark clear of a lower vowel on the line above.
    size, pitch, above, below = 24.0, 1.64, 1.3, 0.35
    while True:
        lines = project_lines(c, name, font, size, page_width - 72)
        # A short name stays 60 pt from the top. A smaller one moves down only by the depth it gives up.
        last = 60 + below * (24 - size)
        first = last - (len(lines) - 1) * pitch * size
        if first - above * size >= 8 or size <= 6:
            break
        size -= 0.5
    c.setFont(font, size)
    for index, line in enumerate(lines):
        c.drawCentredString(page_width / 2, page_height - first - index * pitch * size, line)


def _generate_cover_pdf(
    project_name: str,
    project_code: str,
    audience: str,
    design_run_id: uuid.UUID,
    unavailable: tuple[str, ...] = (),
) -> bytes:
    """Generate a simple A4 portrait cover PDF for a ZIP package.

    Contains:
      - Project name
      - Project code
      - Audience type (Owner Pack / Engineer Pack / Contractor Pack)
      - Design run ID (first 8 chars)
      - Design source timestamp, or generation time if no source date exists
      - "PRELIMINARY" watermark text
      - Documents of this audience that the run had not issued yet
    """
    label = {
        "preview": "ชุดแบบตัวอย่างสำหรับแก้ไขต่อ (Preview)",
        "owner": "ชุดเอกสารสำหรับเจ้าของบ้าน (Owner Pack)",
        "engineer": "ชุดเอกสารสำหรับวิศวกร (Engineer Pack)",
        "contractor": "ชุดเอกสารสำหรับผู้รับเหมา (Contractor Pack)",
    }[normalize_audience(audience)]
    date_label = "เวลาอ้างอิงของแบบ" if current_artifact_render.get() is not None else "เวลาสร้างเอกสาร"

    buf = io.BytesIO()
    page_width, page_height = A4  # 595.27 x 841.89 pt
    c = pdf_canvas.Canvas(buf, pagesize=A4)

    font_name = get_pdf_font_name(bold=True)
    font_normal = get_pdf_font_name(bold=False)

    # ── Title block ──────────────────────────────────────────────────
    c.setFillColorRGB(0.1, 0.1, 0.2)
    c.rect(0, page_height - 140, page_width, 140, fill=1)

    c.setFillColorRGB(1, 1, 1)
    _draw_cover_title(c, project_name, font_name, page_width, page_height)

    c.setFont(font_normal, 14)
    c.drawCentredString(page_width / 2, page_height - 90, f"รหัสโครงการ {project_code}")

    # ── Audience label ────────────────────────────────────────────────
    c.setFillColorRGB(0.85, 0.63, 0.23)
    c.setFont(font_name, 20)
    c.drawCentredString(page_width / 2, page_height - 130, label)

    # ── Metadata block ────────────────────────────────────────────────
    c.setFillColorRGB(0.2, 0.2, 0.3)
    header_height = 280
    c.rect(0, page_height - header_height, page_width, 140, fill=1)

    c.setFillColorRGB(1, 1, 1)
    c.setFont(font_normal, 12)
    y = page_height - 170
    for line in (
        f"รอบออกแบบ {str(design_run_id)[:8]}",
        f"{date_label} {render_source_time():%Y-%m-%d %H:%M UTC}",
    ):
        c.drawCentredString(page_width / 2, y, line)
        y -= 20
    c.setFont(font_name, 16)
    if audience == "preview":
        c.setFont(font_name, 14)
        c.drawCentredString(page_width / 2, page_height - 245, PREVIEW_WARNING)
    else:
        c.drawCentredString(page_width / 2, page_height - 245, "แบบเบื้องต้น ห้ามใช้ก่อสร้าง")

    # ── PRELIMINARY watermark ────────────────────────────────────────
    c.saveState()
    c.setFillColorRGB(0.95, 0.87, 0.87)
    c.setFont(font_name, 72)
    footer_height = 40
    c.translate(page_width / 2, (page_height - header_height + footer_height) / 2)
    c.rotate(45)
    c.drawCentredString(0, 0, "PRELIMINARY")
    c.restoreState()

    # ── Documents the run had not issued when the package was made ────
    if unavailable:
        c.setFillColorRGB(0.6, 0.25, 0.05)
        c.setFont(font_name, 12)
        y = page_height - header_height - 24
        c.drawString(60, y, f"ยังไม่มีในชุดนี้ {len(unavailable)} รายการ ให้ดาวน์โหลดใหม่เมื่อสร้างเอกสารครบ")
        c.setFillColorRGB(0.2, 0.2, 0.3)
        c.setFont(font_normal, 10)
        for code in unavailable:
            y -= 14
            c.drawString(72, y, f"{code}  {DOCUMENTS[code][1]}")

    # ── Footer ───────────────────────────────────────────────────────
    c.setFillColorRGB(0.4, 0.4, 0.5)
    c.setFont(font_normal, 8)
    c.drawCentredString(
        page_width / 2, 20,
        "เอกสารนี้จัดทำโดยระบบ SCAFFOLD — ยังไม่ได้รับการรับรองจากวิศวกรผู้มีใบอนุญาต",
    )
    c.setFont(font_name, 9)
    c.drawCentredString(page_width / 2, 32, CONSTRUCTION_NOTICE)

    c.showPage()
    c.save()
    return finalize_archival_pdf(buf.getvalue())


async def build_project_package(
    db: AsyncSession,
    project_id: uuid.UUID,
    audience: str,
    role_names: set[str],
    run_id: uuid.UUID | None = None,
) -> PackageBundle:
    """Bundle the files of ``run_id``. Without it, use the latest run of the active revision."""
    normalized_audience = normalize_audience(audience)

    if not user_can_download_package(normalized_audience, role_names):
        raise PackageBundleError(
            403,
            "package_forbidden",
            f"Current role cannot download {normalized_audience} package",
        )

    project = await _get_project_or_error(db, project_id)
    include_snapshot = normalized_audience == "contractor"
    if run_id is None:
        design_run = await _get_latest_design_run_or_error(db, project_id, include_snapshot=include_snapshot)
    else:
        design_run = await _get_requested_design_run_or_error(
            db, project_id, run_id, normalized_audience, include_snapshot=include_snapshot,
        )

    if normalized_audience == "contractor":
        try:
            signed = await has_complete_project_signoff(db, project_id, design_run.id)
        except SignoffServiceError as exc:
            raise PackageBundleError(
                exc.status_code,
                exc.code,
                exc.message,
                missing_codes=exc.missing_codes,
            ) from exc
        if not signed:
            if has_preliminary_basis(design_run):
                raise PackageBundleError(
                    409,
                    "contractor_pack_locked",
                    "This draft cannot be released. Use verified inputs for a new run "
                    "and obtain current approvals for all disciplines.",
                    lock_reason="preliminary_basis",
                )
            raise PackageBundleError(
                409,
                "contractor_pack_locked",
                "Contractor package requires a release-eligible run with current approvals for all disciplines",
            )

    required_codes = PACKAGE_DOCUMENT_CODES[normalized_audience]
    export_map = await _load_export_map(
        db, design_run.id,
        codes=set(required_codes + OPTIONAL_PACKAGE_DOCUMENT_CODES.get(normalized_audience, ())),
    )
    preview = normalized_audience == "preview"
    optional_codes = tuple(
        code
        for code in OPTIONAL_PACKAGE_DOCUMENT_CODES.get(normalized_audience, ())
        if code not in required_codes
        and code in export_map
        and _valid_export_content(export_map[code]) is not None
        and (not preview or (
            export_map[code].design_run_id == design_run.id
            and export_map[code].format in {"pdf", "xlsx", "dxf", "zip", "ifc"}
        ))
    )
    if preview and not optional_codes:
        raise PackageBundleError(409, "preview_empty", "Generate at least one preview document first")
    missing_codes = [
        code
        for code in required_codes
        if code not in export_map or _valid_export_content(export_map[code]) is None
    ]
    if missing_codes:
        raise PackageBundleError(
            409,
            "package_incomplete",
            f"{normalized_audience} package is missing required exports",
            missing_codes=missing_codes,
        )

    cross_artifact_parity: dict[str, object] | None = None
    if normalized_audience == "engineer":
        cross_artifact_parity = build_engineer_package_parity(export_map)
        if cross_artifact_parity["verdict"] != "PASS":
            raw_parity_errors = cross_artifact_parity.get("errors")
            parity_errors = [
                str(error)
                for error in (
                    raw_parity_errors
                    if isinstance(raw_parity_errors, list)
                    else []
                )
            ]
            raise PackageBundleError(
                409,
                "cross_artifact_mismatch",
                "Engineer package cross-artifact parity failed: "
                + "; ".join(parity_errors[:5]),
            )

    bundled_codes = tuple(required_codes) + optional_codes
    expected_codes = tuple(dict.fromkeys(required_codes + OPTIONAL_PACKAGE_DOCUMENT_CODES.get(normalized_audience, ())))
    unavailable = tuple(code for code in expected_codes if code not in bundled_codes)
    buffer = io.BytesIO()
    design_source_time = design_run_source_time(
        getattr(design_run, "created_at", None), getattr(design_run, "finished_at", None),
    )
    package_identity = uuid.uuid5(design_run.id, f"scaffold-package/{normalized_audience}")
    with (
        artifact_render_scope(design_source_time, package_identity),
        ZipFile(buffer, mode="w", compression=ZIP_DEFLATED) as zip_file,
    ):
        # ── Step 1: Write cover.pdf as first entry (index 0) ────────
        cover_pdf_bytes = _generate_cover_pdf(
            project_name=project.name,
            project_code=project.code,
            audience=normalized_audience,
            design_run_id=design_run.id,
            unavailable=unavailable,
        )
        write_archive_member(zip_file, "cover.pdf", cover_pdf_bytes)

        # ── Step 2: Write document entries ──────────────────────────
        document_manifest_entries: list[dict[str, object]] = []
        for index, doc_code in enumerate(bundled_codes, start=1):
            export = export_map[doc_code]
            export_content = _valid_export_content(export)
            if export_content is None:
                raise PackageBundleError(
                    409,
                    "package_incomplete",
                    f"{normalized_audience} package has an invalid export",
                    missing_codes=[doc_code],
                )
            # Preserve the original CAD ZIP in previews so its proofs, fonts and relative paths stay intact.
            if not preview and doc_code == "FLR-PLAN-DXF" and export_content.startswith(b"PK\x03\x04"):
                dxf_files: list[tuple[str, str, bytes]] = []
                with ZipFile(io.BytesIO(export_content)) as sub_zip:
                    for sub_name in sub_zip.namelist():
                        sub_data = sub_zip.read(sub_name)
                        if sub_name == "manifest.json":
                            # Write the DXF sub-manifest under an audience-scoped path
                            # instead of root manifest.json (Step 3 writes the real one).
                            try:
                                manifest_data = json.loads(sub_data.decode("utf-8"))
                                manifest_data["audience"] = normalized_audience
                                floor_entries = manifest_data.get("floors", manifest_data.get("files", []))
                                for file_info in floor_entries:
                                    path_key = "dxf_file" if "dxf_file" in file_info else "path"
                                    if path_key in file_info:
                                        file_info[path_key] = f"{normalized_audience}/{file_info[path_key]}"
                                write_archive_member(
                                    zip_file,
                                    f"{normalized_audience}/dxf_manifest.json",
                                    json.dumps(manifest_data, indent=2),
                                )
                            except Exception:
                                write_archive_member(
                                    zip_file,
                                    f"{normalized_audience}/dxf_manifest.json",
                                    sub_data,
                                )
                        else:
                            entry_path = f"{normalized_audience}/{sub_name}"
                            write_archive_member(zip_file, entry_path, sub_data)
                            if sub_name.lower().endswith(".dxf"):
                                dxf_files.append((sub_name, entry_path, sub_data))
                # Add FLR-PLAN-DXF to manifest entries — one per concrete DXF file
                extension = export.format or "dxf"
                if dxf_files:
                    for source_name, dxf_name, dxf_data in dxf_files:
                        document_manifest_entries.append(
                            {
                                "index": index,
                                "doc_code": doc_code,
                                "filename": dxf_name,
                                "source_filename": source_name,
                                "format": extension,
                                **_manifest_export_fields(
                                    export,
                                    dxf_data,
                                    container_content=export_content,
                                ),
                            }
                        )
                else:
                    # No DXF files found in sub-zip — skip manifest entry entirely.
                    # A manifest entry with a bare directory prefix is worse than none.
                    pass
            else:
                extension = export.format or "bin"
                prefix = "PRELIMINARY_" if preview else ""
                entry_name = (
                    f"{normalized_audience}/"
                    f"{prefix}{index:02d}_{doc_code}.{extension}"
                )
                if doc_code != "A-00":
                    write_archive_member(zip_file, entry_name, export_content)
                document_manifest_entries.append(
                    {
                        "index": index,
                        "doc_code": doc_code,
                        "filename": entry_name,
                        "format": extension,
                        **_manifest_export_fields(export, export_content),
                    }
                )

        index_entry = next((entry for entry in document_manifest_entries
                            if entry["doc_code"] == "A-00"), None)
        if index_entry is not None:
            from app.services.exports import ExportService

            files = tuple((str(entry["doc_code"]), str(entry["filename"]))
                          for entry in document_manifest_entries)
            index_export = export_map["A-00"]
            index_pdf = await ExportService().render_package_index(
                db, design_run.id, index_export.id, files,
            )
            write_archive_member(zip_file, str(index_entry["filename"]), index_pdf)
            # Preserve the digest of the validated original before recording the audience copy.
            index_entry["source_export_sha256"] = index_entry["sha256"]
            index_entry.update(_manifest_export_fields(index_export, index_pdf))
            index_entry["index_scope"] = normalized_audience

        # ── Step 3: Write top-level manifest.json ───────────────────
        manifest = {
            "audience": normalized_audience,
            "project_id": str(project.id),
            "spec_id": str(design_run.spec_id),
            "design_run_id": str(design_run.id),
            "generated_at": render_source_time().isoformat(),
            "document_count": len(document_manifest_entries),
            "documents": document_manifest_entries,
            "unavailable_codes": list(unavailable),
            "expected_document_count": len(expected_codes),
        }
        if cross_artifact_parity is not None:
            manifest["cross_artifact_parity"] = cross_artifact_parity
        if preview:
            manifest.update({
                "status": "PRELIMINARY",
                "construction_release": False,
                "warning": PREVIEW_WARNING,
            })
            instructions = (
                f"PRELIMINARY — {PREVIEW_WARNING}\n"
                "FOR REVIEW AND EDITING ONLY. NOT FOR PERMIT OR CONSTRUCTION.\n\n"
                f"โครงการ {project.code} · รอบ {design_run.id}\n"
                f"ไฟล์พร้อมดาวน์โหลด {len(bundled_codes)}/{len(expected_codes)} รายการ\n"
                "ชุดนี้รวมเฉพาะไฟล์ที่สร้างเสร็จแล้วในรอบเดียวกัน อาจยังมีข้อมูลสมมติและเอกสารไม่ครบ\n"
                "เปิด PDF เพื่อดูแบบ แตกไฟล์ FLR-PLAN-DXF.zip ก่อนแก้แบบ CAD "
                "นำเข้า IFC ในโปรแกรม BIM หรือแก้ปริมาณและราคาใน Excel ตามไฟล์ที่มี\n"
                "ก่อนนำไปใช้งานจริง ให้ตรวจสภาพพื้นที่ ผลดิน แนวเขต ระดับท่อ และสเปกอุปกรณ์ "
                "แล้วให้ผู้ออกแบบและวิศวกรตรวจและลงนามในแบบที่แก้ไขแล้ว\n\n"
                "ไฟล์ที่แนบ\n" + "\n".join(str(entry["filename"]) for entry in document_manifest_entries)
                + "\n\nรายการที่ไม่ได้แนบ\n" + (", ".join(unavailable) or "ไม่มี") + "\n"
            )
            write_archive_member(zip_file, "README-PRELIMINARY.txt", instructions.encode("utf-8-sig"))
        write_archive_member(zip_file, "manifest.json", json.dumps(manifest, indent=2))

        # Write lineage as ZIP comment (uncompressed, always visible in raw bytes).
        # This ensures design_run_id and project_id are searchable in the raw ZIP
        # content without decompressing individual entries.
        lineage_comment = json.dumps({
            "project_id": str(project.id),
            "design_run_id": str(design_run.id),
        })
        zip_file.comment = lineage_comment.encode("utf-8")

    filename = ("PRELIMINARY_" if preview else "") + (
        f"{project.code}_{normalized_audience}_pack_"
        f"run-{str(design_run.id)[:8]}.zip"
    )
    return PackageBundle(content=buffer.getvalue(), filename=filename)


def _manifest_export_fields(
    export: Export,
    content: bytes,
    *,
    container_content: bytes | None = None,
) -> dict[str, object]:
    """Bind a package entry to its persisted export and source lineage."""

    metadata = (
        export.export_metadata
        if isinstance(export.export_metadata, dict)
        else {}
    )
    fields: dict[str, object] = {
        "export_id": str(export.id),
        "design_run_id": str(export.design_run_id),
        "bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
        "design_basis_hash": str(metadata.get("design_basis_hash") or ""),
        "source_model_hash": str(metadata.get("source_model_hash") or ""),
        "source_status": str(metadata.get("source_status") or ""),
    }
    if container_content is not None:
        fields["container_bytes"] = len(container_content)
        fields["container_sha256"] = hashlib.sha256(container_content).hexdigest()
    return fields


async def list_project_schedule(
    db: AsyncSession,
    project_id: uuid.UUID,
) -> dict[str, object]:
    project = await _get_project_or_error(db, project_id)
    design_run = await _get_latest_design_run_or_none(db, project_id, include_in_progress=True)
    # A fresh tab cannot observe Brief's mutation. Do not offer an older run
    # for export while a newer one is being calculated on the current spec.
    if design_run is not None and design_run.status in ("pending", "running"):
        return {
            "project_id": str(project.id),
            "project_name": project.name,
            "design_run_id": None,
            "run_in_progress": True,
            "rows": [],
        }
    export_map = await _load_export_index(db, design_run.id) if design_run else {}

    floors_result = await db.execute(
        select(Floor).options(load_only(Floor.id, Floor.name, Floor.floor_number, raiseload=True))
        .where(Floor.project_id == project_id).order_by(Floor.floor_number)
    )
    floors = {floor.id: floor for floor in floors_result.scalars().all()}

    rooms_result = await db.execute(
        select(Room).options(load_only(Room.id, Room.floor_id, Room.name, raiseload=True))
        .where(Room.project_id == project_id).order_by(Room.sort_order)
    )
    rows: list[dict[str, object]] = []
    for room in rooms_result.scalars().all():
        floor = floors.get(room.floor_id)
        for discipline in ("architecture", "electrical", "sanitary", "civil"):
            doc_codes = [
                code for code, doc_discipline in DOC_DISCIPLINE.items()
                if doc_discipline == discipline and code in DOCUMENT_GENERATOR_CODES
            ]
            ready_codes = [code for code in doc_codes if code in export_map]
            rows.append(
                {
                    "room_id": str(room.id),
                    "room": room.name,
                    "floor": floor.name if floor else "Unassigned",
                    "floor_number": floor.floor_number if floor else None,
                    "discipline": discipline,
                    "status": "ready" if ready_codes else "pending",
                    "export_codes": ready_codes,
                    "export_action": (
                        f"/api/v1/design-runs/{design_run.id}/exports"
                        if design_run else None
                    ),
                }
            )

    return {
        "project_id": str(project.id),
        "project_name": project.name,
        "design_run_id": str(design_run.id) if design_run else None,
        "rows": rows,
    }


def get_export_document_code(export: Export) -> str:
    return _document_code((export.export_metadata or {}).get("document_code"), export.file_path)


def _document_code(value: object, file_path: str) -> str:
    if isinstance(value, str) and value:
        return value
    return (file_path.rsplit("/", 1)[-1].split(".", 1)[0]).upper()


def _valid_export_content(export: Export) -> bytes | None:
    content = export.content
    if content is None:
        return None
    content_bytes = bytes(content)
    if len(content_bytes) <= MIN_PACKAGE_EXPORT_CONTENT_BYTES:
        return None
    if export.file_size_bytes is not None and export.file_size_bytes != len(content_bytes):
        return None
    return content_bytes


async def _get_project_or_error(db: AsyncSession, project_id: uuid.UUID) -> Project:
    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalars().first()
    if project is None:
        raise PackageBundleError(404, "project_not_found", "Project not found")
    return project


# A calculation runs inside one request, which the gateway stops after five minutes. A row
# still marked running after twice that time lost its server and will never complete.
RUN_IN_PROGRESS_LIMIT = timedelta(minutes=10)


async def _get_latest_design_run_or_none(
    db: AsyncSession,
    project_id: uuid.UUID,
    *,
    include_snapshot: bool = False,
    include_in_progress: bool = False,
) -> DesignRun | None:
    spec_result = await db.execute(
        select(ProjectSpec).options(load_only(ProjectSpec.id, raiseload=True))
        .where(ProjectSpec.project_id == project_id)
        .where(ProjectSpec.is_latest.is_(True))
        .order_by(ProjectSpec.version.desc())
        .limit(1)
    )
    latest_spec = spec_result.scalars().first()
    if latest_spec is None:
        return None

    fields = (
        DesignRun.id, DesignRun.spec_id, DesignRun.created_at, DesignRun.finished_at,
        DesignRun.status,
    )
    projection = (
        load_only(*fields, DesignRun.input_snapshot, raiseload=True)
        if include_snapshot else load_only(*fields, raiseload=True)
    )
    result = await db.execute(
        select(DesignRun).options(projection)
        .where(DesignRun.project_id == project_id)
        .where(DesignRun.spec_id == latest_spec.id)
        .where(
            or_(
                DesignRun.status == "completed",
                and_(
                    DesignRun.status.in_(("pending", "running")),
                    DesignRun.created_at > func.now() - RUN_IN_PROGRESS_LIMIT,
                ),
            )
            if include_in_progress else DesignRun.status == "completed"
        )
        .order_by(DesignRun.created_at.desc(), DesignRun.id.desc())
        .limit(1)
    )
    return result.scalars().first()


async def _get_latest_design_run_or_error(
    db: AsyncSession,
    project_id: uuid.UUID,
    *,
    include_snapshot: bool = True,
) -> DesignRun:
    design_run = await _get_latest_design_run_or_none(db, project_id, include_snapshot=include_snapshot)
    if design_run is None:
        raise PackageBundleError(
            409,
            "package_incomplete",
            "No design run is available for package assembly",
            missing_codes=list(PACKAGE_DOCUMENT_CODES["owner"]),
        )
    return design_run


async def _get_requested_design_run_or_error(
    db: AsyncSession,
    project_id: uuid.UUID,
    run_id: uuid.UUID,
    audience: str,
    *,
    include_snapshot: bool,
) -> DesignRun:
    """The run the reader has open. Another run is never used in its place."""
    fields = (DesignRun.id, DesignRun.spec_id, DesignRun.status, DesignRun.created_at, DesignRun.finished_at)
    projection = (
        load_only(*fields, DesignRun.input_snapshot, raiseload=True)
        if include_snapshot else load_only(*fields, raiseload=True)
    )
    design_run = (await db.execute(
        select(DesignRun).options(projection)
        .where(DesignRun.id == run_id, DesignRun.project_id == project_id)
    )).scalars().first()
    if design_run is None:
        raise PackageBundleError(404, "run_not_found", "This design run is not in the project")
    if design_run.status != "completed":
        raise PackageBundleError(409, "run_not_completed", "This design run has not completed")
    if audience != "preview":
        # A draft that never became the active design can be reviewed but not issued.
        draft_status = await db.scalar(
            select(LayoutDraft.status).where(
                LayoutDraft.project_id == project_id, LayoutDraft.spec_id == design_run.spec_id)
        )
        if draft_status is not None and draft_status != "promoted":
            raise PackageBundleError(
                409, "draft_not_promoted",
                "This layout is a draft. Only its preliminary preview package can be downloaded",
            )
    return design_run


@dataclass(frozen=True)
class _IssuedFile:
    id: uuid.UUID
    file_path: str
    sheets: int | None = None
    storage: dict[str, object] | None = None


async def _load_export_index(
    db: AsyncSession,
    design_run_id: uuid.UUID,
    *,
    batch_id: uuid.UUID | None = None,
) -> dict[str, _IssuedFile]:
    """Newest valid file per code. Check DB sizes and verified R2 records without fetching BYTEA."""
    size = func.octet_length(Export.content)
    storage = Export.export_metadata[export_store.STORAGE_METADATA_KEY]
    r2_verified = and_(
        storage["state"].astext == "verified",
        storage["backend"].astext.in_(("r2", "dual")),
        storage["export_id"].astext == cast(Export.id, String),
        storage["design_run_id"].astext == cast(Export.design_run_id, String),
        storage["project_id"].astext == cast(Export.project_id, String),
        func.length(storage["sha256"].astext) == 64,
        Export.file_size_bytes.is_not(None),
        Export.file_size_bytes > MIN_PACKAGE_EXPORT_CONTENT_BYTES,
        cast(storage["size_bytes"].astext, BigInteger) == Export.file_size_bytes,
    )
    stmt = select(
        Export.id,
        Export.file_path,
        Export.export_metadata["document_code"].label("code"),
        Export.export_metadata["issued_sheets"].label("sheets"),
        storage.label("storage"),
    ).where(
        Export.design_run_id == design_run_id,
        or_(
            and_(
                size > MIN_PACKAGE_EXPORT_CONTENT_BYTES,
                or_(Export.file_size_bytes.is_(None), Export.file_size_bytes == size),
            ),
            r2_verified,
        ),
    ).order_by(Export.exported_at.desc(), Export.id.desc())
    if batch_id is not None:
        stmt = stmt.where(Export.export_metadata["batch_id"].astext == str(batch_id))
    issued: dict[str, _IssuedFile] = {}
    for row in await db.execute(stmt):
        code = _document_code(row.code, row.file_path)
        raw_storage = getattr(row, "storage", None)
        issued.setdefault(
            code,
            _IssuedFile(
                row.id,
                row.file_path,
                getattr(row, "sheets", None),
                raw_storage if isinstance(raw_storage, dict) else None,
            ),
        )
    return issued


async def _load_export_map(
    db: AsyncSession,
    design_run_id: uuid.UUID,
    *,
    codes: set[str] | None = None,
) -> dict[str, Export]:
    """Read content for selected winners only, using R2 without DB BYTEA whenever verified."""
    import asyncio

    issued = await _load_export_index(db, design_run_id)
    selected_files = {
        file.id: (code, file.storage)
        for code, file in issued.items()
        if codes is None or code in codes
    }
    if not selected_files:
        return {}

    r2_ready = export_store.configured()
    r2_ids = [
        export_id
        for export_id, (_, storage) in selected_files.items()
        if r2_ready and isinstance(storage, dict) and storage.get("state") == "verified"
    ]
    db_ids = [export_id for export_id in selected_files if export_id not in set(r2_ids)]

    export_map: dict[str, Export] = {}
    if db_ids:
        result = await db.execute(
            select(Export)
            .where(Export.design_run_id == design_run_id, Export.id.in_(db_ids))
            .order_by(Export.exported_at.desc(), Export.id.desc())
        )
        for export in result.scalars():
            code = get_export_document_code(export)
            selected_code, _ = selected_files.get(export.id, (None, None))
            if selected_code == code and _valid_export_content(export) is not None:
                export_map[code] = export

    if r2_ids:
        result = await db.execute(
            select(Export)
            .options(defer(Export.content, raiseload=True))
            .where(Export.design_run_id == design_run_id, Export.id.in_(r2_ids))
            .order_by(Export.exported_at.desc(), Export.id.desc())
        )
        for export in result.scalars():
            code = get_export_document_code(export)
            selected_code, _ = selected_files.get(export.id, (None, None))
            if selected_code != code:
                continue
            storage_dict = (export.export_metadata or {}).get(export_store.STORAGE_METADATA_KEY)
            ref = export_store.DocumentRef.from_storage_metadata(
                storage_dict,
                expected_export_id=export.id,
                expected_design_run_id=export.design_run_id,
                expected_project_id=export.project_id,
                expected_format=export.format,
                expected_size_bytes=export.file_size_bytes,
                min_bytes=MIN_PACKAGE_EXPORT_CONTENT_BYTES,
            )
            if ref is None:
                continue
            body: bytes | None = None
            try:
                body = await asyncio.to_thread(export_store.read_document, ref)
            except export_store.ExportStorageUnavailableError:
                body = None
            if body is None and isinstance(storage_dict, dict) and storage_dict.get("backend") == "dual":
                fallback = await db.scalar(select(Export.content).where(Export.id == export.id))
                body = export_store.verify_fallback_copy(fallback, ref)
            if body is None:
                continue
            # Detach before hydrating content in memory so R2 bytes are never flushed back to Neon.
            if export in db:
                db.expunge(export)
            export.content = body
            if _valid_export_content(export) is not None:
                export_map[code] = export

    return export_map
