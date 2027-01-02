"""Read the issued documents of one fresh synthetic run, without regenerating each file."""

import asyncio
from uuid import UUID


def check(ok):
    if not ok:
        raise ValueError("Invalid or incomplete export batch")


def identifier(value):
    check(isinstance(value, str) and str(UUID(value)) == value)
    return value


async def issued_exports(run, codes, *, get, start, pause=asyncio.sleep):
    """Accept only a complete batch from the run-scoped API. Never retry a POST."""
    path = f"/design-runs/{identifier(run)}/exports"
    required = set(codes)
    check(required and len(required) == len(codes))
    existing = await get(path)
    batches = {identifier(row["batch_id"]) for row in existing if row.get("batch_id") is not None}
    if batches:
        # Layout promotion already issued all documents. Reject ambiguous history.
        check(len(batches) == 1)
        batch = batches.pop()
    else:
        created = await start(path)
        check(created["status"] == "processing" and created["design_run_id"] == run
              and created["document_count"] >= len(required))
        batch = identifier(created["batch_id"])

    for attempt in range(64):
        state = await get(f"{path}/batches/{batch}")
        if state["batch_id"] != batch:
            raise ValueError(f"Export batch changed for run {run}, expected batch {batch}")
        if state["failed_codes"] != []:
            failed = state["failed_codes"]
            known = sorted(code for code in required if isinstance(failed, list) and code in failed)
            raise ValueError(f"Export batch {batch} failed for run {run}, "
                             f"requested documents affected {known or 'unknown'}")
        if state["status"] == "completed":
            break
        check(state["status"] == "processing")
        await pause(min(2 ** attempt, 12))
    else:
        raise TimeoutError("Export batch did not finish")

    rows, seen = {}, set()
    for row in await get(f"{path}?batch_id={batch}"):
        code, key = row["document_code"], identifier(row["id"])
        check(row["batch_id"] == batch and code not in rows and key not in seen)
        check(row["file_size_bytes"] > 0 and row["file_format"])
        rows[code] = row
        seen.add(key)
    check(required <= rows.keys())
    return rows
