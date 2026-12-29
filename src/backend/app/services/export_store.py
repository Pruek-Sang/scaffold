"""Private, run-scoped object store on Cloudflare R2 for generated documents.

Separated from the 3D viewer scene store (`scaffold-agy-3d` / `SCAFFOLD_AGY_SCENE_R2`).
Requires its own dedicated bucket and scoped credentials in `SCAFFOLD_AGY_DOCS_R2`.

Rollout modes controlled by `SCAFFOLD_AGY_DOCS_R2_MODE`:
  - `read_only` (default when configured): reads verified R2 objects, writes stay in DB.
  - `dual`: writes to R2, verifies round-trip SHA-256/size, and retains DB BYTEA copy.
  - `r2_primary`: writes to R2, verifies round-trip SHA-256/size, and omits DB BYTEA.

Optional staged group filter `SCAFFOLD_AGY_DOCS_R2_GROUPS`:
  - Empty or `all`: every export format/code is eligible for configured write mode.
  - Comma-separated tokens (e.g. `cad,bim,pdf,xlsx` or specific codes like `FLR-PLAN-DXF,BIM-MODEL`).
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import uuid
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

log = logging.getLogger(__name__)

STORAGE_SCHEMA = "scaffold.export_storage/1"
STORAGE_METADATA_KEY = "_storage"
_FORBIDDEN_BUCKET = "scaffold-agy-3d"
_BUCKET_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$")
_ACCOUNT_RE = re.compile(r"^[0-9a-f]{32}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_MAX_DOCUMENT_BYTES = 128 * 1024 * 1024
_CONFIG_KEYS = ("account_id", "bucket", "access_key_id", "secret_access_key")
_VALID_MODES = frozenset({"read_only", "dual", "r2_primary"})
_GROUP_FORMATS: dict[str, frozenset[str]] = {
    "pdf": frozenset({"pdf"}),
    "xlsx": frozenset({"xlsx"}),
    "excel": frozenset({"xlsx"}),
    "cad": frozenset({"dxf", "zip"}),
    "dxf": frozenset({"dxf", "zip"}),
    "bim": frozenset({"ifc"}),
    "ifc": frozenset({"ifc"}),
}
_PRIVATE_METADATA_KEYS = frozenset({
    STORAGE_METADATA_KEY,
    "r2_bucket",
    "r2_key",
    "r2_endpoint",
    "storage_bucket",
    "storage_key",
    "storage_url",
})


class ExportStorageUnavailableError(RuntimeError):
    """Raised when a single-copy R2 export cannot be read or verified right now."""


@dataclass(frozen=True)
class DocumentRef:
    project_id: str
    design_run_id: str
    export_id: str
    spec_version: int
    document_code: str
    file_format: str
    size_bytes: int
    sha256: str
    key_version: int = 1

    @property
    def object_key(self) -> str:
        """Deterministic private object key bound to full export lineage and content digest."""
        lineage = json.dumps(
            [
                self.key_version,
                self.project_id,
                self.design_run_id,
                self.export_id,
                self.spec_version,
                self.document_code,
                self.file_format,
                self.size_bytes,
                self.sha256,
            ],
            separators=(",", ":"),
        ).encode("utf-8")
        digest = hashlib.sha256(lineage).hexdigest()
        return f"docs/v{self.key_version}/{digest}.bin"

    def to_metadata(self, *, backend: str, state: str = "verified") -> dict[str, Any]:
        """Internal verification record stored in `bim.exports.metadata._storage`.

        Never stores bucket names, account IDs, object URLs, or credentials.
        """
        return {
            "schema": STORAGE_SCHEMA,
            "backend": backend,
            "state": state,
            "project_id": self.project_id,
            "design_run_id": self.design_run_id,
            "export_id": self.export_id,
            "spec_version": self.spec_version,
            "document_code": self.document_code,
            "format": self.file_format,
            "size_bytes": self.size_bytes,
            "sha256": self.sha256,
            "key_version": self.key_version,
        }

    @classmethod
    def from_storage_metadata(
        cls,
        storage: Any,
        *,
        expected_export_id: uuid.UUID | str,
        expected_design_run_id: uuid.UUID | str,
        expected_project_id: uuid.UUID | str,
        expected_format: str | None = None,
        expected_size_bytes: int | None = None,
        min_bytes: int = 100,
    ) -> DocumentRef | None:
        """Validate internal storage metadata and bind strictly to the target Export row."""
        if not isinstance(storage, dict):
            return None
        if storage.get("schema") != STORAGE_SCHEMA:
            return None
        if storage.get("state") != "verified":
            return None
        if storage.get("backend") not in {"r2", "dual"}:
            return None
        export_id = str(storage.get("export_id") or "")
        run_id = str(storage.get("design_run_id") or "")
        project_id = str(storage.get("project_id") or "")
        if (
            export_id != str(expected_export_id)
            or run_id != str(expected_design_run_id)
            or project_id != str(expected_project_id)
        ):
            return None
        file_format = str(storage.get("format") or "").strip().lower()
        if not file_format or (expected_format is not None and file_format != expected_format.strip().lower()):
            return None
        doc_code = str(storage.get("document_code") or "").strip()
        if not doc_code:
            return None
        sha256 = str(storage.get("sha256") or "")
        if not _SHA256_RE.fullmatch(sha256):
            return None
        size_bytes = storage.get("size_bytes")
        if type(size_bytes) is not int or size_bytes <= min_bytes or size_bytes > _MAX_DOCUMENT_BYTES:
            return None
        if expected_size_bytes is not None and expected_size_bytes != size_bytes:
            return None
        spec_version = storage.get("spec_version")
        key_version = storage.get("key_version", 1)
        if type(spec_version) is not int or spec_version < 0 or type(key_version) is not int or key_version < 1:
            return None
        return cls(
            project_id=project_id,
            design_run_id=run_id,
            export_id=export_id,
            spec_version=spec_version,
            document_code=doc_code,
            file_format=file_format,
            size_bytes=size_bytes,
            sha256=sha256,
            key_version=key_version,
        )


def _parse_config(raw: str) -> tuple[str, str, str, str]:
    values = json.loads(raw)
    if not isinstance(values, dict):
        raise ValueError("Document R2 secret must be a JSON object")
    missing = [key for key in _CONFIG_KEYS if not values.get(key)]
    if missing:
        # Field names only. Never put a value from the secret in a message.
        raise ValueError("Document R2 secret is missing " + ", ".join(missing))
    account = values.get("account_id")
    bucket = values.get("bucket")
    access_key = values.get("access_key_id")
    secret_key = values.get("secret_access_key")
    if (
        not isinstance(account, str)
        or not _ACCOUNT_RE.fullmatch(account)
        or not isinstance(bucket, str)
        or not _BUCKET_RE.fullmatch(bucket)
        or bucket == _FORBIDDEN_BUCKET
        or not isinstance(access_key, str)
        or not access_key.strip()
        or not isinstance(secret_key, str)
        or not secret_key.strip()
    ):
        raise ValueError("Invalid document R2 store configuration")
    return account, bucket, access_key.strip(), secret_key.strip()


def store_database() -> str:
    """Name the one database whose gateway may use the private stores."""
    return os.environ.get("SCAFFOLD_STORE_DATABASE") or "scaffold_agy_test"


def configured() -> bool:
    """Only the isolated AGY gateway with a dedicated document R2 secret may call R2."""
    raw = os.environ.get("SCAFFOLD_AGY_DOCS_R2", "")
    if not raw:
        return False
    try:
        if make_url(os.environ.get("DATABASE_URL", "")).database != store_database():
            return False
    except (ArgumentError, ValueError, TypeError):
        return False
    try:
        _parse_config(raw)
        return True
    except json.JSONDecodeError:
        log.error("Document R2 store is off: secret is not valid JSON")
    except (ValueError, TypeError) as exc:
        log.error("Document R2 store is off: %s", exc)
    return False


def write_mode() -> str:
    """Return active rollout mode (`read_only`, `dual`, or `r2_primary`)."""
    if not configured():
        return "read_only"
    mode = os.environ.get("SCAFFOLD_AGY_DOCS_R2_MODE", "read_only").strip().lower()
    return mode if mode in _VALID_MODES else "read_only"


def group_enabled(doc_code: str, file_format: str) -> bool:
    """Support staged activation by document code or format group."""
    raw = os.environ.get("SCAFFOLD_AGY_DOCS_R2_GROUPS", "").strip()
    if not raw or raw.lower() == "all":
        return True
    tokens = {part.strip().lower() for part in raw.split(",") if part.strip()}
    if not tokens:
        return True
    if doc_code.strip().lower() in tokens:
        return True
    fmt = file_format.strip().lower()
    if fmt in tokens:
        return True
    for token in tokens:
        if fmt in _GROUP_FORMATS.get(token, frozenset()):
            return True
    return False


def should_write_r2(doc_code: str, file_format: str) -> str | None:
    """Return `'dual'` or `'r2_primary'` when R2 write is active for this file, else `None`."""
    mode = write_mode()
    if mode not in {"dual", "r2_primary"}:
        return None
    return mode if group_enabled(doc_code, file_format) else None


def sanitize_public_export_metadata(metadata: Any) -> dict[str, Any]:
    """Strip internal storage locators before exposing export metadata on API responses."""
    if not isinstance(metadata, dict):
        return {}
    return {
        key: value
        for key, value in metadata.items()
        if key not in _PRIVATE_METADATA_KEYS and not str(key).startswith("_")
    }


@lru_cache(maxsize=1)
def _client_and_bucket() -> tuple[Any, str]:
    import boto3
    from botocore.config import Config

    account, bucket, access_key, secret_key = _parse_config(os.environ["SCAFFOLD_AGY_DOCS_R2"])
    client = boto3.client(
        "s3",
        endpoint_url=f"https://{account}.r2.cloudflarestorage.com",
        region_name="auto",
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(
            signature_version="s3v4",
            connect_timeout=3,
            read_timeout=15,
            retries={"total_max_attempts": 1},
            s3={"addressing_style": "path"},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )
    return client, bucket


def clear_client_cache() -> None:
    """Reset cached S3 client (used in unit tests when env config rotates)."""
    _client_and_bucket.cache_clear()


def write_document(
    *,
    project_id: uuid.UUID,
    design_run_id: uuid.UUID,
    export_id: uuid.UUID,
    spec_version: int,
    document_code: str,
    file_format: str,
    content: bytes,
    content_type: str,
    backend: str,
) -> dict[str, Any] | None:
    """Upload document bytes to private R2 and verify round-trip metadata before returning verified state."""
    if not content or len(content) > _MAX_DOCUMENT_BYTES:
        return None
    digest = hashlib.sha256(content).hexdigest()
    ref = DocumentRef(
        project_id=str(project_id),
        design_run_id=str(design_run_id),
        export_id=str(export_id),
        spec_version=int(spec_version),
        document_code=document_code,
        file_format=file_format.strip().lower(),
        size_bytes=len(content),
        sha256=digest,
    )
    expected_meta = {
        "sha256": digest,
        "export_id": ref.export_id,
        "design_run_id": ref.design_run_id,
        "project_id": ref.project_id,
        "document_code": ref.document_code,
    }
    try:
        client, bucket = _client_and_bucket()
        client.put_object(
            Bucket=bucket,
            Key=ref.object_key,
            Body=content,
            ContentType=content_type,
            CacheControl="private, no-store",
            Metadata=expected_meta,
        )
        head = client.head_object(Bucket=bucket, Key=ref.object_key)
        head_meta = head.get("Metadata") or {}
        if head.get("ContentLength") != len(content):
            return None
        if any(head_meta.get(k) != v for k, v in expected_meta.items()):
            return None
        return ref.to_metadata(backend=backend, state="verified")
    except Exception as exc:
        log.warning("Document R2 write failed (%s)", type(exc).__name__)
        return None


def read_document(ref: DocumentRef) -> bytes | None:
    """Read and cryptographically verify a document from R2.

    Returns bytes on verified match, None on missing/corrupt object, or raises
    `ExportStorageUnavailableError` when storage cannot be reached.
    """
    if not configured():
        raise ExportStorageUnavailableError("Document R2 store is not configured")
    try:
        client, bucket = _client_and_bucket()
        response = client.get_object(Bucket=bucket, Key=ref.object_key)
        stream = response["Body"]
        try:
            body = stream.read(ref.size_bytes + 1)
        finally:
            stream.close()
    except Exception as exc:
        details = getattr(exc, "response", None)
        if isinstance(details, dict) and details.get("Error", {}).get("Code") == "NoSuchKey":
            return None
        log.warning("Document R2 read unavailable (%s)", type(exc).__name__)
        raise ExportStorageUnavailableError("Document R2 storage temporarily unavailable") from exc

    if len(body) != ref.size_bytes or response.get("ContentLength") != ref.size_bytes:
        return None
    meta = response.get("Metadata") or {}
    if (
        meta.get("sha256") != ref.sha256
        or meta.get("export_id") != ref.export_id
        or meta.get("design_run_id") != ref.design_run_id
        or meta.get("project_id") != ref.project_id
        or meta.get("document_code") != ref.document_code
    ):
        return None
    if hashlib.sha256(body).hexdigest() != ref.sha256:
        return None
    return bytes(body)


def verify_fallback_copy(content: bytes | bytearray | memoryview | None, ref: DocumentRef) -> bytes | None:
    """Allow DB fallback copy only when byte length and SHA-256 match the verified R2 record."""
    if content is None:
        return None
    raw = bytes(content)
    if len(raw) != ref.size_bytes:
        return None
    if hashlib.sha256(raw).hexdigest() != ref.sha256:
        return None
    return raw
