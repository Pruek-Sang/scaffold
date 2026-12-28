"""Reader-facing references. Preserve the complete keys in the original audit metadata."""
from __future__ import annotations

import re

# Match complete machine identifiers only. A part mark, date, amount or Thai name stays intact.
OPAQUE_ID = re.compile(
    r"(?<![0-9a-f])(?:[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
    r"|[0-9a-f]{64}|[0-9a-f]{40}|[0-9a-f]{32})(?![0-9a-f])", re.I | re.ASCII,
)


def short_ids(text: str) -> str:
    """Use the same eight characters as the run reference on printed drawings."""
    return OPAQUE_ID.sub(lambda match: match[0][:8].upper(), text) if text else text


def project_label(name: str, code: str) -> str:
    """Avoid printing the generated project key twice when it is already in the name."""
    title = short_ids(name)
    if not code or code == "-" or (OPAQUE_ID.search(code) and (name or "").endswith(code)):
        return title or short_ids(code)
    return f"{title} ({short_ids(code)})"


def price_edition(version: str) -> str:
    """Show the reference year and revision date instead of the internal catalog key."""
    match = re.fullmatch(r"TH-FY(\d{4})-OBEC-GOV-(\d{4})(\d{2})(\d{2})-v(\d+)", version)
    if match is None:
        return short_ids(version)
    year, yyyy, mm, dd, revision = match.groups()
    return f"ปี {year} · {dd}/{mm}/{int(yyyy) + 543} รุ่น {revision}"

