"""
Validation Engine — Core Rule Evaluation Logic
================================================

Evaluates ``ValidationRule`` check expressions against ``ProjectSpec``
structured spec data (``spec_json``). Supports full validation runs and
diff-based validation for incremental updates triggered by events.

Operators:
  ``lte`` — field_value <= threshold
  ``gte`` — field_value >= threshold
  ``lt``  — field_value < threshold
  ``gt``  — field_value > threshold
  ``eq``  — field_value == threshold
  ``in``  — field_value in [threshold]
  ``range`` — lower <= field_value <= upper  (threshold = [lower, upper])
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.catalog import ValidationRule
from app.models.run_results import ValidationResult

logger = logging.getLogger("scaffold.validation.engine")

# ── Supported comparison operators ─────────────────────────────────────────

OPERATOR_FUNCS: dict[str, Any] = {}


def _eval_lte(field_value: float | int, threshold: Any) -> bool:
    _validate_numeric(field_value, threshold, "lte")
    return float(field_value) <= float(threshold)


def _eval_gte(field_value: float | int, threshold: Any) -> bool:
    _validate_numeric(field_value, threshold, "gte")
    return float(field_value) >= float(threshold)


def _eval_lt(field_value: float | int, threshold: Any) -> bool:
    _validate_numeric(field_value, threshold, "lt")
    return float(field_value) < float(threshold)


def _eval_gt(field_value: float | int, threshold: Any) -> bool:
    _validate_numeric(field_value, threshold, "gt")
    return float(field_value) > float(threshold)


def _eval_eq(field_value: Any, threshold: Any) -> bool:
    return bool(field_value == threshold)


def _eval_in(field_value: Any, threshold: Any) -> bool:
    if not isinstance(threshold, list):
        return False
    return field_value in threshold


def _eval_range(field_value: float | int, threshold: Any) -> bool:
    if not isinstance(threshold, (list, tuple)) or len(threshold) != 2:
        return False
    lower, upper = threshold
    _validate_numeric(field_value, lower, "range.lower")
    _validate_numeric(field_value, upper, "range.upper")
    return float(lower) <= float(field_value) <= float(upper)


def _validate_numeric(field_value: Any, threshold: Any, operator_label: str) -> None:
    """Validate that both field_value and threshold are numeric-like."""
    if not isinstance(field_value, (int, float)):
        raise TypeError(
            f"Operator '{operator_label}' requires numeric field_value, "
            f"got {type(field_value).__name__}: {field_value!r}"
        )
    if not isinstance(threshold, (int, float)):
        raise TypeError(
            f"Operator '{operator_label}' requires numeric threshold, "
            f"got {type(threshold).__name__}: {threshold!r}"
        )


OPERATOR_FUNCS = {
    "lte": _eval_lte,
    "gte": _eval_gte,
    "lt": _eval_lt,
    "gt": _eval_gt,
    "eq": _eval_eq,
    "in": _eval_in,
    "range": _eval_range,
}

SUPPORTED_OPERATORS: set[str] = set(OPERATOR_FUNCS.keys())


class ValidationEngine:
    """Executes validation rules against project spec data.

    Uses ``spec_json`` from ``ProjectSpec`` as the data source. Field paths
    in ``check_expression`` are resolved as top-level keys or via
    dot-notation (e.g. ``"rooms.0.area"``).
    """

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # ── Public API ─────────────────────────────────────────────────────────

    async def run_full_validation(
        self,
        project_id: uuid.UUID,
        spec_id: uuid.UUID,
        design_run_id: uuid.UUID,
    ) -> list[ValidationResult]:
        """Run ALL active validation rules against a project spec.

        Steps:
        1. Load all active validation rules.
        2. Load spec data (``spec_json``).
        3. Evaluate each rule against the spec data.
        4. Persist results to ``validation_results``.
        5. Return the results list.

        Args:
            project_id: Target project UUID.
            spec_id: Spec version UUID to validate against.
            design_run_id: Design run UUID owning these results.

        Returns:
            List of ``ValidationResult`` instances that were persisted.
        """
        rules = await self._load_active_rules()
        spec_data = await self._load_spec_data(spec_id)

        results: list[ValidationResult] = []
        for rule in rules:
            evaluation = self._evaluate_rule(rule, spec_data)
            result = await self._store_result(
                design_run_id=design_run_id,
                project_id=project_id,
                validation_rule_id=rule.id,
                result=evaluation["result"],
                details=evaluation.get("details", {}),
            )
            results.append(result)

        await self._commit_results(results)
        logger.info(
            "Full validation complete: project=%s spec=%s rules=%d",
            project_id, spec_id, len(rules),
        )
        return results

    async def run_diff_validation(
        self,
        project_id: uuid.UUID,
        spec_id: uuid.UUID,
        design_run_id: uuid.UUID,
        changed_fields: set[str],
    ) -> list[ValidationResult]:
        """Run only rules whose ``check_expression.field`` intersects
        ``changed_fields``.

        Steps:
        1. Load active rules whose field is in ``changed_fields``.
        2. Evaluate only those rules.
        3. Delete old validation results for the affected rules.
        4. Insert new results.
        5. Return the results list.

        Args:
            project_id: Target project UUID.
            spec_id: Spec version UUID to validate against.
            design_run_id: Design run UUID owning these results.
            changed_fields: Set of field paths that changed.

        Returns:
            List of ``ValidationResult`` instances that were persisted.
        """
        rules = await self._load_active_rules()
        affected_rules = [
            r for r in rules
            if any(
                self._field_matches(self._get_rule_field(r), cf)
                for cf in changed_fields
            )
        ]

        if not affected_rules:
            logger.debug(
                "Diff validation: no rules match changed_fields=%s", changed_fields,
            )
            return []

        # Delete old results for the affected rules
        await self._delete_results_for_rules(
            design_run_id=design_run_id,
            rule_ids={r.id for r in affected_rules},
        )

        spec_data = await self._load_spec_data(spec_id)

        results: list[ValidationResult] = []
        for rule in affected_rules:
            evaluation = self._evaluate_rule(rule, spec_data)
            result = await self._store_result(
                design_run_id=design_run_id,
                project_id=project_id,
                validation_rule_id=rule.id,
                result=evaluation["result"],
                details=evaluation.get("details", {}),
            )
            results.append(result)

        await self._commit_results(results)
        logger.info(
            "Diff validation complete: project=%s spec=%s changed_fields=%s rules=%d",
            project_id, spec_id, changed_fields, len(affected_rules),
        )
        return results

    # ── Rule evaluation ────────────────────────────────────────────────────

    def _evaluate_rule(
        self,
        rule: ValidationRule,
        spec_data: dict[str, Any],
    ) -> dict[str, Any]:
        """Evaluate a single rule's ``check_expression`` against spec data.

        Args:
            rule: The ``ValidationRule`` to evaluate.
            spec_data: The ``spec_json`` dict from ``ProjectSpec``.

        Returns:
            A dict with keys:
            - ``"result"``: ``"pass"``, ``"fail"``, ``"warning"``, ``"error"``,
              or ``"skipped"``.
            - ``"details"``: dict carrying evaluation metadata (field value,
              threshold, message, rule_code, etc.).
        """
        rule_config = rule.rule_config
        if not isinstance(rule_config, dict):
            return self._skipped_result(rule, "rule_config is not a dict")

        check_expression = rule_config.get("check_expression")
        if not isinstance(check_expression, dict):
            return self._skipped_result(rule, "check_expression missing or invalid")

        field = check_expression.get("field")
        operator = check_expression.get("operator")
        value = check_expression.get("value")
        message_th = check_expression.get("message_th", "")

        if not field or not operator:
            return self._skipped_result(
                rule, "check_expression missing 'field' or 'operator'",
            )

        if operator not in SUPPORTED_OPERATORS:
            return self._error_result(
                rule, f"Unsupported operator: {operator}",
            )

        # Resolve field value from spec_data (supports dot notation)
        try:
            field_value = self._resolve_field_path(spec_data, field)
        except (KeyError, IndexError, TypeError, ValueError):
            return self._skipped_result(
                rule, f"Field path '{field}' not found in spec data",
            )

        if field_value is None:
            return self._skipped_result(
                rule, f"Field '{field}' is null/missing in spec data",
            )

        # Apply the operator
        operator_func = OPERATOR_FUNCS[operator]
        try:
            passed = operator_func(field_value, value)
        except (TypeError, ValueError) as exc:
            return self._error_result(
                rule, f"Evaluation error: {exc}",
            )

        if passed:
            return {
                "result": "pass",
                "details": {
                    "rule_code": rule.rule_code,
                    "field": field,
                    "operator": operator,
                    "threshold": value,
                    "actual_value": field_value,
                    "message_th": message_th,
                },
            }

        # Fail — use rule's severity
        severity = (rule.severity or "warning").lower()
        result_type = severity if severity in ("warning", "error") else "fail"
        return {
            "result": result_type,
            "details": {
                "rule_code": rule.rule_code,
                "field": field,
                "operator": operator,
                "threshold": value,
                "actual_value": field_value,
                "message_th": message_th,
            },
        }

    # ── Field resolution ──────────────────────────────────────────────────

    @staticmethod
    def _resolve_field_path(data: dict[str, Any], field_path: str) -> Any:
        """Resolve a dot-notation field path against a nested dict.

        Example:
            ``"floor_count"`` → ``data["floor_count"]``
            ``"rooms.0.area"`` → ``data["rooms"][0]["area"]``

        Args:
            data: The nested dict (``spec_json``).
            field_path: Dot-separated path.

        Returns:
            The resolved value, or raises ``KeyError`` / ``IndexError``
            / ``TypeError`` if the path cannot be traversed.
        """
        parts = field_path.split(".")
        current: Any = data
        for part in parts:
            if isinstance(current, dict):
                current = current[part]
            elif isinstance(current, (list, tuple)):
                current = current[int(part)]
            else:
                raise TypeError(
                    f"Cannot traverse path '{field_path}': "
                    f"intermediate value is {type(current).__name__}"
                )
        return current

    # ── Database helpers ──────────────────────────────────────────────────

    async def _load_active_rules(self) -> list[ValidationRule]:
        """Load all active validation rules from the database."""
        stmt = select(ValidationRule).where(ValidationRule.is_active.is_(True))
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def _load_spec_data(self, spec_id: uuid.UUID) -> dict[str, Any]:
        """Load the ``spec_json`` for a given spec version.

        Returns an empty dict if the spec is not found.
        """
        from app.models.bim_core import ProjectSpec

        stmt = select(ProjectSpec.spec_json).where(ProjectSpec.id == spec_id)
        result = await self.db.execute(stmt)
        row = result.scalar_one_or_none()
        if row is None:
            logger.warning("Spec %s not found — returning empty spec data", spec_id)
            return {}
        return dict(row) if isinstance(row, dict) else row  # type: ignore[return-value]

    async def _store_result(
        self,
        design_run_id: uuid.UUID,
        project_id: uuid.UUID,
        validation_rule_id: uuid.UUID,
        result: str,
        details: dict[str, Any],
    ) -> ValidationResult:
        """Add a single validation result row. The caller commits all rows together.

        Uses ``source_table='project_spec'`` and ``source_id=project_id``
        as the polymorphic source reference (the entire spec is the source
        for spec-level validation).
        """
        vr = ValidationResult(
            design_run_id=design_run_id,
            project_id=project_id,
            validation_rule_id=validation_rule_id,
            result=result,
            source_table="project_spec",
            source_id=project_id,
            details=details,
        )
        self.db.add(vr)
        return vr

    async def _commit_results(self, results: list[ValidationResult]) -> None:
        """Save one validation as a whole, so a stopped server leaves none of it behind."""
        await self.db.flush()
        for result in results:
            await self.db.refresh(result)
        await self.db.commit()

    async def _delete_results_for_rules(
        self,
        design_run_id: uuid.UUID,
        rule_ids: set[uuid.UUID],
    ) -> None:
        """Delete existing validation results for specific rules in a run."""
        if not rule_ids:
            return
        stmt = delete(ValidationResult).where(
            ValidationResult.design_run_id == design_run_id,
            ValidationResult.validation_rule_id.in_(rule_ids),
        )
        await self.db.execute(stmt)

    # ── Result builders ───────────────────────────────────────────────────

    @staticmethod
    def _field_matches(rule_field: str, changed_field: str) -> bool:
        """Check if a rule field and changed field intersect.

        A match occurs when:
        - The rule field equals the changed field exactly, OR
        - The rule field is a prefix of the changed field
          (e.g. rule ``"rooms.area"`` matches ``"rooms.0.area"``), OR
        - The changed field is a prefix of the rule field
          (e.g. changed ``"rooms"`` matches rule ``"rooms.0.area"``).

        Args:
            rule_field: Field path from the validation rule's check_expression.
            changed_field: Field path from the event payload.

        Returns:
            True if the fields intersect (rule should be evaluated).
        """
        if not rule_field or not changed_field:
            return False
        return (
            rule_field == changed_field
            or changed_field.startswith(rule_field + ".")
            or rule_field.startswith(changed_field + ".")
        )

    @staticmethod
    def _get_rule_field(rule: ValidationRule) -> str:
        """Extract the field path from a rule's ``check_expression``."""
        rule_config = rule.rule_config
        if not isinstance(rule_config, dict):
            return ""
        check_expr = rule_config.get("check_expression", {})
        if not isinstance(check_expr, dict):
            return ""
        return str(check_expr.get("field", ""))

    @staticmethod
    def _skipped_result(rule: ValidationRule, reason: str) -> dict[str, Any]:
        """Build a ``"skipped"`` evaluation result."""
        return {
            "result": "skipped",
            "details": {
                "rule_code": rule.rule_code,
                "reason": reason,
            },
        }

    @staticmethod
    def _error_result(rule: ValidationRule, reason: str) -> dict[str, Any]:
        """Build an ``"error"`` evaluation result."""
        return {
            "result": "error",
            "details": {
                "rule_code": rule.rule_code,
                "reason": reason,
            },
        }
