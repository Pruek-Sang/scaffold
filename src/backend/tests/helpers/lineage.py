"""Lineage helpers for Brief -> Spec -> Run -> Export evidence."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from dataclasses import asdict, dataclass
from typing import Any, Callable


AUDIT_TAG_PATTERN = re.compile(
    r"^SCAFFOLD-RUN:"
    r"(?P<project>[^:]+):"
    r"v(?P<spec_version>[0-9]+):"
    r"run-(?P<design_run_id>[0-9a-fA-F-]{36})"
    r"(?::exp-(?P<export_id>[0-9a-fA-F-]{36}))?$"
)


AUDIT_TAG_SEARCH_PATTERN = re.compile(
    r"SCAFFOLD-RUN:"
    r"(?P<project>[^:\s]+):"
    r"v(?P<spec_version>[0-9]+):"
    r"run-(?P<design_run_id>[0-9a-fA-F-]{36})"
    r"(?::exp-(?P<export_id>[0-9a-fA-F-]{36}))?"
)



@dataclass
class LineageRecord:
    """Minimal chain required by File 01 and review packets."""

    project_id: str | None = None
    spec_id: str | None = None
    spec_version: int | None = None
    design_run_id: str | None = None
    export_id: str | None = None
    audit_tag: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class LineageBuilder:
    """Capture and validate IDs as a scenario moves through the pipeline."""

    def __init__(self) -> None:
        self.record = LineageRecord()

    def capture_brief_response(self, body: dict[str, Any], *, project_id: str) -> None:
        project = _uuid_string(project_id)
        _assert_same_uuid(body.get("project_id"), project, "project_id")
        spec_id = body.get("spec_id")
        if spec_id is None and isinstance(body.get("spec"), dict):
            spec_id = body["spec"].get("id")
        if spec_id is None and isinstance(body.get("project_spec"), dict):
            spec_id = body["project_spec"].get("id")
        spec = _uuid_string(spec_id)
        version = body.get("spec_version")
        if version is None and isinstance(body.get("spec"), dict):
            version = body["spec"].get("version")
        self.record = LineageRecord(project_id=project, spec_id=spec, spec_version=int(version or 1))

    def capture_design_run(self, body: dict[str, Any]) -> None:
        _assert_same_uuid(body.get("project_id"), self.record.project_id, "project_id")
        _assert_same_uuid(body.get("spec_id"), self.record.spec_id, "spec_id")
        run_id = body.get("id") or body.get("design_run_id")
        self.record.design_run_id = _uuid_string(run_id)
        self.record.export_id = None
        self.record.audit_tag = None

    def capture_export(self, body: dict[str, Any]) -> None:
        _assert_same_uuid(body.get("design_run_id"), self.record.design_run_id, "design_run_id")
        _assert_same_uuid(body.get("project_id"), self.record.project_id, "project_id")
        export_id = body.get("id") or body.get("export_id")
        self.record.export_id = _uuid_string(export_id)
        self.record.audit_tag = None

    def set_audit_tag(self, audit_tag: str) -> None:
        if AUDIT_TAG_PATTERN.match(audit_tag) is None:
            raise AssertionError(f"Invalid SCAFFOLD audit tag: {audit_tag}")
        self.record.audit_tag = audit_tag

    def build_audit_tag(self, *, project_code: str | None = None) -> str:
        self.assert_complete(require_export=False)
        project = project_code or self.record.project_id
        audit_tag = (
            f"SCAFFOLD-RUN:{project}:"
            f"v{self.record.spec_version}:"
            f"run-{self.record.design_run_id}"
        )
        if self.record.export_id:
            audit_tag = f"{audit_tag}:exp-{self.record.export_id}"
        self.set_audit_tag(audit_tag)
        return audit_tag

    def assert_complete(self, *, require_export: bool = True) -> None:
        required = ["project_id", "spec_id", "spec_version", "design_run_id"]
        if require_export:
            required.append("export_id")
        missing = [name for name in required if getattr(self.record, name) in (None, "")]
        if missing:
            raise AssertionError(f"Incomplete lineage, missing: {', '.join(missing)}")


    def build_lineage_evidence(self, *, clock: Callable[[], str] | None = None) -> dict[str, Any]:
        """Build a dict suitable for writing to lineage.json in review packets.

        Returns all 4 IDs, spec_version, audit_tag (if set), timestamp,
        and completeness status. Compatible with write_lineage().
        """
        return {
            "project_id": self.record.project_id or "",
            "spec_id": self.record.spec_id or "",
            "spec_version": self.record.spec_version or 1,
            "design_run_id": self.record.design_run_id or "",
            "export_id": self.record.export_id or "",
            "audit_tag": self.record.audit_tag or "",
            "timestamp": clock() if clock is not None else datetime.now(timezone.utc).isoformat(),
            "complete": all(
                getattr(self.record, field) not in (None, "")
                for field in ("project_id", "spec_id", "design_run_id", "export_id")
            ),
        }


def _uuid_string(value: Any) -> str:
    if value is None:
        raise AssertionError("Expected UUID value, got None")
    return str(uuid.UUID(str(value)))


def _assert_same_uuid(left: Any, right: Any, label: str) -> None:
    if left in (None, "") or right in (None, ""):
        raise AssertionError(f"Missing lineage reference: {label}")
    if _uuid_string(left) != _uuid_string(right):
        raise AssertionError(f"{label} mismatch: {left} != {right}")
