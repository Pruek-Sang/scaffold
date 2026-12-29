"""Private, disposable, run-scoped copies of the 3D viewer response on R2."""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import logging
import os
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from app.services.export_store import store_database

log = logging.getLogger(__name__)
_BUCKET = "scaffold-agy-3d"
_MAX_RAW = 48 * 1024 * 1024
_MAX_PACKED = 12 * 1024 * 1024


def configured() -> bool:
    """Only the AGY gateway may use this store. Outside AGY there is no cloud call."""
    if not os.environ.get("SCAFFOLD_AGY_SCENE_R2"):
        return False
    try:
        return make_url(os.environ.get("DATABASE_URL", "")).database == store_database()
    except (ArgumentError, ValueError, TypeError):
        return False


@lru_cache(maxsize=1)
def _client():
    import boto3
    from botocore.config import Config

    values = json.loads(os.environ["SCAFFOLD_AGY_SCENE_R2"])
    account = values["account_id"]
    if not re.fullmatch("[0-9a-f]{32}", account) or not all(
        isinstance(values[key], str) and values[key].strip() for key in ("access_key_id", "secret_access_key")
    ):
        raise ValueError("Invalid scene store configuration")
    return boto3.client(
        "s3", endpoint_url=f"https://{account}.r2.cloudflarestorage.com", region_name="auto",
        aws_access_key_id=values["access_key_id"], aws_secret_access_key=values["secret_access_key"],
        config=Config(signature_version="s3v4", connect_timeout=2, read_timeout=4,
                      retries={"total_max_attempts": 1}, s3={"addressing_style": "path"},
                      request_checksum_calculation="when_required", response_checksum_validation="when_required"),
    )


@dataclass(frozen=True)
class SceneRef:
    project: str
    run: str
    spec: str
    revision: str
    title_version: str

    @classmethod
    def for_run(cls, run: Any, project_name: str, project_code: str) -> SceneRef:
        title = hashlib.sha256(json.dumps([project_name, project_code]).encode()).hexdigest()
        return cls(str(run.project_id), str(run.id), str(run.spec_id), os.getenv("K_REVISION", "local"), title)

    @property
    def key(self) -> str:
        source = json.dumps([self.project, self.run, self.spec, self.revision, self.title_version]).encode()
        return "viewer/v1/" + hashlib.sha256(source).hexdigest() + ".json.gz"

    def matches(self, scene: dict[str, Any]) -> bool:
        lineage = scene["lineage"]
        title = [lineage["project_name"], lineage["project_code"]]
        return (
            hashlib.sha256(json.dumps(title).encode()).hexdigest() == self.title_version
            and scene["schema"] == "scaffold.bim_3d_scene/1" and scene["units"] == "m"
            and scene["project_id"] == self.project and lineage["design_run_id"] == self.run
            and lineage["spec_id"] == self.spec and bool(scene["storeys"]) and bool(scene["surfaces"])
            and not ({"input_snapshot", "calc_results", "boq_items"} & scene.keys())
        )


def read_scene(ref: SceneRef) -> bytes | None:
    """Never serve an unverified body. Missing or unavailable copies are rebuildable."""
    try:
        response = _client().get_object(Bucket=_BUCKET, Key=ref.key)
        stream = response["Body"]
        try:
            packed = stream.read(_MAX_PACKED + 1)
        finally:
            stream.close()
        if len(packed) > _MAX_PACKED or len(packed) != response["ContentLength"]:
            return None
        with gzip.GzipFile(fileobj=io.BytesIO(packed)) as z:
            body = z.read(_MAX_RAW + 1)
        if len(body) > _MAX_RAW or hashlib.sha256(body).hexdigest() != response["Metadata"]["sha256"]:
            return None
        if ref.matches(json.loads(body)):
            return body
    except Exception as exc:
        details = getattr(exc, "response", None)
        if not isinstance(details, dict) or details.get("Error", {}).get("Code") != "NoSuchKey":
            log.warning("3D store read unavailable (%s)", type(exc).__name__)
    return None


def write_scene(ref: SceneRef, body: bytes) -> bool:
    """Upload only serialized viewer JSON. No raw snapshots, IFC, BOQ or other documents."""
    try:
        if len(body) > _MAX_RAW or not ref.matches(json.loads(body)):
            return False
        packed = gzip.compress(body, compresslevel=4, mtime=0)
        if len(packed) > _MAX_PACKED:
            return False
        _client().put_object(
            Bucket=_BUCKET, Key=ref.key, Body=packed, ContentType="application/gzip",
            CacheControl="private, no-store", Metadata={"sha256": hashlib.sha256(body).hexdigest()},
        )
        return True
    except Exception as exc:
        log.warning("3D store write unavailable (%s)", type(exc).__name__)
        return False
