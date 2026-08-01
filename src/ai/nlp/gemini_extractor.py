"""Gemini Flash Lite fallback extractor for messy Thai construction briefs.

Tier 3 of the NLP pipeline — used only when Tier 1 (regex) and Tier 2
(pythainlp-enhanced) cannot resolve critical fields. The extractor sends
a structured prompt to Gemini 2.0 Flash Lite and parses the JSON response.

API key is read from ``GOOGLE_API_KEY`` (same source as the embedding
provider in ``src.ai.rag.embeddings``).
"""

from __future__ import annotations

import json
import os
import re
import threading
from typing import Any

try:
    from google.genai.errors import APIError as GeminiApiError
except ImportError:
    # Keep the extractor importable when the optional Gemini SDK is absent.
    class GeminiApiError(Exception):
        """Fallback type used only until the optional Gemini SDK is loaded."""

# ---------------------------------------------------------------------------
# Extraction prompt template (Thai context)
# ---------------------------------------------------------------------------
_EXTRACTION_SYSTEM_PROMPT = """You are a Thai residential construction assistant.
Extract structured information from the following Thai-language building brief.

Return ONLY a valid JSON object with these fields (use null for unknown):

- "plot_width_m": number or null (frontage width in meters, e.g. 15)
- "plot_depth_m": number or null (land depth in meters, e.g. 30)
- "land_area_sqw": number or null (land area in square wah, e.g. 100)
- "floor_count": number or null (total floors, e.g. 2)
- "bedroom_count": number or null (number of bedrooms)
- "bathroom_count": number or null (number of bathrooms)
- "occupant_count": number or null (number of residents)
- "parking_count": number or null (parking spaces)
- "budget_million_thb": number or null (total budget in million THB)
- "layout_variant": string or null (only when explicit: wet_core_left, wet_core_right, or area_rows)
- "front_orientation": string or null (direction road faces: north/south/east/west)
- "style_profile": string or null (architectural style: tropical_modern_thai, warm_minimal, contemporary, colonial, etc.)
- "lifestyle_profile": string or null (lifestyle: young_family, family_with_elderly, single, couple, etc.)
- "kitchen_profile": string or null (kitchen type: thai_kitchen_separate, open_kitchen, western_kitchen, etc.)

User specifically asks about these fields: {unresolved_fields}

CRITICAL: Respond with ONLY the JSON. No markdown fences. No explanation."""


def _parse_gemini_response(raw: str) -> dict[str, Any] | None:
    """Parse and validate JSON from Gemini response text.

    Handles:
      - JSON wrapped in ```json ... ``` fences
      - JSON preceded/followed by conversational text
      - Truncated or malformed JSON (returns ``None`` instead of crashing)

    Args:
        raw: Raw response text from Gemini.

    Returns:
        Parsed dictionary, or ``None`` if parsing fails.
    """
    if not raw:
        return None

    text = raw.strip()

    # Strip markdown code fences
    fence_match = re.search(
        r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL | re.IGNORECASE
    )
    if fence_match:
        text = fence_match.group(1).strip()

    # Find first { and last } as a best-effort JSON extraction
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        text = text[start : end + 1]

    try:
        parsed = json.loads(text)
        if not isinstance(parsed, dict):
            return None
        return parsed
    except (json.JSONDecodeError, ValueError):
        return None


def _extraction_prompt(
    text: str, unresolved_fields: list[str]
) -> str:
    """Build the full extraction prompt for Gemini.

    Args:
        text: Raw user input text.
        unresolved_fields: List of field names that need extraction.

    Returns:
        Complete prompt string.
    """
    fields_str = (
        ", ".join(unresolved_fields)
        if unresolved_fields
        else "all available fields"
    )
    return (
        f"{_EXTRACTION_SYSTEM_PROMPT.format(unresolved_fields=fields_str)}\n\n"
        f"User brief:\n{text}"
    )


# ===================================================================
# GeminiExtractor class
# ===================================================================


