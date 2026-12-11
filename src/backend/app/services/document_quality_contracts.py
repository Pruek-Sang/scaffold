"""Phase 27 document-quality contracts.

This module is the shared registry for document-quality expectations. It does
not generate documents and it does not certify document correctness by itself.
It gives generators, export metadata, tests, and live gates one contract surface
so the same document set cannot drift across backend, frontend, and QA.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal

DocumentFormat = Literal["pdf", "xlsx", "dxf", "lsp", "ifc"]
DocumentStatus = Literal["current_house_deliverable", "advanced_supported"]


PHASE27_CURRENT_DOCUMENT_CODES: tuple[str, ...] = (
    "OWNER-SUMMARY",
    "FLR-PLAN-PDF",
    "FLR-PLAN-DXF",
    "BOQ-ARCH",
    "BOQ-ELEC",
    "BOQ-SAN",
    "BOQ-CONC",
    "BOQ-DW",
    "LOAD-SCHEDULE",
    "FIXTURE-SCHEDULE",
    "REBAR-SCHEDULE",
    "STR-CALC",
    "PUMP-CALC",
    "SLD",
    "PIPE-LAYOUT",
    "AUTOLISP",
)

ADVANCED_SUPPORTED_DOCUMENT_CODES: tuple[str, ...] = (
    "A2",
    "A3",
    "A4",
    "A6",
    "A7",
    "C3",
    "C4",
    "E3",
    "E4",
    "X2",
    "X3",
)


@dataclass(frozen=True)
class DocumentQualityContract:
    """Deterministic quality contract for one export document."""

    code: str
    title: str
    file_format: DocumentFormat
    audience: str
    category: str
    discipline: str
    status: DocumentStatus
    source_ledgers: tuple[str, ...]
    required_layout_fields: tuple[str, ...]
    required_content_fields: tuple[str, ...]
    related_documents: tuple[str, ...]
    oracle: str
    live_proof_required: bool
    references: tuple[str, ...] = field(default_factory=tuple)
    fail_if: tuple[str, ...] = field(default_factory=tuple)

    def to_payload(self) -> dict[str, object]:
        """Return a JSON-serializable payload for GeneratorInput/export metadata."""
        return asdict(self)


def _contract(
    *,
    code: str,
    title: str,
    file_format: DocumentFormat,
    audience: str,
    category: str,
    discipline: str,
    source_ledgers: tuple[str, ...],
    required_layout_fields: tuple[str, ...],
    required_content_fields: tuple[str, ...],
    related_documents: tuple[str, ...],
    oracle: str,
    references: tuple[str, ...],
    fail_if: tuple[str, ...],
    status: DocumentStatus = "current_house_deliverable",
    live_proof_required: bool = True,
) -> DocumentQualityContract:
    return DocumentQualityContract(
        code=code,
        title=title,
        file_format=file_format,
        audience=audience,
        category=category,
        discipline=discipline,
        status=status,
        source_ledgers=source_ledgers,
        required_layout_fields=required_layout_fields,
        required_content_fields=required_content_fields,
        related_documents=related_documents,
        oracle=oracle,
        live_proof_required=live_proof_required,
        references=references,
        fail_if=fail_if,
    )


_COMMON_LINEAGE_FIELDS = ("project_id", "spec_id", "design_run_id", "doc_code")
_PDF_SHEET_FIELDS = ("title_block", "doc_code", "revision", "scale_or_sheet_metadata")
_BOQ_FIELDS = ("item_code_or_description", "unit", "quantity", "unit_price_status", "amount", "source_trace")


DOCUMENT_QUALITY_CONTRACTS: dict[str, DocumentQualityContract] = {
    "OWNER-SUMMARY": _contract(
        code="OWNER-SUMMARY",
        title="Owner Summary",
        file_format="pdf",
        audience="owner",
        category="Owner Pack",
        discipline="summary",
        source_ledgers=("architecture", "boq", "manifest"),
        required_layout_fields=("executive_summary_table", "status_overview", "budget_updates", "issues", "risks", "change_orders", "notes"),
        required_content_fields=_COMMON_LINEAGE_FIELDS + ("project_name", "project_code", "program_summary", "budget_summary"),
        related_documents=("BOQ-ARCH", "BOQ-ELEC", "BOQ-SAN", "BOQ-CONC", "BOQ-DW"),
        oracle="owner_summary_report_oracle",
        references=("obsidian_report.executive_summary", "27-DOCUMENT-OUTPUT-CONTRACT.md"),
        fail_if=("raw_unexplained_calc_dump", "missing_owner_report_sections", "missing_lineage"),
    ),
    "FLR-PLAN-PDF": _contract(
        code="FLR-PLAN-PDF",
        title="Floor Plan PDF",
        file_format="pdf",
        audience="engineer",
        category="CAD Set",
        discipline="architecture",
        source_ledgers=("architecture", "manifest"),
        required_layout_fields=_PDF_SHEET_FIELDS + ("north_arrow", "scale_bar", "room_labels", "dimension_labels"),
        required_content_fields=_COMMON_LINEAGE_FIELDS + ("floor_count", "room_names", "room_areas", "floor_labels"),
        related_documents=("FLR-PLAN-DXF", "BOQ-ARCH", "BOQ-DW"),
        oracle="floor_plan_pdf_readability_oracle",
        references=("google_drive.construction_pdf", "obsidian_report.floor_plan_pdf", "SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md"),
        fail_if=("tiny_room_labels", "floating_title_block_text", "missing_scale_or_north", "geometry_drift_from_dxf"),
    ),
    "FLR-PLAN-DXF": _contract(
        code="FLR-PLAN-DXF",
        title="Floor Plan DXF",
        file_format="dxf",
        audience="contractor",
        category="CAD Set",
        discipline="architecture",
        source_ledgers=("architecture", "manifest"),
        required_layout_fields=("modelspace", "units_mm", "layers", "entities", "source_ids"),
        required_content_fields=_COMMON_LINEAGE_FIELDS + ("floor_files_or_single_dxf", "layer_summary", "room_ids"),
        related_documents=("FLR-PLAN-PDF", "BOQ-ARCH", "AUTOLISP"),
        oracle="dxf_cad_quality_oracle",
        references=("SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md", "SCAFFOLD_CAD_QUALITY_GATE.md"),
        fail_if=("parser_only_entity_dump", "missing_units_or_layers", "missing_source_ids"),
    ),
    "BOQ-ARCH": _contract(
        code="BOQ-ARCH",
        title="Architecture BOQ",
        file_format="xlsx",
        audience="engineer",
        category="BOQ",
        discipline="architecture",
        source_ledgers=("architecture", "boq", "manifest"),
        required_layout_fields=("summary_sheet", "discipline_sheet", "metadata_sheet", "unit_price_status_column"),
        required_content_fields=_COMMON_LINEAGE_FIELDS + _BOQ_FIELDS + ("floor_or_room_breakdown",),
        related_documents=("FLR-PLAN-PDF", "FLR-PLAN-DXF", "OWNER-SUMMARY"),
        oracle="boq_arch_source_trace_oracle",
        references=("google_drive.BOQ.House_1.xls", "google_drive.Blank_Form_BOQ.House_1.xls"),
        fail_if=("generic_shallow_rows", "unexplained_zero_price", "missing_floor_room_trace"),
    ),
    "BOQ-ELEC": _contract(
        code="BOQ-ELEC",
        title="Electrical BOQ",
        file_format="xlsx",
        audience="engineer",
        category="BOQ",
        discipline="electrical",
        source_ledgers=("electrical", "boq", "manifest"),
        required_layout_fields=("summary_sheet", "electrical_items_sheet", "metadata_sheet", "unit_price_status_column"),
        required_content_fields=_COMMON_LINEAGE_FIELDS + _BOQ_FIELDS + ("circuit_id", "material_type"),
        related_documents=("SLD", "LOAD-SCHEDULE"),
        oracle="boq_elec_circuit_material_oracle",
        references=("google_drive.BOQ.House_1.xls", "electrical_chunked_output.json"),
        fail_if=("missing_circuit_materials", "wrong_discipline_rows", "unexplained_zero_price"),
    ),
    "BOQ-SAN": _contract(
        code="BOQ-SAN",
        title="Sanitary BOQ",
        file_format="xlsx",
        audience="engineer",
        category="BOQ",
        discipline="sanitary",
        source_ledgers=("sanitary", "boq", "manifest"),
        required_layout_fields=("summary_sheet", "sanitary_items_sheet", "metadata_sheet", "unit_price_status_column"),
        required_content_fields=_COMMON_LINEAGE_FIELDS + _BOQ_FIELDS + ("fixture_or_pipe_id",),
        related_documents=("PIPE-LAYOUT", "FIXTURE-SCHEDULE", "PUMP-CALC"),
        oracle="boq_sanitary_source_trace_oracle",
        references=("google_drive.BOQ.House_1.xls", "google_drive.sanitary_pdf"),
        fail_if=("electrical_or_solar_leakage", "missing_fixture_trace", "unexplained_zero_price"),
    ),
    "BOQ-CONC": _contract(
        code="BOQ-CONC",
        title="Concrete BOQ",
        file_format="xlsx",
        audience="engineer",
        category="BOQ",
        discipline="structural",
        source_ledgers=("structural", "boq", "manifest"),
        required_layout_fields=("summary_sheet", "concrete_rebar_sheet", "metadata_sheet", "unit_price_status_column"),
        required_content_fields=_COMMON_LINEAGE_FIELDS + _BOQ_FIELDS + ("member_or_bar_id",),
        related_documents=("STR-CALC", "REBAR-SCHEDULE"),
        oracle="boq_concrete_structural_trace_oracle",
        references=("google_drive.BOQ.House_1.xls", "google_drive.structural_calc_pdf"),
        fail_if=("quantity_drift", "missing_member_or_bar_trace", "unexplained_zero_price"),
    ),
    "BOQ-DW": _contract(
        code="BOQ-DW",
        title="Door/Window BOQ",
        file_format="xlsx",
        audience="contractor",
        category="BOQ",
        discipline="architecture",
        source_ledgers=("architecture", "boq", "manifest"),
        required_layout_fields=("summary_sheet", "door_window_sheet", "metadata_sheet", "unit_price_status_column"),
        required_content_fields=_COMMON_LINEAGE_FIELDS + _BOQ_FIELDS + ("opening_id", "floor_or_room"),
        related_documents=("FLR-PLAN-PDF", "FLR-PLAN-DXF"),
        oracle="boq_door_window_opening_oracle",
        references=("google_drive.BOQ.House_1.xls", "27-DOCUMENT-OUTPUT-CONTRACT.md"),
        fail_if=("implausible_opening_counts", "missing_floor_plan_reconciliation", "unexplained_zero_price"),
    ),
    "LOAD-SCHEDULE": _contract(
        code="LOAD-SCHEDULE",
        title="Load Schedule",
        file_format="xlsx",
        audience="engineer",
        category="Electrical",
        discipline="electrical",
        source_ledgers=("electrical", "manifest"),
        required_layout_fields=("panel_header", "circuit_rows", "phase_columns_or_single_phase_totals", "metadata_sheet"),
        required_content_fields=_COMMON_LINEAGE_FIELDS + ("panel_id", "circuit_id", "breaker", "wire", "conduit", "connected_load", "demand_load"),
        related_documents=("SLD", "BOQ-ELEC"),
        oracle="load_schedule_formula_oracle",
        references=("electrical_chunked_output.json", "user_reference.load_schedule_1p_3p"),
        fail_if=("one_row_placeholder", "missing_breaker_wire_load", "bad_totals", "missing_abc_for_three_phase"),
    ),
    "FIXTURE-SCHEDULE": _contract(
        code="FIXTURE-SCHEDULE",
        title="Fixture Schedule",
        file_format="xlsx",
        audience="engineer",
        category="Sanitary",
        discipline="sanitary",
        source_ledgers=("sanitary", "manifest"),
        required_layout_fields=("fixture_sheet", "metadata_sheet", "unit_columns"),
        required_content_fields=_COMMON_LINEAGE_FIELDS + ("fixture_id", "fixture_type", "room_id_or_name", "floor", "wsfu_or_dfu_status"),
        related_documents=("PIPE-LAYOUT", "PUMP-CALC", "BOQ-SAN"),
        oracle="fixture_schedule_pipe_reconciliation_oracle",
        references=("google_drive.sanitary_pdf", "27-DOCUMENT-OUTPUT-CONTRACT.md"),
        fail_if=("fixture_count_drift", "missing_room_association"),
    ),
    "REBAR-SCHEDULE": _contract(
        code="REBAR-SCHEDULE",
        title="Rebar Schedule",
        file_format="xlsx",
        audience="engineer",
        category="Civil",
        discipline="structural",
        source_ledgers=("structural", "manifest"),
        required_layout_fields=("bar_bending_sheet", "metadata_sheet", "dimension_columns"),
        required_content_fields=_COMMON_LINEAGE_FIELDS + ("bar_mark", "dia", "unit_qty", "total_qty", "length", "shape_code", "unit_weight", "actual_weight"),
        related_documents=("STR-CALC", "BOQ-CONC"),
        oracle="rebar_schedule_structural_trace_oracle",
        references=("user_reference.bar_bending_schedule", "google_drive.structural_calc_pdf"),
        fail_if=("missing_bar_mark", "missing_dia_qty_or_weight", "member_trace_drift"),
    ),
    "STR-CALC": _contract(
        code="STR-CALC",
        title="Structural Calculation",
        file_format="pdf",
        audience="engineer",
        category="Civil",
        discipline="structural",
        source_ledgers=("structural", "manifest"),
        required_layout_fields=_PDF_SHEET_FIELDS + ("calculation_sections",),
        required_content_fields=_COMMON_LINEAGE_FIELDS + ("load_assumptions", "member_or_foundation_basis", "units"),
        related_documents=("REBAR-SCHEDULE", "BOQ-CONC"),
        oracle="structural_calc_basis_oracle",
        references=("google_drive.structural_calc_pdf", "chunked_context_output.json"),
        fail_if=("unsupported_construction_grade_claim", "missing_units_or_assumptions"),
    ),
    "PUMP-CALC": _contract(
        code="PUMP-CALC",
        title="Pump Calculation",
        file_format="pdf",
        audience="engineer",
        category="Sanitary",
        discipline="sanitary",
        source_ledgers=("sanitary", "manifest"),
        required_layout_fields=_PDF_SHEET_FIELDS + ("demand_summary", "sizing_table"),
        required_content_fields=_COMMON_LINEAGE_FIELDS + ("fixture_count", "demand", "tank_volume", "reserve", "pump_sizing", "units"),
        related_documents=("PIPE-LAYOUT", "FIXTURE-SCHEDULE", "BOQ-SAN"),
        oracle="pump_calc_sanitary_demand_oracle",
        references=("electrical_chunked_output.json", "google_drive.sanitary_pdf"),
        fail_if=("missing_demand_tank_or_pump_basis", "fixture_count_drift"),
    ),
    "SLD": _contract(
        code="SLD",
        title="Electrical SLD",
        file_format="pdf",
        audience="engineer",
        category="Electrical",
        discipline="electrical",
        source_ledgers=("electrical", "manifest"),
        required_layout_fields=_PDF_SHEET_FIELDS + ("single_line_topology", "symbol_legend"),
        required_content_fields=_COMMON_LINEAGE_FIELDS + ("utility", "meter", "main_breaker", "panel", "branch_circuits", "breaker_wire_grounding_labels"),
        related_documents=("LOAD-SCHEDULE", "BOQ-ELEC"),
        oracle="sld_topology_oracle",
        references=("user_reference.sld", "google_drive.electrical_pdf", "electrical_chunked_output.json"),
        fail_if=("prose_or_table_only_sld", "missing_topology", "circuit_drift_from_load_schedule"),
    ),
    "PIPE-LAYOUT": _contract(
        code="PIPE-LAYOUT",
        title="Sanitary Pipe Layout",
        file_format="pdf",
        audience="contractor",
        category="Sanitary",
        discipline="sanitary",
        source_ledgers=("sanitary", "manifest"),
        required_layout_fields=_PDF_SHEET_FIELDS + ("whole_house_routing", "fixture_detail_when_needed", "pipe_labels"),
        required_content_fields=_COMMON_LINEAGE_FIELDS + ("fixture_ids", "supply_or_drain_or_vent", "diameter", "slope_status", "riser_or_stack", "cleanout_status"),
        related_documents=("FIXTURE-SCHEDULE", "PUMP-CALC", "BOQ-SAN"),
        oracle="pipe_route_oracle",
        references=("user_reference.sanitary_layout", "google_drive.sanitary_pdf"),
        fail_if=("unreadable_schematic", "missing_pipe_semantics", "fixture_drift"),
    ),
    "AUTOLISP": _contract(
        code="AUTOLISP",
        title="AutoLISP Script",
        file_format="lsp",
        audience="contractor",
        category="Automation",
        discipline="architecture",
        source_ledgers=("architecture", "manifest"),
        required_layout_fields=("audit_header", "command_definitions", "canonical_layers", "source_ids"),
        required_content_fields=_COMMON_LINEAGE_FIELDS + ("helper_commands", "layer_setup", "room_or_dimension_ids"),
        related_documents=("FLR-PLAN-DXF", "FLR-PLAN-PDF"),
        oracle="autolisp_helper_contract_oracle",
        references=("SCAFFOLD_CAD_QUALITY_GATE.md", "27-DOCUMENT-OUTPUT-CONTRACT.md"),
        fail_if=("treated_as_dwg_or_one_house_file", "hardcoded_stale_rooms", "missing_audit_header"),
    ),
}


def _advanced(
    code: str,
    title: str,
    file_format: DocumentFormat,
    discipline: str,
    related_documents: tuple[str, ...],
) -> DocumentQualityContract:
    return _contract(
        code=code,
        title=title,
        file_format=file_format,
        audience="engineer",
        category="Advanced",
        discipline=discipline,
        source_ledgers=(discipline, "manifest") if discipline != "validation" else ("manifest",),
        required_layout_fields=("document_header", "doc_code", "lineage"),
        required_content_fields=_COMMON_LINEAGE_FIELDS + ("source_status",),
        related_documents=related_documents,
        oracle=f"{code.lower().replace('-', '_')}_advanced_oracle",
        references=("27-DOCUMENT-OUTPUT-CONTRACT.md",),
        fail_if=("missing_source_status", "parser_only_pass"),
        status="advanced_supported",
        live_proof_required=True,
    )


DOCUMENT_QUALITY_CONTRACTS.update(
    {
        "A2": _advanced("A2", "Elevations", "pdf", "architecture", ("FLR-PLAN-PDF",)),
        "A3": _advanced(
            "A3",
            "Door Schedule",
            "xlsx",
            "architecture",
            ("FLR-PLAN-DXF", "FLR-PLAN-PDF", "BOQ-DW"),
        ),
        "A4": _advanced(
            "A4",
            "Window Schedule",
            "xlsx",
            "architecture",
            ("FLR-PLAN-DXF", "FLR-PLAN-PDF", "BOQ-DW"),
        ),
        "A6": _advanced("A6", "Building Sections", "pdf", "architecture", ("FLR-PLAN-PDF",)),
        "A7": _advanced("A7", "Roof Plan", "pdf", "architecture", ("FLR-PLAN-PDF",)),
        "C3": _advanced("C3", "Load Combinations", "pdf", "structural", ("STR-CALC",)),
        "C4": _advanced("C4", "Foundation Plan", "pdf", "structural", ("STR-CALC", "BOQ-CONC")),
        "E3": _advanced("E3", "Lighting RCP", "pdf", "electrical", ("SLD", "LOAD-SCHEDULE")),
        "E4": _advanced("E4", "Receptacle Plan", "pdf", "electrical", ("SLD", "LOAD-SCHEDULE")),
        "X2": _advanced("X2", "Validation Report", "pdf", "validation", PHASE27_CURRENT_DOCUMENT_CODES),
        "X3": _advanced("X3", "Site Plan", "pdf", "architecture", ("FLR-PLAN-PDF",)),
        "BIM-MODEL": _contract(
            code="BIM-MODEL", title="3D BIM Model (IFC4)", file_format="ifc",
            audience="owner", category="BIM", discipline="architecture",
            source_ledgers=("architecture", "structural", "manifest"),
            required_layout_fields=(),
            required_content_fields=("ifc_project", "building_storeys", "element_geometry"),
            related_documents=("FLR-PLAN-PDF", "FLR-PLAN-DXF", "A-12"),
            oracle="ifc_geometry_and_lineage",
            references=("LIVE_ACCEPTANCE_TEST_PROTOCOL.md",),
            fail_if=("invalid_ifc4", "missing_lineage", "source_geometry_mismatch"),
            status="advanced_supported",
        ),
        "A-00": _advanced("A-00", "3D Project Cover & Drawing Index", "pdf", "architecture", ("FLR-PLAN-PDF",)),
        "A-11": _advanced("A-11", "Door & Window Graphic Schedule", "pdf", "architecture", ("FLR-PLAN-PDF", "BOQ-DW")),
        "A-12": _advanced("A-12", "3D Cutaway Plans & Stair Diagram", "pdf", "architecture", ("FLR-PLAN-PDF",)),
        "A-24": _advanced("A-24", "Standard Stiffener Column & Lintel Detail", "pdf", "architecture", ("FLR-PLAN-PDF",)),
    }
)


def current_house_document_codes() -> tuple[str, ...]:
    """Return the Phase 27 canonical one-house deliverable set."""
    return PHASE27_CURRENT_DOCUMENT_CODES


def list_document_quality_contracts(
    *,
    status: DocumentStatus | None = None,
) -> list[DocumentQualityContract]:
    """Return contracts in deterministic registry order."""
    contracts = [DOCUMENT_QUALITY_CONTRACTS[code] for code in DOCUMENT_QUALITY_CONTRACTS]
    if status is None:
        return contracts
    return [contract for contract in contracts if contract.status == status]


def get_document_quality_contract(doc_code: str) -> DocumentQualityContract:
    """Return a contract or fail closed for unknown document codes."""
    try:
        return DOCUMENT_QUALITY_CONTRACTS[doc_code]
    except KeyError as exc:
        known = ", ".join(sorted(DOCUMENT_QUALITY_CONTRACTS))
        raise KeyError(f"Unknown document quality contract '{doc_code}'. Known: {known}") from exc


def document_quality_contract_payloads() -> dict[str, dict[str, object]]:
    """Return all contract payloads keyed by document code."""
    return {
        code: contract.to_payload()
        for code, contract in DOCUMENT_QUALITY_CONTRACTS.items()
    }


def contract_payload_for_document(doc_code: str) -> dict[str, object]:
    """Return one contract payload for GeneratorInput/export metadata."""
    return get_document_quality_contract(doc_code).to_payload()


def validate_runtime_generator_registry(runtime_codes: set[str]) -> None:
    """Fail closed when runtime generators and quality contracts drift."""
    contract_codes = set(DOCUMENT_QUALITY_CONTRACTS)
    missing_contracts = sorted(runtime_codes - contract_codes)
    if missing_contracts:
        raise AssertionError(
            "Runtime generators missing DocumentQualityContract entries: "
            + ", ".join(missing_contracts)
        )

    missing_runtime_current = sorted(set(PHASE27_CURRENT_DOCUMENT_CODES) - runtime_codes)
    if missing_runtime_current:
        raise AssertionError(
            "Phase 27 current documents missing runtime generators: "
            + ", ".join(missing_runtime_current)
        )


def source_ledgers_by_document() -> dict[str, tuple[str, ...]]:
    """Return the ledger dependency map used by cross-document oracles."""
    return {
        code: contract.source_ledgers
        for code, contract in DOCUMENT_QUALITY_CONTRACTS.items()
    }
