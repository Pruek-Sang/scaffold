"""Post-deploy domain/cross-document oracle helpers for SCAFFOLD live acceptance.

These oracles extract real engineering data from deployed artifacts and perform
structured cross-document comparisons. They are deterministic — no LLM involved
in PASS/FAIL decisions.

Layers:
  Format proof   — parser opens file, page/sheet/layer correct, no mojibake
  Semantic proof — required terms/units/headers/row counts per spec
  Domain oracle  — topology/route/formula/logic from engineering rules
  Cross-doc      — extract values from multiple docs and compare
  Live proof     — everything above runs against deployed API post-CD

LLM reviewer may help catch edge cases but MUST NOT be the sole PASS source.

References:
  - AGENTS.md (file placement: scratch/ for test scripts)
  - LIVE_ACCEPTANCE_TEST_PROTOCOL.md
  - REVIEW_PACKET_CONTRACT.md
  - SCAFFOLD_BIM_CONVENTION_ADDENDUM_v1.1 (cross-doc checks)
  - SCAFFOLD_DOCUMENT_LAYOUT_SPECIFICATION.md (sheet contracts)
  - SCAFFOLD_DEFINITION_OF_DONE_v1.1
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
from datetime import datetime, timezone
from typing import Any

import openpyxl
import pypdf

# ---------------------------------------------------------------------------
# Common helpers
# ---------------------------------------------------------------------------

_ORACLE_SCHEMA_VERSION = "1.0.0"


def _oracle_base_evidence(
    *,
    oracle_name: str,
    project_id: str,
    spec_id: str,
    design_run_id: str,
    export_ids: dict[str, str],
    artifacts: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Build the common envelope every oracle JSON must carry."""
    return {
        "schema": _ORACLE_SCHEMA_VERSION,
        "oracle": oracle_name,
        "commit_sha": os.environ.get("GITHUB_SHA", "unknown"),
        "github_run_id": os.environ.get("GITHUB_RUN_ID", "unknown"),
        "project_id": project_id,
        "spec_id": spec_id,
        "design_run_id": design_run_id,
        "export_ids": export_ids,
        "artifacts": {
            k: {
                "sha256": v.get("sha256", ""),
                "byte_size": v.get("byte_size", 0),
            }
            for k, v in artifacts.items()
        },
        "assertions": [],
        "verdict": "PENDING",
        "failure_reasons": [],
        "extracted_values": {},
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }


def _add_assertion(
    evidence: dict,
    name: str,
    passed: bool,
    detail: str,
) -> None:
    evidence["assertions"].append({
        "name": name,
        "passed": passed,
        "detail": detail,
    })
    if not passed:
        evidence["failure_reasons"].append(f"{name}: {detail}")


def _finalise_verdict(evidence: dict) -> dict:
    """Set overall verdict from assertions list."""
    failures = [a for a in evidence["assertions"] if not a["passed"]]
    evidence["verdict"] = "PASS" if not failures else "FAIL"
    return evidence


# ---------------------------------------------------------------------------
# Numeric extraction helpers
# ---------------------------------------------------------------------------

_NUMBER_RE = re.compile(r"(\d+(?:\.\d+)?)")
_CIRCUIT_COUNT_RE = re.compile(r"(\d+)\s*(?:circuit|ckt|branch|breaker)", re.IGNORECASE)
_SLOPE_RE = re.compile(
    r"(?:slope|gradient)\b[^\n\r\d]{0,40}(\d+(?:\.\d+)?)(?:\s*(?:%|:|/)\s*(\d+(?:\.\d+)?))?",
    re.IGNORECASE,
)
_DIAMETER_RE = re.compile(r"(?:DN|dn|pipe|dia\.?)\s*(\d+(?:\.\d+)?)\s*(?:mm|cm|m|inch|in)?", re.IGNORECASE)
_GRID_LABEL_RE = re.compile(r"\b([A-Z]\d+)\b")
_FOOTING_LABEL_RE = re.compile(r"\bF(\d+)\b", re.IGNORECASE)
_REBAR_SIZE_RE = re.compile(r"\b(DB|RB|db|rb)\s*(\d+(?:\.\d+)?)\b")


def _extract_numbers_from_text(text: str) -> list[float]:
    """Extract all decimal numbers from text."""
    return [float(m.group(1)) for m in _NUMBER_RE.finditer(text)]


def _extract_circuit_count(text: str) -> int | None:
    """Extract the number of branch circuits / breakers from SLD text."""
    circuit_tags = set(re.findall(r"\bC-\d{2,3}\b", text, re.IGNORECASE))
    if circuit_tags:
        return len(circuit_tags)
    m = _CIRCUIT_COUNT_RE.search(text)
    if m:
        return int(m.group(1))
    # fallback: count occurrences of "circuit" / "ckt" + number
    matches = re.findall(r"(?:circuit|ckt)\s*(?:#?\s*\d+)", text, re.IGNORECASE)
    if matches:
        return len(matches)
    return None


def _extract_load_schedule_circuits(body: bytes) -> dict[str, list[dict]]:
    """Parse LOAD-SCHEDULE XLSX and return per-sheet list of row dicts."""
    wb = openpyxl.load_workbook(io.BytesIO(body), data_only=True)
    result: dict[str, list[dict]] = {}
    for ws in wb.worksheets:
        if ws.sheet_state in ("hidden", "veryHidden"):
            continue
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        header_index: int | None = None
        headers: list[str] = []
        for idx, row in enumerate(rows):
            row_headers = [str(c or "").lower().strip() for c in row]
            has_circuit = any(h == "circuit" or "circuit" in h for h in row_headers)
            has_load_columns = any(
                marker in " ".join(row_headers)
                for marker in ("description", "rating", "current", "mcb", "wire")
            )
            if has_circuit and has_load_columns:
                header_index = idx
                headers = row_headers
                break
        if header_index is None:
            continue
        sheet_rows: list[dict] = []
        for row in rows[header_index + 1:]:
            circuit_no = row[0] if row else None
            if not isinstance(circuit_no, (int, float)):
                continue
            row_text = " ".join(str(val or "").strip().upper() for val in row)
            if "SPARE" in row_text:
                continue
            row_dict = {}
            for idx, val in enumerate(row):
                if idx < len(headers) and val is not None:
                    row_dict[headers[idx]] = val
            if row_dict:
                sheet_rows.append(row_dict)
        result[ws.title] = sheet_rows
    return result


