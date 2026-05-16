"""Artifact Bundle — Aggregated output from all generators.
=============================================================
Holds the binary content of every generated artifact for a single
CAIR instance, plus metadata for traceability.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ArtifactBundle:
    """All generated artifacts from a single CAIR render pass.

    Each bytes field is Optional because not every CAIR will have
    data for every generator (e.g. no solar = no SLD solar section).

    Fields are organized by artifact category:
    - dxf: AutoCAD DXF floor plan
    - xlsx: Dict of document_code -> bytes for all XLSX artifacts
    - pdf: Dict of document_code -> bytes for all PDF artifacts
    - lsp: AutoLISP script bytes
    - metadata: Generation traceability info
    """

    # -- Binary artifacts ---------------------------------------------------
    dxf_bytes: bytes | None = None
    lsp_bytes: bytes | None = None
    xlsx_bytes: dict[str, bytes] = field(default_factory=dict)
    pdf_bytes: dict[str, bytes] = field(default_factory=dict)

    # -- Metadata -----------------------------------------------------------
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def all_artifacts(self) -> dict[str, bytes]:
        """Flat dict of all non-None artifacts: document_code -> bytes."""
        result: dict[str, bytes] = {}
        if self.dxf_bytes is not None:
            result["FLR-PLAN-DXF"] = self.dxf_bytes
        if self.lsp_bytes is not None:
            result["AUTOLISP"] = self.lsp_bytes
        result.update(self.xlsx_bytes)
        result.update(self.pdf_bytes)
        return result

    @property
    def total_size_bytes(self) -> int:
        """Total size of all artifacts combined."""
        return sum(len(b) for b in self.all_artifacts.values())

    @property
    def artifact_count(self) -> int:
        """Number of non-empty artifacts."""
        return len(self.all_artifacts)
