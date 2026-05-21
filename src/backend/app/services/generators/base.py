"""
Base Generator — Abstract class for all document generators
=============================================================
All generators (BOQ XLSX, PDF, DXF, LSP) inherit from BaseGenerator
and implement the `generate()` method. Common header/footer, audit
tagging, and disclaimer logic is shared here.

อ้างอิง: วสท. มาตรฐานงานเอกสาร
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class GeneratorInput:
    """Input data for a single document generation request.

    Each dict in ``boq_items`` may include:
        - discipline (str)
        - section (str)
        - description (str)
        - quantity (float)
        - unit (str)
        - unit_price_thb (float)
        - total_price_thb (float)
        - quantity_trace (dict, optional): Traceability info mapping quantity
          sources, e.g. ``{"living_room_wall": 45.0, "master_bedroom_wall": 30.0}``.
          When present, BOQ generators should include a "Trace" column.
    """

    project_id: uuid.UUID
    project_name: str
    project_code: str
    design_run_id: uuid.UUID
    spec_version: int
    export_id: uuid.UUID | None = None
    rooms: list[dict[str, Any]] = field(default_factory=list)
    calc_results: dict[str, Any] = field(default_factory=dict)
    boq_items: list[dict[str, Any]] = field(default_factory=list)
    has_solar: bool = False
    has_ev: bool = False
    spec_json: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GeneratorInput:
        """Create from a flat dict (e.g. from API payload)."""
        return cls(
            project_id=uuid.UUID(str(data["project_id"])),
            project_name=str(data.get("project_name", "")),
            project_code=str(data.get("project_code", "")),
            design_run_id=uuid.UUID(str(data["design_run_id"])),
            spec_version=int(data.get("spec_version", 1)),
            export_id=(
                uuid.UUID(str(data["export_id"]))
                if data.get("export_id") is not None
                else None
            ),
            rooms=list(data.get("rooms", [])),
            calc_results=dict(data.get("calc_results", {})),
            boq_items=list(data.get("boq_items", [])),
            has_solar=bool(data.get("has_solar", False)),
            has_ev=bool(data.get("has_ev", False)),
            spec_json=dict(data.get("spec_json", {})),
        )


@dataclass
class GeneratorResult:
    """Result of a single document generation."""

    document_code: str
    document_name: str
    file_format: str
    content: bytes
    file_size_bytes: int
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseGenerator(ABC):
    """Abstract base generator for all document types."""

    @abstractmethod
    def document_code(self) -> str:
        """Return the unique document code (e.g. 'BOQ-ARCH', 'STR-CALC')."""
        ...

    @abstractmethod
    def document_name(self) -> str:
        """Return the human-readable document name in Thai/English."""
        ...

    @abstractmethod
    def file_format(self) -> str:
        """Return the file format extension (e.g. 'xlsx', 'pdf', 'dxf', 'lsp')."""
        ...

    def get_common_header(
        self, project_name: str, project_code: str, design_run_id: uuid.UUID,
        spec_version: int,
    ) -> dict[str, Any]:
        """Return common header metadata for all documents.

        Includes project info, generation timestamp, audit tag, and spec version.
        """
        return {
            "project_name": project_name,
            "project_code": project_code,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "spec_version": spec_version,
            "run_id": str(design_run_id),
            "audit_tag": (
                f"SCAFFOLD-RUN:{project_code}:"
                f"v{spec_version}:run-{design_run_id}"
            ),
        }

    def get_disclaimer(self) -> str:
        """Return Thai disclaimer text for all documents.

        "เอกสารนี้จัดทำโดยระบบ SCAFFOLD — ยังไม่ได้รับการรับรองจากวิศวกรผู้มีใบอนุญาต"
        """
        return (
            "เอกสารนี้จัดทำโดยระบบ SCAFFOLD — "
            "ยังไม่ได้รับการรับรองจากวิศวกรผู้มีใบอนุญาต"
        )

    def is_preliminary(self, spec_json: dict[str, Any]) -> bool:
        """Check if the spec is at a preliminary LOD (< 300).

        Returns True if LOD is less than 300 or not specified (default 100).
        Returns False when LOD >= 300.
        """
        lod = spec_json.get("lod_level", 100)
        if isinstance(lod, (int, float)) and lod >= 300:
            return False
        return True

    @abstractmethod
    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate the document from input data.

        Args:
            input_data: All data needed for generation.

        Returns:
            GeneratorResult with the binary content and metadata.
        """
        ...
