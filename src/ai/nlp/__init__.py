"""NLP pipeline for Thai construction brief processing.

3-tier extraction architecture:
  Tier 1 — Regex (fast, deterministic, 85-90% clean Thai)
  Tier 2 — pythainlp preprocessing + enhanced regex
  Tier 3 — Gemini Flash Lite (fallback for messy Thai)
"""

from src.ai.nlp.pipeline import NlpPipeline

__all__ = [
    "NlpPipeline",
]
