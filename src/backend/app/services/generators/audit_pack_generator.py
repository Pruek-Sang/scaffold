from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import StyleSheet1, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from app.services.generators.artifact_render import CONSTRUCTION_NOTICE, render_source_date_label, render_source_time
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.pdf_fonts import get_pdf_font_name


def _notice(canvas: Any, document: Any) -> None:
    canvas.saveState()
    canvas.setFont(get_pdf_font_name(bold=True), 8)
    canvas.drawCentredString(document.pagesize[0] / 2, 18, CONSTRUCTION_NOTICE)
    canvas.restoreState()


def _review_styles() -> StyleSheet1:
    styles = getSampleStyleSheet()
    for name, style in styles.byName.items():
        style.fontName = get_pdf_font_name(bold=name == "Title" or name.startswith("Heading"))
    return styles


@dataclass(frozen=True)
class AuditPackInput:
    project_code: str
    project_name: str
    spec_version: int
    design_run_id: str
    change_history: list[dict[str, Any]] = field(default_factory=list)
    signoff_log: list[dict[str, Any]] = field(default_factory=list)
    validation_summary: dict[str, int] = field(default_factory=dict)
    export_list: list[dict[str, Any]] = field(default_factory=list)


class AuditPackPDFGenerator:
    def document_code(self) -> str:
        return "AUDIT-PACK"

    def document_name(self) -> str:
        return "Audit Pack"

    def file_format(self) -> str:
        return "pdf"

    def generate(self, input_data: AuditPackInput) -> bytes:
        buffer = io.BytesIO()
        document = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            topMargin=36,
            bottomMargin=36,
            leftMargin=36,
            rightMargin=36,
        )
        styles = _review_styles()
        story: list[Any] = [
            Paragraph("SCAFFOLD Audit Pack", styles["Title"]),
            Paragraph(input_data.project_name, styles["Heading2"]),
            Paragraph(
                (
                    f"Project code: {input_data.project_code} | "
                    f"Spec v{input_data.spec_version} | "
                    f"Run {input_data.design_run_id}"
                ),
                styles["Normal"],
            ),
            Paragraph(
                f"{render_source_date_label()} {render_source_time().isoformat()}",
                styles["Normal"],
            ),
            Spacer(1, 16),
        ]

        story.extend(self._section_table("Change History", input_data.change_history))
        story.extend(self._section_table("Sign-off Log", input_data.signoff_log))
        story.extend(self._summary_table("Validation Summary", input_data.validation_summary))
        story.extend(self._section_table("Export List", input_data.export_list))

        document.build(story, onFirstPage=_notice, onLaterPages=_notice)
        return finalize_archival_pdf(buffer.getvalue())

    def _section_table(self, title: str, rows: list[dict[str, Any]]) -> list[Any]:
        styles = _review_styles()
        story: list[Any] = [Paragraph(title, styles["Heading2"])]
        if not rows:
            story.extend([Paragraph("No records.", styles["Normal"]), Spacer(1, 10)])
            return story

        keys = list(rows[0].keys())[:4]
        data = [keys]
        for row in rows[:40]:
            data.append([str(row.get(key, ""))[:90] for key in keys])
        story.append(self._table(data))
        story.append(Spacer(1, 10))
        return story

    def _summary_table(self, title: str, values: dict[str, int]) -> list[Any]:
        styles = _review_styles()
        story: list[Any] = [Paragraph(title, styles["Heading2"])]
        if not values:
            story.extend([Paragraph("No validation summary.", styles["Normal"]), Spacer(1, 10)])
            return story
        data = [["Result", "Count"], *[[key, str(value)] for key, value in sorted(values.items())]]
        story.append(self._table(data))
        story.append(Spacer(1, 10))
        return story

    def _table(self, data: list[list[str]]) -> Table:
        table = Table(data, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#111827")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#F8FAFC")),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
                    ("FONTNAME", (0, 0), (-1, -1), get_pdf_font_name()),
                    ("FONTNAME", (0, 0), (-1, 0), get_pdf_font_name(bold=True)),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        return table


class SimpleReviewPDFGenerator:
    def generate(
        self,
        *,
        title: str,
        project_name: str,
        rows: list[dict[str, Any]],
    ) -> bytes:
        buffer = io.BytesIO()
        document = SimpleDocTemplate(buffer, pagesize=A4)
        styles = _review_styles()
        story: list[Any] = [
            Paragraph(title, styles["Title"]),
            Paragraph(project_name, styles["Heading2"]),
            Paragraph(
                f"{render_source_date_label()} {render_source_time().isoformat()}",
                styles["Normal"],
            ),
            Spacer(1, 16),
        ]
        story.extend(AuditPackPDFGenerator()._section_table(title, rows))
        document.build(story, onFirstPage=_notice, onLaterPages=_notice)
        return finalize_archival_pdf(buffer.getvalue())