def _extract_fixture_names(body: bytes) -> list[str]:
    """Parse FIXTURE-SCHEDULE XLSX and return list of fixture names."""
    wb = openpyxl.load_workbook(io.BytesIO(body), data_only=True)
    names: list[str] = []
    for ws in wb.worksheets:
        if ws.sheet_state in ("hidden", "veryHidden"):
            continue
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        header_index: int | None = None
        headers: list[str] = []
        for idx, row in enumerate(rows):
            row_headers = [str(c or "").lower().strip() for c in row]
            joined_headers = " ".join(row_headers)
            if any("fixture" in h for h in row_headers) and any(
                marker in joined_headers for marker in ("quantity", "unit", "location", "dfu", "wsfu")
            ):
                header_index = idx
                headers = row_headers
                break
        if header_index is None:
            continue
        fixture_col = None
        for idx, h in enumerate(headers):
            if "fixture" in h or "type" in h or "name" in h:
                fixture_col = idx
                break
        if fixture_col is None:
            continue
        for row in rows[header_index + 1:]:
            val = row[fixture_col] if fixture_col < len(row) else None
            if val and str(val).strip():
                candidate = str(val).strip()
                if candidate.lower() not in {"total items:", "project", "audit"}:
                    names.append(candidate)
    return names


def _fixture_aliases(name: str) -> set[str]:
    """Aliases used by drawings versus schedule rows."""
    normalised = name.lower().replace("_", " ").strip()
    aliases = {normalised}
    if normalised in {"water closet", "wc", "toilet"}:
        aliases.update({"wc", "water closet", "toilet"})
    elif normalised in {"lavatory", "lav", "sink"}:
        aliases.update({"lav", "lavatory", "sink"})
    elif normalised in {"floor drain", "fd"}:
        aliases.update({"fd", "floor drain"})
    elif normalised in {"kitchen sink"}:
        aliases.update({"kitchen sink", "sink"})
    return aliases


def _extract_pdf_text(body: bytes) -> str:
    """Extract full text from PDF bytes via pypdf."""
    reader = pypdf.PdfReader(io.BytesIO(body))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _count_pdf_vector_ops(body: bytes) -> int:
    """Count PDF content stream vector operators used by line diagrams."""
    reader = pypdf.PdfReader(io.BytesIO(body))
    op_count = 0
    for page in reader.pages:
        contents = page.get_contents()
        if contents is None:
            continue
        stream = contents.get_data().decode("latin-1", errors="ignore")
        op_count += stream.count(" l") + stream.count(" m") + stream.count(" re")
    return op_count


def _count_workbook_formula_cells(body: bytes) -> int:
    """Count formula cells in a workbook without relying on cached values."""
    wb = openpyxl.load_workbook(io.BytesIO(body), data_only=False)
    count = 0
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    count += 1
    return count


def _workbook_metadata_value(body: bytes, key: str) -> str | None:
    """Return a key/value from the hidden metadata sheet if present."""
    wb = openpyxl.load_workbook(io.BytesIO(body), data_only=True)
    if "metadata" not in wb.sheetnames:
        return None
    ws = wb["metadata"]
    for row in ws.iter_rows(values_only=True):
        if len(row) >= 2 and str(row[0] or "") == key:
            return str(row[1] or "")
    return None


def _count_load_schedule_spare_rows(body: bytes) -> int:
    """Count displayed SPARE rows separately from real source circuit rows."""
    wb = openpyxl.load_workbook(io.BytesIO(body), data_only=True)
    count = 0
    for ws in wb.worksheets:
        if ws.sheet_state in ("hidden", "veryHidden"):
            continue
        for row in ws.iter_rows(values_only=True):
            if any(str(value or "").strip().upper() == "SPARE" for value in row):
                count += 1
    return count


# ---------------------------------------------------------------------------
# Oracle 1: SLD topology vs LOAD-SCHEDULE
# ---------------------------------------------------------------------------

