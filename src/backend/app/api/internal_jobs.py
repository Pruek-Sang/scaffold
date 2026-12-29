"""The request that the gateway sends to itself, so the CPU stays on while documents are made."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, ValidationError

from app.core import service_auth
from app.core.config import settings
from app.services import document_jobs

router = APIRouter(tags=["Internal"], include_in_schema=False)

MAX_BODY_BYTES = 1024


class JobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["export", "draft"]
    id: uuid.UUID


@router.post("/internal/jobs")
async def run_job(request: Request) -> StreamingResponse:
    """Work on one stored job. Nothing about the request is trusted before its signature is checked."""
    if not settings.JOB_RUNNER_URL:
        raise HTTPException(status_code=404, detail="Not Found")
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY_BYTES:
            raise HTTPException(status_code=413, detail="Request body too large")
    tokens = request.headers.getlist(service_auth.HEADER)
    if len(tokens) != 1 or not service_auth.verify_job(
            tokens[0], request.method, request.url.path, request.url.query, bytes(body)):
        raise HTTPException(status_code=401, detail="Service authentication required")
    try:
        job = JobRequest.model_validate_json(bytes(body))
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="Unknown job request") from exc
    if not await document_jobs.exists(job.kind, job.id):
        raise HTTPException(status_code=404, detail="Job not found")
    task = document_jobs.start(job.kind, job.id, seconds=settings.JOB_RUNNER_SECONDS)

    async def heartbeat() -> AsyncIterator[bytes]:
        # The task is not tied to this response, so a caller that leaves does not stop the work.
        yield b"\n"
        while not (await asyncio.wait({task}, timeout=document_jobs.HEARTBEAT_SECONDS))[0]:
            yield b"\n"

    return StreamingResponse(heartbeat(), media_type="text/plain", headers={"Cache-Control": "no-store"})
