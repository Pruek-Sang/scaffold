"""N-G Link injector — enforces neutral-to-ground bonding rules.

ตัวตรวจสอบการต่อเชื่อมนิวทรอล-กราวด์ (N-G Link) ตามมาตรฐาน

This injector runs AFTER breaker selection and general result assembly
to verify that N-G Link rules are satisfied:

  1. MAIN panel (first disconnect)   — N-G Link is REQUIRED (system bonding jumper).
  2. SUB panel (downstream)          — N-G Link is PROHIBITED (creates parallel
     neutral current path → fire / electrocution hazard).

A warning is added to the result when a sub-panel is detected, reminding
the user that N-G Link must be removed (or not installed).

References:
    NEC Article 250.24 — Grounding service-supplied alternating-current systems
    NEC Article 250.30 — Grounding separately derived systems
    NEC Article 250.142 — Use of grounded circuit conductor for grounding equipment
    วสท. 2564 หมวด 8 — การต่อลงดินและการป้องกันฟ้าผ่า
        ข้อ 8.2.1: จุดต่อ N-G ต้องอยู่ที่ตู้ไฟฟ้าหลักเท่านั้น
"""

from __future__ import annotations

import logging
from typing import Any, Dict

from ..models.contracts import DesignResult

logger = logging.getLogger(__name__)


class NgLinkInjector:
    """Enforces N-G Link rules: Sub-panels MUST NOT have N-G Link.

    ตรวจสอบกฎ N-G Link: ตู้ย่อยห้ามมี N-G Link

    This injector inspects the *panels* metadata from site_context or
    result metadata to classify each panel as "main" or "sub" and
    issue appropriate warnings.

    Detection logic (configurable via site_context):
      - Site context key "panel_type" (str): "main" or "sub".  If present,
        the injector uses it directly.
      - If not present, the injector reads "panels" from site_context
        (list of dicts with keys "id", "type").
      - Fallback: single-panel assumption → warn generically about N-G bonding.
    """

    # ── Panel type classifications ────────────────────────────────────────────
    VALID_PANEL_TYPES = {"main", "sub"}

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def inject(self, result: DesignResult, site_context: Dict[str, Any]) -> DesignResult:
        """Check N-G Link rules and add warnings.

        ตรวจสอบกฎ N-G Link และเพิ่มคำเตือนในผลลัพธ์

        Args:
            result: The DesignResult to modify (warnings appended in place).
            site_context: Dictionary containing panel configuration:
                - "panel_type" (str, optional): "main" or "sub"
                - "panels" (list[dict], optional): each dict has "id" and "type"

        Returns:
            The same DesignResult instance (modified in place).
        """
        ng_warnings: list[str] = []

        # ── Strategy 1: Direct panel_type flag ───────────────────────────
        direct_type: str | None = site_context.get("panel_type")
        if direct_type is not None and direct_type in self.VALID_PANEL_TYPES:
            self._check_panel_type(direct_type, ng_warnings)
        else:
            # ── Strategy 2: Multi-panel list ─────────────────────────────
            panels: Any = site_context.get("panels", [])
            if isinstance(panels, list) and panels:
                self._check_panel_list(panels, ng_warnings)
            else:
                # ── Strategy 3: Fallback generic warning ─────────────────
                logger.info(
                    "No panel configuration found in site_context — "
                    "emitting generic N-G Link advisory"
                )
                ng_warnings.append(
                    "N-G Link advisory: Ensure N-G bond exists ONLY at the "
                    "main service disconnect (first means of disconnect). "
                    "Sub-panels MUST NOT have N-G Link — isolate neutral "
                    "from ground bus in all downstream panels "
                    "(NEC 250.24 / วสท. 2564 ข้อ 8.2.1)"
                )

        # ── Append new warnings (avoid duplicates) ────────────────────────
        for w in ng_warnings:
            if w not in result.warnings:
                result.warnings.append(w)
                logger.debug("Added N-G Link warning: %s", w)

        if not ng_warnings:
            logger.info("N-G Link check passed — no warnings needed")

        return result

    # ──────────────────────────────────────────────────────────────────────────
    #  Internal helpers
    # ──────────────────────────────────────────────────────────────────────────

    def _check_panel_type(
        self,
        panel_type: str,
        warnings: list[str],
    ) -> None:
        """Evaluate a single panel_type value.

        ตรวจสอบ panel_type ค่าเดียว

        Args:
            panel_type: "main" or "sub"
            warnings: Accumulated warning list (appended in place).
        """
        if panel_type == "sub":
            warnings.append(
                "Sub-panel detected: N-G Link MUST be removed. The neutral "
                "bus in a sub-panel must be isolated from the ground bus. "
                "A bonded neutral in a sub-panel creates a parallel neutral "
                "path that can carry objectionable current on grounding "
                "conductors (NEC 250.142 / วสท. 2564 ข้อ 8.2.1)"
            )
            logger.warning("Sub-panel: N-G Link prohibited — warning added")
        elif panel_type == "main":
            logger.info(
                "Main panel: N-G Link is correctly present at service disconnect"
            )
            # No warning needed — N-G link IS expected at the main

    def _check_panel_list(
        self,
        panels: list[Any],
        warnings: list[str],
    ) -> None:
        """Evaluate a list of panel dicts.

        ตรวจสอบรายการตู้ไฟฟ้าหลายตู้

        Each panel dict should contain:
            - "id" (str): Panel identifier
            - "type" (str): "main" or "sub"

        Args:
            panels: List of panel configuration dictionaries.
            warnings: Accumulated warning list (appended in place).
        """
        has_main = False
        sub_panels: list[str] = []

        for panel in panels:
            if not isinstance(panel, dict):
                continue
            pid = panel.get("id", "unknown")
            ptype = panel.get("type", "")

            if ptype == "main":
                has_main = True
            elif ptype == "sub":
                sub_panels.append(pid)
            else:
                logger.debug("Panel '%s' has unknown type '%s' — skipped", pid, ptype)

        if not has_main:
            warnings.append(
                "No MAIN panel found in configuration. Ensure at least one "
                "panel is designated as 'main' with N-G bonding jumper installed."
            )

        for pid in sub_panels:
            warnings.append(
                f"Sub-panel '{pid}': N-G Link MUST be removed. The neutral "
                f"bus must be isolated from ground (NEC 250.142 / "
                f"วสท. 2564 ข้อ 8.2.1)"
            )