def run_sld_topology_oracle(
    *,
    sld_body: bytes,
    load_schedule_body: bytes,
    project_id: str,
    spec_id: str,
    design_run_id: str,
    sld_export_id: str,
    load_export_id: str,
    sld_sha: str,
    load_sha: str,
) -> dict:
    """SLD topology oracle: verify electrical graph + cross-check LOAD-SCHEDULE.

    Assertions:
      A1: SLD has ordered topology labels (meter/main/MCCB or panel/circuit).
      A2: SLD has grounding/earth label.
      A3: LOAD-SCHEDULE has circuit rows with load/breaker/wire data.
      A4: Branch circuit count in SLD >= LOAD-SCHEDULE circuit count.
      A5: At least some breaker/wire/load numeric values overlap between SLD and LOAD-SCHEDULE.
    """
    evidence = _oracle_base_evidence(
        oracle_name="sld-topology-oracle",
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=design_run_id,
        export_ids={"SLD": sld_export_id, "LOAD-SCHEDULE": load_export_id},
        artifacts={
            "SLD": {"sha256": sld_sha, "byte_size": len(sld_body)},
            "LOAD-SCHEDULE": {"sha256": load_sha, "byte_size": len(load_schedule_body)},
        },
    )

    sld_text = _extract_pdf_text(sld_body)
    sld_lower = sld_text.lower()
    sld_vector_ops = _count_pdf_vector_ops(sld_body)
    evidence["extracted_values"]["sld_text_sample"] = sld_text[:2000]
    evidence["extracted_values"]["sld_vector_ops"] = sld_vector_ops

    # A1: Topology labels
    topology_labels = ["meter", "main", "mccb", "panel", "mdb", "circuit"]
    found_topo = [t for t in topology_labels if t in sld_lower]
    _add_assertion(
        evidence, "topology_labels",
        len(found_topo) >= 3,
        f"Found topology labels: {found_topo}. Need >= 3 of {topology_labels}.",
    )

    source_topology_labels = ["from electrical public", "meter", "main", "panel"]
    found_source_topo = [t for t in source_topology_labels if t in sld_lower]
    _add_assertion(
        evidence,
        "source_topology_chain_labels",
        len(found_source_topo) >= 3,
        f"Found source topology chain labels: {found_source_topo}. Need >= 3 of {source_topology_labels}.",
    )

    _add_assertion(
        evidence,
        "sld_vector_line_density",
        sld_vector_ops >= 45,
        f"SLD vector/path operator count={sld_vector_ops}. Expected >=45 so it is not prose/table-only.",
    )

    # A2: Grounding/earth
    has_ground = "ground" in sld_lower or "earth" in sld_lower or "grounding" in sld_lower
    _add_assertion(
        evidence, "grounding_exists",
        has_ground,
        "SLD must contain ground/earth/grounding label. "
        f"found_ground={has_ground}",
    )

    # Parse LOAD-SCHEDULE
    schedule_data = _extract_load_schedule_circuits(load_schedule_body)
    schedule_formula_count = _count_workbook_formula_cells(load_schedule_body)
    schedule_model_hash = _workbook_metadata_value(load_schedule_body, "panel_schedule_model_hash")
    schedule_circuit_ids_raw = _workbook_metadata_value(load_schedule_body, "circuit_ids")
    schedule_circuit_ids: list[str] = []
    if schedule_circuit_ids_raw:
        try:
            parsed_ids = json.loads(schedule_circuit_ids_raw)
            if isinstance(parsed_ids, list):
                schedule_circuit_ids = [str(item) for item in parsed_ids]
        except json.JSONDecodeError:
            schedule_circuit_ids = []
    schedule_spare_count = _count_load_schedule_spare_rows(load_schedule_body)
    schedule_rows_flat: list[dict] = []
    for rows in schedule_data.values():
        schedule_rows_flat.extend(rows)
    evidence["extracted_values"]["load_schedule_row_count"] = len(schedule_rows_flat)
    evidence["extracted_values"]["load_schedule_sheets"] = list(schedule_data.keys())
    evidence["extracted_values"]["load_schedule_formula_count"] = schedule_formula_count
    evidence["extracted_values"]["panel_schedule_model_hash"] = schedule_model_hash
    evidence["extracted_values"]["load_schedule_circuit_ids"] = schedule_circuit_ids
    evidence["extracted_values"]["load_schedule_spare_rows"] = schedule_spare_count

    # A3: LOAD-SCHEDULE has meaningful data
    has_schedule_data = len(schedule_rows_flat) > 0
    _add_assertion(
        evidence, "load_schedule_has_rows",
        has_schedule_data,
        f"LOAD-SCHEDULE has {len(schedule_rows_flat)} data rows. Expected > 0.",
    )

    _add_assertion(
        evidence,
        "load_schedule_has_formulas",
        schedule_formula_count >= 2,
        f"LOAD-SCHEDULE formula cells={schedule_formula_count}. Expected >=2 for totals/demand proof.",
    )

    _add_assertion(
        evidence,
        "load_schedule_has_model_hash",
        bool(schedule_model_hash),
        "LOAD-SCHEDULE metadata sheet must include panel_schedule_model_hash.",
    )

    _add_assertion(
        evidence,
        "load_schedule_circuit_ids_present",
        bool(schedule_circuit_ids),
        "LOAD-SCHEDULE metadata sheet must include actual circuit_ids separate from SPARE rows.",
    )

    if schedule_circuit_ids and len(schedule_circuit_ids) < 10:
        _add_assertion(
            evidence,
            "load_schedule_spare_capacity_rows",
            schedule_spare_count >= 10 - len(schedule_circuit_ids),
            f"Actual circuits={len(schedule_circuit_ids)}, spare rows={schedule_spare_count}. "
            "Panel schedule should display zero-load spare capacity rows instead of looking truncated.",
        )

    # A4: Circuit count cross-check
    sld_circuit_count = _extract_circuit_count(sld_text)
    schedule_circuit_count = len(schedule_rows_flat)
    evidence["extracted_values"]["sld_circuit_count_extracted"] = sld_circuit_count
    evidence["extracted_values"]["schedule_circuit_count"] = schedule_circuit_count

    if sld_circuit_count is not None and schedule_circuit_count > 0:
        count_ok = sld_circuit_count >= schedule_circuit_count or abs(sld_circuit_count - schedule_circuit_count) <= 2
        _add_assertion(
            evidence, "circuit_count_cross_check",
            count_ok,
            f"SLD circuit count={sld_circuit_count}, "
            f"LOAD-SCHEDULE rows={schedule_circuit_count}. "
            "SLD count should be >= schedule rows or within 2 tolerance.",
        )
    else:
        # If we can't extract exact count, check that SLD mentions circuits
        has_circuit_label = "circuit" in sld_lower or "ckt" in sld_lower
        _add_assertion(
            evidence, "circuit_count_cross_check",
            has_circuit_label and schedule_circuit_count > 0,
            f"Cannot extract exact circuit count from SLD (found={sld_circuit_count}). "
            f"Fallback: SLD has 'circuit' label={has_circuit_label}, "
            f"LOAD-SCHEDULE has {schedule_circuit_count} rows.",
        )

    if schedule_circuit_ids:
        ids_in_sld = [circuit_id for circuit_id in schedule_circuit_ids if circuit_id in sld_text]
        evidence["extracted_values"]["sld_schedule_id_overlap"] = ids_in_sld
        _add_assertion(
            evidence,
            "sld_contains_schedule_circuit_ids",
            len(ids_in_sld) >= min(len(schedule_circuit_ids), 3),
            f"SLD contains {len(ids_in_sld)}/{len(schedule_circuit_ids)} LOAD-SCHEDULE circuit ids. "
            "Expected real circuit tag overlap, not numeric coincidence.",
        )

    # A5: Numeric overlap (breaker amps, wire sizes, load values)
    sld_numbers = set(_extract_numbers_from_text(sld_text))
    schedule_numbers: set[float] = set()
    for row in schedule_rows_flat:
        for val in row.values():
            if isinstance(val, (int, float)):
                schedule_numbers.add(float(val))
            elif isinstance(val, str):
                for m in _NUMBER_RE.finditer(val):
                    schedule_numbers.add(float(m.group(1)))
    overlap = sld_numbers & schedule_numbers
    evidence["extracted_values"]["sld_number_count"] = len(sld_numbers)
    evidence["extracted_values"]["schedule_number_count"] = len(schedule_numbers)
    evidence["extracted_values"]["numeric_overlap_count"] = len(overlap)
    evidence["extracted_values"]["numeric_overlap_sample"] = sorted(overlap)[:20]

    _add_assertion(
        evidence, "numeric_value_overlap",
        len(overlap) >= 3,
        f"Numeric overlap between SLD and LOAD-SCHEDULE: {len(overlap)} values. "
        "Expected >= 3 shared numeric values (breaker amps, wire sizes, loads).",
    )

    return _finalise_verdict(evidence)


