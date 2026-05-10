"""
Validation Engine — Package Init
==================================
Exports ValidationEngine for evaluating BIM rules against project specs.
"""

from __future__ import annotations

from app.services.validation.engine import ValidationEngine

__all__ = [
    "ValidationEngine",
]