class GeminiExtractor:
    """Structured field extractor using Gemini 2.0 Flash Lite.

    Used as the Tier 3 fallback in the NLP pipeline. Designed to handle
    "ภาษาขยะ" (messy/ambiguous Thai) that frustrates regex-based extractors.

    The class is stateless and thread-safe; a single instance may be reused
    across multiple extraction calls. Rate-limiting (max 1 call per request)
    is enforced by the caller (``NlpPipeline``).

    Attributes:
        MODEL: Gemini model identifier.
        TIMEOUT_SECONDS: Maximum seconds to wait for a response.
    """

    MODEL: str = "gemini-2.0-flash-lite"
    TIMEOUT_SECONDS: int = 10

    def __init__(self, api_key: str | None = None) -> None:
        """Initialise the extractor.

        Args:
            api_key: Google Gemini API key. Falls back to ``GOOGLE_API_KEY``
                environment variable. If both are ``None``, the extractor
                will raise on first ``extract()`` call.
        """
        self._api_key: str | None = api_key
        self._client: Any = None  # lazy-init on first use
        self._init_lock: threading.Lock = threading.Lock()

    # ------------------------------------------------------------------
    # Lazy client initialisation
    # ------------------------------------------------------------------

    def _ensure_client(self) -> None:
        """Create the ``google.genai.Client`` if not already created.

        Uses a ``threading.Lock`` to guarantee thread safety when multiple
        coroutines call ``extract()`` concurrently for the first time.

        Raises:
            RuntimeError: If no API key is available either from the
                constructor argument or the ``GOOGLE_API_KEY`` env var.
            ImportError: If ``google-genai`` is not installed.
        """
        if self._client is not None:
            return

        with self._init_lock:
            # Double-check after acquiring the lock
            if self._client is not None:
                return

            key = self._api_key or os.getenv("GOOGLE_API_KEY")
            if not key:
                raise RuntimeError(
                    "GOOGLE_API_KEY is required for Gemini extraction. "
                    "Pass it to GeminiExtractor(api_key=...) or set the "
                    "GOOGLE_API_KEY environment variable."
                )

            try:
                from google import genai  # type: ignore[import-not-found]

                self._client = genai.Client(api_key=key)
            except ImportError as exc:
                raise RuntimeError(
                    "google-genai package is needed for Gemini extraction. "
                    "Install it with: pip install google-genai"
                ) from exc

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def extract(
        self, text: str, unresolved_fields: list[str] | None = None
    ) -> dict[str, Any]:
        """Extract structured fields from Thai text via Gemini.

        Args:
            text: Raw user input (Thai or mixed Thai/English).
            unresolved_fields: Specific fields the caller wants extracted.
                If ``None`` or empty, all available fields are requested.

        Returns:
            Dictionary of extracted field → value. Only fields that were
            successfully extracted are included (i.e. ``null`` values are
            omitted). Returns an empty dict if anything fails.

        Example::

            {"plot_width_m": 15.0, "floor_count": 2, "style_profile": "warm_minimal"}
        """
        if not text:
            return {}

        try:
            self._ensure_client()
        except (RuntimeError, ImportError):
            # Graceful degradation: if Gemini is unavailable, return empty
            return {}

        prompt = _extraction_prompt(
            text, unresolved_fields or []
        )

        try:
            response = await self._call_gemini(prompt)
        except (GeminiApiError, RuntimeError, ValueError, OSError):
            return {}
        parsed = _parse_gemini_response(response)
        if parsed is None:
            return {}
        # Filter out null values — only return what was actually extracted
        return {k: v for k, v in parsed.items() if v is not None}

    # ------------------------------------------------------------------
    # Internal Gemini call
    # ------------------------------------------------------------------

    async def _call_gemini(self, prompt: str) -> str:
        """Send prompt to Gemini and return raw response text.

        Args:
            prompt: The full prompt including system instructions.

        Returns:
            Raw response text from Gemini.

        Raises:
            asyncio.TimeoutError: If Gemini takes longer than
                ``TIMEOUT_SECONDS``.
        """
        import asyncio

        if self._client is None:
            return ""

        # The google.genai SDK uses synchronous HTTP under the hood, but we
        # provide async wrappers. We run the blocking call in a thread
        # executor so that the event loop stays responsive.
        loop = asyncio.get_running_loop()

        def _sync_call() -> str:
            response = self._client.models.generate_content(
                model=self.MODEL,
                contents=prompt,
            )
            return response.text if hasattr(response, "text") else ""

        try:
            result = await asyncio.wait_for(
                loop.run_in_executor(None, _sync_call),
                timeout=self.TIMEOUT_SECONDS,
            )
            return result
        except asyncio.TimeoutError:
            return ""