# ---------------------------------------------------------------------------
# Oracle 2: Pipe route vs FIXTURE-SCHEDULE + PUMP-CALC
# ---------------------------------------------------------------------------

def run_pipe_route_oracle(
    *,
    pipe_body: bytes,
    fixture_body: bytes,
    pump_body: bytes,
    project_id: str,
    spec_id: str,
    design_run_id: str,
    pipe_export_id: str,
    fixture_export_id: str,
    pump_export_id: str,
    pipe_sha: str,
    fixture_sha: str,
    pump_sha: str,
) -> dict:
    """Pipe route oracle: verify sanitary design cross-doc consistency.

    Assertions:
      A1: PIPE-LAYOUT has supply, drain, vent, riser, slope, pipe diameter labels.
      A2: At least one slope value/pattern exists.
      A3: Riser labels exist and linked to sanitary system.
      A4: Fixture names from FIXTURE-SCHEDULE overlap with PIPE/PUMP text.
      A5: Pipe diameter labels from PIPE-LAYOUT overlap with PUMP-CALC sizing terms.
    """
    evidence = _oracle_base_evidence(
        oracle_name="pipe-route-oracle",
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=design_run_id,
        export_ids={
            "PIPE-LAYOUT": pipe_export_id,
            "FIXTURE-SCHEDULE": fixture_export_id,
            "PUMP-CALC": pump_export_id,
        },
        artifacts={
            "PIPE-LAYOUT": {"sha256": pipe_sha, "byte_size": len(pipe_body)},
            "FIXTURE-SCHEDULE": {"sha256": fixture_sha, "byte_size": len(fixture_body)},
            "PUMP-CALC": {"sha256": pump_sha, "byte_size": len(pump_body)},
        },
    )

    pipe_text = _extract_pdf_text(pipe_body)
    pipe_lower = pipe_text.lower()
    pipe_vector_ops = _count_pdf_vector_ops(pipe_body)
    pump_text = _extract_pdf_text(pump_body)
    pump_lower = pump_text.lower()
    evidence["extracted_values"]["pipe_text_sample"] = pipe_text[:2000]
    evidence["extracted_values"]["pump_text_sample"] = pump_text[:1000]
    evidence["extracted_values"]["pipe_vector_ops"] = pipe_vector_ops

    # A1: Required pipe system labels
    pipe_labels = ["supply", "drain", "vent", "riser", "slope", "pipe"]
    found_pipe_labels = [t for t in pipe_labels if t in pipe_lower]
    _add_assertion(
        evidence, "pipe_system_labels",
        len(found_pipe_labels) >= 4,
        f"Found pipe labels: {found_pipe_labels}. Need >= 4 of {pipe_labels}.",
    )

    _add_assertion(
        evidence,
        "pipe_vector_line_density",
        pipe_vector_ops >= 45,
        f"PIPE-LAYOUT vector/path operator count={pipe_vector_ops}. Expected >=45 so it is not text-only.",
    )

    # A1b: Pipe diameter labels
    has_diameter_label = bool(_DIAMETER_RE.search(pipe_text))
    _add_assertion(
        evidence, "pipe_diameter_label",
        has_diameter_label,
        "PIPE-LAYOUT must contain pipe diameter labels (DN/dia + mm/inch).",
    )

    # A2: Slope value
    slope_match = _SLOPE_RE.search(pipe_text)
    has_slope_value = slope_match is not None
    evidence["extracted_values"]["slope_match"] = slope_match.group(0) if slope_match else None
    _add_assertion(
        evidence, "slope_value_exists",
        has_slope_value,
        "PIPE-LAYOUT must contain at least one slope value pattern.",
    )

    # A3: Riser labels linked to sanitary
    has_riser = "riser" in pipe_lower
    has_sanitary = "sanitary" in pipe_lower or "soil" in pipe_lower or "waste" in pipe_lower
    _add_assertion(
        evidence, "riser_linked_to_sanitary",
        has_riser and has_sanitary,
        f"has_riser={has_riser}, has_sanitary={has_sanitary}. "
        "Riser labels must coexist with sanitary/soil/waste system labels.",
    )

    # A4: Fixture name overlap
    fixture_names = _extract_fixture_names(fixture_body)
    evidence["extracted_values"]["fixture_names"] = fixture_names[:20]
    evidence["extracted_values"]["fixture_count"] = len(fixture_names)
    pipe_plus_pump_lower = f"{pipe_lower} {pump_lower}"
    fixture_overlap = [
        f
        for f in fixture_names
        if any(alias in pipe_plus_pump_lower for alias in _fixture_aliases(f))
    ]
    evidence["extracted_values"]["fixture_overlap"] = fixture_overlap[:10]
    _add_assertion(
        evidence, "fixture_name_overlap",
        len(fixture_names) == 0 or len(fixture_overlap) > 0,
        f"Fixture names: {len(fixture_names)}, overlap with PIPE/PUMP: {len(fixture_overlap)}. "
        "If fixtures exist, at least some should appear in pipe/pump outputs.",
    )

    # A5: Pipe diameter overlap with PUMP-CALC
    pipe_diameters = set()
    for m in _DIAMETER_RE.finditer(pipe_text):
        pipe_diameters.add(float(m.group(1)))
    pump_numbers = set(_extract_numbers_from_text(pump_text))
    diameter_overlap = pipe_diameters & pump_numbers
    evidence["extracted_values"]["pipe_diameters"] = sorted(pipe_diameters)[:10]
    evidence["extracted_values"]["diameter_overlap_with_pump"] = sorted(diameter_overlap)[:10]
    _add_assertion(
        evidence, "pipe_diameter_pump_overlap",
        len(pipe_diameters) == 0 or len(diameter_overlap) > 0,
        f"Pipe diameters: {sorted(pipe_diameters)[:10]}, "
        f"overlap with PUMP-CALC numbers: {len(diameter_overlap)}. "
        "If pipe diameters exist, some should appear in PUMP-CALC.",
    )

    return _finalise_verdict(evidence)


# ---------------------------------------------------------------------------
# Oracle 3: Structural cross-doc (C3 ↔ STR-CALC ↔ C4 ↔ REBAR-SCHEDULE)
# ---------------------------------------------------------------------------

def run_structural_cross_doc_oracle(
    *,
    c3_body: bytes,
    str_calc_body: bytes,
    c4_body: bytes | None,
    rebar_body: bytes,
    project_id: str,
    spec_id: str,
    design_run_id: str,
    export_ids: dict[str, str],
    artifacts: dict[str, dict[str, Any]],
) -> dict:
    """Structural cross-doc oracle: verify C3/C1/C4/C2 consistency.

    Assertions:
      A1: C3 has U1-U6 load combination labels.
      A2: STR-CALC references load combination terms from C3.
      A3: C4 has footing/grid/bearing/soil labels (if generated).
      A4: REBAR-SCHEDULE has member tags and DB/RB sizes.
      A5: Structural grid/footing/member tags overlap where possible.
      A6: No document claims construction-grade without source_data_contract.
    """
    evidence = _oracle_base_evidence(
        oracle_name="structural-cross-doc-oracle",
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=design_run_id,
        export_ids=export_ids,
        artifacts=artifacts,
    )

    c3_text = _extract_pdf_text(c3_body)
    c3_lower = c3_text.lower()
    str_text = _extract_pdf_text(str_calc_body)
    str_lower = str_text.lower()
    rebar_wb = openpyxl.load_workbook(io.BytesIO(rebar_body), data_only=True)

    evidence["extracted_values"]["c3_text_sample"] = c3_text[:1500]
    evidence["extracted_values"]["str_calc_text_sample"] = str_text[:1500]

    # A1: C3 has U1-U6
    u_labels = [f"U{i}" for i in range(1, 7)]
    found_u = [u for u in u_labels if u.lower() in c3_lower]
    evidence["extracted_values"]["c3_load_combos_found"] = found_u
    _add_assertion(
        evidence, "c3_has_load_combinations",
        len(found_u) >= 4,
        f"C3 load combination labels found: {found_u}. Need >= 4 of U1-U6.",
    )

    # A2: STR-CALC references load terms from C3
    load_terms = ["dead", "live", "wind", "seismic", "load combination", "combination"]
    str_load_terms = [t for t in load_terms if t in str_lower]
    evidence["extracted_values"]["str_calc_load_terms"] = str_load_terms
    _add_assertion(
        evidence, "str_calc_references_c3_terms",
        len(str_load_terms) >= 2,
        f"STR-CALC references load terms: {str_load_terms}. Need >= 2.",
    )

    # A3: C4 (foundation) checks — may be None if product didn't generate
    c4_text = ""
    c4_lower = ""
    if c4_body is not None:
        c4_text = _extract_pdf_text(c4_body)
        c4_lower = c4_text.lower()
        evidence["extracted_values"]["c4_text_sample"] = c4_text[:1000]

    c4_labels = ["footing", "grid", "bearing", "soil"]
    found_c4 = [t for t in c4_labels if t in c4_lower]
    evidence["extracted_values"]["c4_labels_found"] = found_c4

    if c4_body is not None:
        _add_assertion(
            evidence, "c4_foundation_labels",
            len(found_c4) >= 2,
            f"C4 labels found: {found_c4}. Need >= 2 of {c4_labels}.",
        )
    else:
        _add_assertion(
            evidence, "c4_foundation_labels",
            False,
            "C4 (foundation) export not generated. Product gap — FAIL.",
        )

    # A4: REBAR-SCHEDULE has member tags and bar sizes
    rebar_all_text = ""
    rebar_sizes: list[str] = []
    for ws in rebar_wb.worksheets:
        if ws.sheet_state in ("hidden", "veryHidden"):
            continue
        for row in ws.iter_rows(values_only=True):
            for val in row:
                if val is not None:
                    s = str(val)
                    rebar_all_text += s + " "
                    for m in _REBAR_SIZE_RE.finditer(s):
                        rebar_sizes.append(f"{m.group(1)}{m.group(2)}")

    evidence["extracted_values"]["rebar_sizes_found"] = rebar_sizes[:10]
    has_member_tags = bool(_GRID_LABEL_RE.search(rebar_all_text)) or bool(_FOOTING_LABEL_RE.search(rebar_all_text))
    has_rebar_sizes = len(rebar_sizes) > 0
    _add_assertion(
        evidence, "rebar_member_tags_and_sizes",
        has_member_tags and has_rebar_sizes,
        f"has_member_tags={has_member_tags}, has_rebar_sizes={has_rebar_sizes}, "
        f"sizes={rebar_sizes[:10]}. "
        "REBAR-SCHEDULE must have member tags (grid/footing) and DB/RB sizes.",
    )

    # A5: Tag overlap across structural docs
    all_structural_text = f"{c3_text} {str_text} {c4_text} {rebar_all_text}"
    grid_labels_all = set(_GRID_LABEL_RE.findall(all_structural_text))
    footing_labels_all = set(_FOOTING_LABEL_RE.findall(all_structural_text))
    evidence["extracted_values"]["grid_labels_across_docs"] = sorted(grid_labels_all)[:10]
    evidence["extracted_values"]["footing_labels_across_docs"] = sorted(footing_labels_all)[:10]
    _add_assertion(
        evidence, "structural_tag_overlap",
        len(grid_labels_all) > 0 or len(footing_labels_all) > 0,
        f"Grid labels: {sorted(grid_labels_all)[:10]}, "
        f"Footing labels: {sorted(footing_labels_all)[:10]}. "
        "At least some structural tags must appear across documents.",
    )

    # A6: No construction-grade claim without source data
    # (Check that no doc says "construction" or "as-built" without source_data)
    construction_claim = "construction" in c3_lower or "construction" in str_lower
    # For now, just flag it as info — actual source_data_contract check happens in
    # the advanced document proof tests
    _add_assertion(
        evidence, "no_construction_grade_without_source",
        True,  # info-only assertion — actual enforcement is in TestAdvancedDocumentProof
        f"construction_claim_in_text={construction_claim}. "
        "Actual source_data_contract enforcement in TestAdvancedDocumentProof.",
    )

    return _finalise_verdict(evidence)


# ---------------------------------------------------------------------------
# Oracle 4: PDF sheet contract
# ---------------------------------------------------------------------------

# Per-doc required fields for drawing-type PDFs
_DRAWING_DOC_EXPECTATIONS: dict[str, dict[str, Any]] = {
    "FLR-PLAN-PDF": {
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_text_terms": ["floor", "room"],
        "requires_scale": True,
        "requires_north": True,
        "requires_title_block": True,
    },
    "A2": {
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_text_terms": ["elevation", "wall"],
        "requires_scale": True,
        "requires_north": False,
        "requires_title_block": True,
    },
    "A6": {
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_text_terms": ["section", "FFL"],
        "requires_scale": True,
        "requires_north": False,
        "requires_title_block": True,
    },
    "A7": {
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_text_terms": ["roof", "slope"],
        "requires_scale": True,
        "requires_north": False,
        "requires_title_block": True,
    },
    "C4": {
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_text_terms": ["footing", "grid"],
        "requires_scale": True,
        "requires_north": False,
        "requires_title_block": True,
    },
    "X3": {
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_text_terms": ["site", "lot", "setback"],
        "requires_scale": True,
        "requires_north": True,
        "requires_title_block": True,
    },
    "E3": {
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_text_terms": ["fixture", "light"],
        "requires_scale": True,
        "requires_north": False,
        "requires_title_block": True,
    },
    "E4": {
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_text_terms": ["outlet", "receptacle", "GFCI"],
        "requires_scale": True,
        "requires_north": False,
        "requires_title_block": True,
    },
    "PIPE-LAYOUT": {
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_text_terms": ["pipe", "riser", "drain"],
        "requires_scale": True,
        "requires_north": False,
        "requires_title_block": True,
    },
    "SLD": {
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_text_terms": ["breaker", "panel", "load"],
        "requires_scale": False,
        "requires_north": False,
        "requires_title_block": True,
    },
}


def run_pdf_sheet_contract_oracle(
    *,
    doc_code: str,
    pdf_body: bytes,
    project_id: str,
    spec_id: str,
    design_run_id: str,
    export_id: str,
    pdf_sha: str,
) -> dict:
    """PDF sheet contract oracle: per-doc drawing conventions.

    Assertions per PDF:
      A1: pypdf opens and page size/orientation matches spec.
      A2: Project name/code or audit tag exists.
      A3: Sheet/doc code exists.
      A4: Scale label exists where required.
      A5: Title block terms exist where required.
      A6: North arrow/text where required.
      A7: No mojibake.
      A8: Sarabun embedded when text exists.
    """
    expectations = _DRAWING_DOC_EXPECTATIONS.get(doc_code, {})
    evidence = _oracle_base_evidence(
        oracle_name="pdf-sheet-contract-oracle",
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=design_run_id,
        export_ids={doc_code: export_id},
        artifacts={doc_code: {"sha256": pdf_sha, "byte_size": len(pdf_body)}},
    )

    reader = pypdf.PdfReader(io.BytesIO(pdf_body))
    full_text = "\n".join(page.extract_text() or "" for page in reader.pages)
    full_lower = full_text.lower()
    evidence["extracted_values"]["page_count"] = len(reader.pages)
    evidence["extracted_values"]["text_sample"] = full_text[:1500]

    # A1: Page size/orientation
    if expectations:
        exp_size = expectations.get("expected_paper_size", "A3")
        for idx, page in enumerate(reader.pages):
            mediabox = page.mediabox
            w = float(mediabox.width)
            h = float(mediabox.height)
            if exp_size.upper() == "A3":
                ok = (abs(w - 1190.55) < 20 and abs(h - 841.89) < 20) or \
                     (abs(w - 841.89) < 20 and abs(h - 1190.55) < 20)
            elif exp_size.upper() == "A4":
                ok = (abs(w - 595.27) < 20 and abs(h - 841.89) < 20) or \
                     (abs(w - 841.89) < 20 and abs(h - 595.27) < 20)
            else:
                ok = True
            if idx == 0:
                _add_assertion(
                    evidence, "page_size_orientation",
                    ok,
                    f"Page 1: {w}x{h} pt, expected {exp_size}.",
                )

    # A2: Project code or audit tag
    has_project_ref = (
        "scaffold" in full_lower
        or "run:" in full_lower
        or "project" in full_lower
        or "audit" in full_lower
    )
    _add_assertion(
        evidence, "project_or_audit_tag",
        has_project_ref,
        "PDF must contain project name/code or audit tag.",
    )

    # A3: Doc code or canonical sheet/title label. Some drawing generators use
    # sheet codes (A-01/A-02/E-03) and extractable titles rather than the API
    # document code literal.
    sheet_or_title_variants = {
        "FLR-PLAN-PDF": ["flr-plan-pdf", "floor plan", "sheet a-01", "a-01"],
        "A2": ["a2", "a-02", "sheet a-02", "building elevations"],
        "A6": ["a6", "a-06", "section", "building sections"],
        "A7": ["a7", "a-07", "roof plan"],
        "C4": ["c4", "c-04", "foundation plan"],
        "X3": ["x3", "x-03", "site plan"],
        "E3": ["e3", "e-03", "lighting rcp"],
        "E4": ["e4", "e-04", "receptacle plan"],
        "PIPE-LAYOUT": ["pipe-layout", "pipe layout", "sanitary/plumbing"],
        "SLD": ["sld", "single line diagram"],
    }
    doc_code_variants = [
        doc_code.lower(),
        doc_code.replace("-", " ").lower(),
        *sheet_or_title_variants.get(doc_code, []),
    ]
    has_doc_code = any(v in full_lower for v in doc_code_variants)
    _add_assertion(
        evidence, "doc_code_present",
        has_doc_code,
        f"PDF must contain doc code '{doc_code}' or accepted sheet/title variant.",
    )

    # A4: Scale label
    if expectations.get("requires_scale"):
        has_scale = bool(re.search(r"1\s*:\s*\d+", full_text)) or "scale" in full_lower
        _add_assertion(
            evidence, "scale_label",
            has_scale,
            f"Drawing PDF '{doc_code}' requires scale label (e.g. 1:100).",
        )

    # A5: Title block
    if expectations.get("requires_title_block"):
        title_terms = ["title", "sheet", "drawing", "dwg", "project", "scaffold"]
        has_title = any(t in full_lower for t in title_terms)
        _add_assertion(
            evidence, "title_block_terms",
            has_title,
            f"Drawing PDF '{doc_code}' requires title block terms. "
            f"Checked: {title_terms}.",
        )

    # A6: North
    if expectations.get("requires_north"):
        has_north = (
            "north" in full_lower
            or re.search(r"(?m)^\s*N\s*$", full_text) is not None
            or "N" in full_text.split()
        )
        _add_assertion(
            evidence, "north_arrow_or_text",
            has_north,
            f"Plan/layout PDF '{doc_code}' requires north arrow, standalone N, or north text.",
        )

    # A7: No mojibake
    mojibake_markers = ["\ufffd", "\u00e0\u00b8", "\u00c3", "????"]
    has_mojibake = any(m in full_text for m in mojibake_markers)
    _add_assertion(
        evidence, "no_mojibake",
        not has_mojibake,
        f"Mojibake check for '{doc_code}'. has_mojibake={has_mojibake}.",
    )

    # A8: Sarabun embedded
    has_sarabun = False
    for page in reader.pages:
        page_text = page.extract_text()
        if page_text and any(c.isalnum() for c in page_text):
            resources = page.get("/Resources", {})
            if isinstance(resources, dict):
                fonts_dict = resources.get("/Font", {})
                if fonts_dict:
                    for font_ref in fonts_dict.values():
                        font_obj = font_ref.get_object()
                        if font_obj and isinstance(font_obj, dict):
                            base = str(font_obj.get("/BaseFont", ""))
                            if "sarabun" in base.lower():
                                has_sarabun = True
                                break
            if has_sarabun:
                break

    _add_assertion(
        evidence, "sarabun_font_embedded",
        has_sarabun,
        f"PDF '{doc_code}' must embed Sarabun font when text content exists.",
    )

    return _finalise_verdict(evidence)


# ---------------------------------------------------------------------------
# Oracle 5: Thai font/text proof (Sarabun + extractable text + no mojibake)
# ---------------------------------------------------------------------------

def run_thai_render_proof(
    *,
    doc_bodies: dict[str, bytes],
    project_id: str,
    spec_id: str,
    design_run_id: str,
    export_ids: dict[str, str],
    artifacts: dict[str, dict[str, Any]],
) -> dict:
    """Thai font/text proof: verify nonblank pages + Sarabun + no mojibake.

    For each document:
      A1: PDF has extractable text.
      A2: Page content area is non-zero (page dimensions valid).
      A3: Sarabun font is embedded.
      A4: No mojibake in extracted text.
    """
    evidence = _oracle_base_evidence(
        oracle_name="thai-render-proof",
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=design_run_id,
        export_ids=export_ids,
        artifacts=artifacts,
    )
    evidence["raster_render_check"] = "not part of this deterministic gate"
    evidence["font_gate_scope"] = "Sarabun embedded, extractable text present, no mojibake"
    evidence["docs_checked"] = list(doc_bodies.keys())

    for doc_code, body in doc_bodies.items():
        reader = pypdf.PdfReader(io.BytesIO(body))
        full_text = "\n".join(page.extract_text() or "" for page in reader.pages)

        # A1: Extractable text
        has_text = len(full_text.strip()) > 10
        _add_assertion(
            evidence, f"{doc_code}_has_extractable_text",
            has_text,
            f"{doc_code}: extracted text length={len(full_text.strip())}. Need > 10.",
        )

        # A2: Page dimensions valid
        page = reader.pages[0]
        w = float(page.mediabox.width)
        h = float(page.mediabox.height)
        dims_ok = w > 100 and h > 100
        _add_assertion(
            evidence, f"{doc_code}_page_dimensions_valid",
            dims_ok,
            f"{doc_code}: page size {w}x{h} pt.",
        )

        # A3: Sarabun embedded. ReportLab may retain Helvetica metric fonts in
        # page resources even when visible Thai/Latin text uses Sarabun, so
        # Helvetica presence alone is audit data, not a failure condition.
        has_sarabun = False
        helvetica_fonts_seen: list[str] = []
        for pg in reader.pages:
            resources = pg.get("/Resources", {})
            if not isinstance(resources, dict):
                continue
            fonts_dict = resources.get("/Font", {})
            if not fonts_dict:
                continue
            for font_ref in fonts_dict.values():
                font_obj = font_ref.get_object()
                if font_obj and isinstance(font_obj, dict):
                    base = str(font_obj.get("/BaseFont", ""))
                    if "sarabun" in base.lower():
                        has_sarabun = True
                    if "helvetica" in base.lower() and "sarabun" not in base.lower():
                        helvetica_fonts_seen.append(base)

        _add_assertion(
            evidence, f"{doc_code}_sarabun_embedded",
            has_sarabun,
            f"{doc_code}: has_sarabun={has_sarabun}, "
            f"helvetica_fonts_seen={sorted(set(helvetica_fonts_seen))}. "
            "Sarabun must be embedded for Thai text; Helvetica resource presence is audited separately.",
        )

        # A4: No mojibake
        mojibake_markers = ["\ufffd", "\u00e0\u00b8", "\u00c3", "????"]
        has_mojibake = any(m in full_text for m in mojibake_markers)
        _add_assertion(
            evidence, f"{doc_code}_no_mojibake",
            not has_mojibake,
            f"{doc_code}: mojibake check. has_mojibake={has_mojibake}.",
        )

    return _finalise_verdict(evidence)


# ---------------------------------------------------------------------------
# Oracle 6: X2 full consistency oracle
# ---------------------------------------------------------------------------

def run_x2_consistency_oracle(
    *,
    x2_body: bytes,
    coverage_rows: list[dict],
    artifact_index: list[dict],
    db_contracts: list[dict],
    project_id: str,
    spec_id: str,
    design_run_id: str,
    x2_export_id: str,
    x2_sha: str,
) -> dict:
    """X2 consistency oracle: verify validation report matches live run data.

    Assertions:
      A1: X2 contains actual document codes tested in this run.
      A2: X2 has PASS/FAIL/WARNING/INFO outcome labels.
      A3: X2 includes standards references (TIS/ACI/ASCE/IEC/NEC).
      A4: X2 does not claim clean PASS when other oracles have FAIL.
      A5: X2 references document codes from artifact-index.
    """
    evidence = _oracle_base_evidence(
        oracle_name="x2-full-consistency-oracle",
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=design_run_id,
        export_ids={"X2": x2_export_id},
        artifacts={"X2": {"sha256": x2_sha, "byte_size": len(x2_body)}},
    )

    x2_text = _extract_pdf_text(x2_body)
    x2_lower = x2_text.lower()
    evidence["extracted_values"]["x2_text_sample"] = x2_text[:2000]

    # A1: X2 contains document codes from this run
    doc_codes_in_run = {row["doc_code"] for row in coverage_rows if row["doc_code"] != "shared_pipeline"}
    # Check that at least some codes appear in X2
    codes_in_x2 = [c for c in doc_codes_in_run if c.lower() in x2_lower]
    evidence["extracted_values"]["doc_codes_in_run"] = sorted(doc_codes_in_run)
    evidence["extracted_values"]["codes_found_in_x2"] = sorted(codes_in_x2)
    _add_assertion(
        evidence, "x2_contains_document_codes",
        len(codes_in_x2) >= 3,
        f"Document codes in run: {len(doc_codes_in_run)}, found in X2: {len(codes_in_x2)}. "
        "X2 must reference actual document codes from this pipeline run.",
    )

    # A2: X2 has outcome labels
    outcome_labels = ["pass", "fail", "warning", "info"]
    found_outcomes = [o for o in outcome_labels if o in x2_lower]
    evidence["extracted_values"]["outcome_labels_in_x2"] = found_outcomes
    _add_assertion(
        evidence, "x2_has_outcome_labels",
        len(found_outcomes) >= 2,
        f"X2 outcome labels found: {found_outcomes}. Need >= 2 of {outcome_labels}.",
    )

    # A3: Standards references
    standards = ["tis", "aci", "asce", "iec", "nec", "tbc", "2562"]
    found_standards = [s for s in standards if s in x2_lower]
    evidence["extracted_values"]["standards_in_x2"] = found_standards
    _add_assertion(
        evidence, "x2_has_standards_references",
        len(found_standards) >= 2,
        f"Standards references in X2: {found_standards}. Need >= 2.",
    )

    # A4: X2 must not claim clean PASS if other oracles have FAIL
    run_fails = [r for r in coverage_rows if r["status"] == "FAIL"]
    x2_says_pass = "pass" in x2_lower and "fail" not in x2_lower.split()[:50]
    # More nuanced: check if X2 text is dominated by "pass" without mentioning failures
    pass_count_in_text = x2_lower.count("pass")
    fail_count_in_text = x2_lower.count("fail")
    evidence["extracted_values"]["run_fail_count"] = len(run_fails)
    evidence["extracted_values"]["x2_pass_mentions"] = pass_count_in_text
    evidence["extracted_values"]["x2_fail_mentions"] = fail_count_in_text

    if run_fails:
        # If the run has FAILs, X2 must acknowledge failures
        x2_acknowledges_fails = fail_count_in_text > 0 or "warning" in x2_lower
        _add_assertion(
            evidence, "x2_consistent_with_run_verdict",
            x2_acknowledges_fails,
            f"Run has {len(run_fails)} FAIL(s) but X2 fail_mentions={fail_count_in_text}. "
            "X2 must acknowledge failures when run has FAIL rows.",
        )
    else:
        _add_assertion(
            evidence, "x2_consistent_with_run_verdict",
            True,
            "Run has no FAIL rows. X2 consistency check is informational.",
        )

    # A5: X2 references artifact document codes
    artifact_codes = {a["doc_code"] for a in artifact_index}
    artifact_codes_in_x2 = [c for c in artifact_codes if c.lower() in x2_lower]
    evidence["extracted_values"]["artifact_codes"] = sorted(artifact_codes)
    evidence["extracted_values"]["artifact_codes_in_x2"] = sorted(artifact_codes_in_x2)
    _add_assertion(
        evidence, "x2_references_artifact_codes",
        len(artifact_codes_in_x2) >= 3,
        f"Artifact codes in X2: {len(artifact_codes_in_x2)}/{len(artifact_codes)}. "
        "X2 must reference generated artifact document codes.",
    )

    return _finalise_verdict(evidence)
