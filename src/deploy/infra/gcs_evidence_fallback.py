"""Verified GCS primary transport for CD evidence.

The existing filename/schema retain compatibility with stored evidence.
CD producers call this directly after size preflight and dedicated WIF auth;
they do not upload a second copy to GitHub Actions storage.

The fallback uploads a single evidence archive and a manifest last. Consumers
will not extract the archive unless the manifest, archive, and every member
hash match. A generation-guarded monthly reservation object prevents parallel
CD jobs from both accepting the same storage budget.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

MIB = 1024 * 1024
GIB = 1024 * MIB
DEFAULT_MAX_RUN_BYTES = 200 * MIB
DEFAULT_MONTHLY_RESERVATION_BYTES = 10 * GIB
DEFAULT_MONTHLY_DOWNLOAD_BYTES = 8 * GIB
SCHEMA_VERSION = "scaffold.gcs-evidence-fallback/1"
STORAGE_USD_PER_GIB_MONTH_UPPER = Decimal("0.05")
EGRESS_USD_PER_GIB_UPPER = Decimal("0.30")
OPERATIONS_USD_MONTHLY_ALLOWANCE = Decimal("0.20")
ESTIMATED_MONTHLY_STOP_USD = Decimal("4.00")


class EvidenceTransportError(RuntimeError):
    """A non-recoverable evidence transport failure."""


class ObjectNotFound(EvidenceTransportError):
    """The requested object does not exist."""


class GenerationMismatch(EvidenceTransportError):
    """An optimistic-concurrency generation guard rejected a write."""


@dataclass(frozen=True)
class StoredObject:
    payload: bytes
    generation: str


class ObjectStore(Protocol):
    def read(self, key: str) -> StoredObject:
        """Read a complete object and its current generation."""

    def write(
        self,
        key: str,
        payload: bytes,
        *,
        if_generation_match: str | int | None = None,
    ) -> str:
        """Write an object, optionally guarded by its current generation."""


def _safe_key(value: str) -> str:
    normalized = value.strip().strip("/")
    if not normalized or normalized.startswith("../") or "/../" in normalized:
        raise EvidenceTransportError(f"Unsafe object key: {value!r}")
    return normalized


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _check_cost_envelope(upload_limit_bytes: int, download_limit_bytes: int) -> str:
    if upload_limit_bytes <= 0 or download_limit_bytes <= 0:
        raise EvidenceTransportError("Evidence monthly limits must be positive")
    estimate = (
        Decimal(upload_limit_bytes) / GIB * STORAGE_USD_PER_GIB_MONTH_UPPER
        + Decimal(download_limit_bytes) / GIB * EGRESS_USD_PER_GIB_UPPER
        + OPERATIONS_USD_MONTHLY_ALLOWANCE
    )
    if estimate >= ESTIMATED_MONTHLY_STOP_USD:
        raise EvidenceTransportError(
            f"Evidence cost envelope ${estimate:.2f} reaches the ${ESTIMATED_MONTHLY_STOP_USD} stop"
        )
    return str(estimate.quantize(Decimal("0.01")))


def _collect_files(source: Path) -> list[Path]:
    root = source.resolve()
    if not root.is_dir():
        raise EvidenceTransportError(f"Evidence source directory is missing: {source}")
    files: list[Path] = []
    for candidate in sorted(root.rglob("*")):
        if not candidate.is_file():
            continue
        try:
            candidate.resolve().relative_to(root)
        except ValueError as error:
            raise EvidenceTransportError(
                f"Evidence source contains a file outside its root: {candidate}"
            ) from error
        files.append(candidate)
    if not files:
        raise EvidenceTransportError(f"Evidence source is empty: {source}")
    return files


def _build_archive(source: Path, archive_path: Path) -> dict[str, Any]:
    root = source.resolve()
    entries: list[dict[str, Any]] = []
    with zipfile.ZipFile(
        archive_path,
        "w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=6,
        strict_timestamps=False,
    ) as archive:
        for path in _collect_files(root):
            relative = path.resolve().relative_to(root).as_posix()
            payload = path.read_bytes()
            member = zipfile.ZipInfo(relative, date_time=(1980, 1, 1, 0, 0, 0))
            member.compress_type = zipfile.ZIP_DEFLATED
            member.external_attr = 0o100644 << 16
            archive.writestr(
                member, payload, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6
            )
            entries.append(
                {
                    "path": relative,
                    "sha256": _sha256(payload),
                    "size_bytes": len(payload),
                }
            )
    archive_payload = archive_path.read_bytes()
    return {
        "archive_sha256": _sha256(archive_payload),
        "archive_size_bytes": len(archive_payload),
        "files": entries,
        "source_size_bytes": sum(int(entry["size_bytes"]) for entry in entries),
    }


def _enforce_payload_cap(archive: dict[str, Any], *, max_run_bytes: int) -> None:
    for label, key in (
        ("source", "source_size_bytes"),
        ("archive", "archive_size_bytes"),
    ):
        size = int(archive[key])
        if size > max_run_bytes:
            raise EvidenceTransportError(
                f"Evidence {label} is {size} bytes; cap is {max_run_bytes} bytes"
            )


def measure_evidence(source: Path, *, max_run_bytes: int) -> dict[str, Any]:
    """Measure source and compressed bytes before either evidence transport.

    GitHub Actions and the fallback must have the same size gate.  This keeps a
    successful primary upload from quietly recreating the quota pressure that
    triggered the fallback in the first place.
    """

    with tempfile.TemporaryDirectory(prefix="scaffold-evidence-measure-") as temporary:
        archive = _build_archive(source, Path(temporary) / "evidence.zip")
    _enforce_payload_cap(archive, max_run_bytes=max_run_bytes)
    archive_size = int(archive["archive_size_bytes"])
    return {
        "archive_sha256": archive["archive_sha256"],
        "archive_size_bytes": archive_size,
        "file_count": len(archive["files"]),
        "source_size_bytes": int(archive["source_size_bytes"]),
        "transport": "preflight",
    }


class LocalObjectStore:
    """Filesystem-backed store used by deterministic unit tests and dry runs."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self._generation_path = self.root / ".generations.json"

    def _path(self, key: str) -> Path:
        key_path = Path(_safe_key(key))
        candidate = (self.root / key_path).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as error:
            raise EvidenceTransportError(f"Unsafe local object key: {key!r}") from error
        return candidate

    def _generations(self) -> dict[str, int]:
        if not self._generation_path.exists():
            return {}
        return json.loads(self._generation_path.read_text(encoding="utf-8"))

    def _save_generations(self, generations: dict[str, int]) -> None:
        temporary = self._generation_path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(generations, sort_keys=True), encoding="utf-8"
        )
        temporary.replace(self._generation_path)

    def read(self, key: str) -> StoredObject:
        path = self._path(key)
        if not path.is_file():
            raise ObjectNotFound(key)
        generation = self._generations().get(_safe_key(key), 1)
        return StoredObject(path.read_bytes(), str(generation))

    def write(
        self,
        key: str,
        payload: bytes,
        *,
        if_generation_match: str | int | None = None,
    ) -> str:
        safe_key = _safe_key(key)
        path = self._path(safe_key)
        generations = self._generations()
        current = generations.get(safe_key, 0)
        if if_generation_match is not None and int(if_generation_match) != current:
            raise GenerationMismatch(safe_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(f"{path.suffix}.tmp")
        temporary.write_bytes(payload)
        temporary.replace(path)
        next_generation = current + 1
        generations[safe_key] = next_generation
        self._save_generations(generations)
        return str(next_generation)


class GoogleCloudStorage:
    """Minimal GCS JSON client using the WIF-authenticated gcloud token."""

    def __init__(self, bucket: str) -> None:
        self.bucket = bucket.strip()
        if not self.bucket:
            raise EvidenceTransportError("GCS evidence fallback bucket is required")
        gcloud = shutil.which("gcloud")
        if not gcloud:
            raise EvidenceTransportError("gcloud CLI is unavailable for GCS evidence fallback")
        token = subprocess.run(
            [gcloud, "auth", "print-access-token"],
            check=False,
            capture_output=True,
            text=True,
        )
        if token.returncode != 0 or not token.stdout.strip():
            raise EvidenceTransportError(
                "Unable to obtain a WIF-authenticated gcloud access token for GCS fallback"
            )
        self._token = token.stdout.strip()

    def _request(
        self,
        url: str,
        *,
        method: str = "GET",
        payload: bytes | None = None,
        content_type: str | None = None,
    ) -> bytes:
        headers = {"Authorization": f"Bearer {self._token}"}
        if content_type:
            headers["Content-Type"] = content_type
        request = urllib.request.Request(
            url,
            data=payload,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code == 404:
                raise ObjectNotFound(url) from error
            if error.code == 412:
                raise GenerationMismatch(url) from error
            detail = error.read().decode("utf-8", errors="replace")[:500]
            raise EvidenceTransportError(
                f"GCS request failed ({error.code}): {detail}"
            ) from error
        except urllib.error.URLError as error:
            raise EvidenceTransportError(f"GCS request failed: {error}") from error

    def _object_url(
        self, key: str, *, download: bool = False, generation: str | None = None
    ) -> str:
        encoded_bucket = urllib.parse.quote(self.bucket, safe="")
        encoded_key = urllib.parse.quote(_safe_key(key), safe="")
        base = "https://storage.googleapis.com/download/storage/v1" if download else "https://storage.googleapis.com/storage/v1"
        parameters = {"alt": "media"} if download else {}
        if generation is not None:
            parameters["generation"] = generation
        suffix = f"?{urllib.parse.urlencode(parameters)}" if parameters else ""
        return f"{base}/b/{encoded_bucket}/o/{encoded_key}{suffix}"

    def read(self, key: str) -> StoredObject:
        metadata = json.loads(self._request(self._object_url(key)).decode("utf-8"))
        generation = str(metadata.get("generation") or "")
        if not generation:
            raise EvidenceTransportError(f"GCS object has no generation: {key}")
        payload = self._request(
            self._object_url(key, download=True, generation=generation)
        )
        return StoredObject(payload, generation)

    def write(
        self,
        key: str,
        payload: bytes,
        *,
        if_generation_match: str | int | None = None,
    ) -> str:
        parameters = {
            "uploadType": "media",
            "name": _safe_key(key),
        }
        if if_generation_match is not None:
            parameters["ifGenerationMatch"] = str(if_generation_match)
        query = urllib.parse.urlencode(parameters)
        bucket = urllib.parse.quote(self.bucket, safe="")
        response = self._request(
            f"https://storage.googleapis.com/upload/storage/v1/b/{bucket}/o?{query}",
            method="POST",
            payload=payload,
            content_type="application/octet-stream",
        )
        generation = str(json.loads(response.decode("utf-8")).get("generation") or "")
        if not generation:
            raise EvidenceTransportError(f"GCS upload returned no generation: {key}")
        return generation


def _reservation_key(reservation_prefix: str, month: str) -> str:
    return f"{_safe_key(reservation_prefix)}/reservations/{month}.json"


def reserve_budget(
    store: ObjectStore,
    *,
    reservation_prefix: str,
    reservation_id: str,
    required_bytes: int,
    monthly_limit_bytes: int,
    month: str,
    phase: str = "committed",
) -> dict[str, Any]:
    """Atomically reserve evidence capacity with a GCS generation guard."""

    if type(required_bytes) is not int or required_bytes <= 0:
        raise EvidenceTransportError("Evidence reservation must be greater than zero")
    if type(monthly_limit_bytes) is not int or monthly_limit_bytes <= 0:
        raise EvidenceTransportError("Evidence monthly cap must be a positive integer")
    if not isinstance(reservation_id, str) or _safe_key(reservation_id) != reservation_id:
        raise EvidenceTransportError("Evidence reservation identity is invalid")
    try:
        canonical_month = datetime.strptime(month, "%Y-%m").strftime("%Y-%m")
    except (TypeError, ValueError) as error:
        raise EvidenceTransportError("Evidence reservation month is invalid") from error
    if canonical_month != month:
        raise EvidenceTransportError("Evidence reservation month must be YYYY-MM")
    if phase not in {"committed", "pending", "settle"}:
        raise EvidenceTransportError("Invalid evidence reservation phase")
    if required_bytes > monthly_limit_bytes:
        raise EvidenceTransportError(
            f"Evidence needs {required_bytes} bytes but monthly cap is {monthly_limit_bytes}"
        )
    lock_key = _reservation_key(reservation_prefix, month)
    for _attempt in range(8):
        try:
            existing = store.read(lock_key)
        except ObjectNotFound:
            state = {
                "schema": SCHEMA_VERSION,
                "month": month,
                "monthly_limit_bytes": monthly_limit_bytes,
                "reservations": {},
                "reserved_bytes": 0,
            }
            generation: str | int = 0
        else:
            try:
                state = json.loads(existing.payload.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                raise EvidenceTransportError(
                    f"GCS reservation lock is unreadable: {lock_key}"
                ) from error
            if (not isinstance(state, dict) or state.get("schema") != SCHEMA_VERSION
                    or state.get("month") != month):
                raise EvidenceTransportError(
                    f"GCS reservation lock has an incompatible schema: {lock_key}"
                )
            generation = existing.generation
        reservations = state.get("reservations")
        if not isinstance(reservations, dict):
            raise EvidenceTransportError(f"GCS reservation lock is malformed: {lock_key}")
        if (type(state.get("monthly_limit_bytes")) is not int
                or state["monthly_limit_bytes"] != monthly_limit_bytes):
            raise EvidenceTransportError(f"GCS reservation lock monthly cap changed: {lock_key}")
        for identity, size in reservations.items():
            if (not isinstance(identity, str) or _safe_key(identity) != identity
                    or type(size) is not int or size <= 0):
                raise EvidenceTransportError(f"GCS reservation lock has an invalid entry: {lock_key}")
        reserved = sum(reservations.values())
        if (type(state.get("reserved_bytes")) is not int or state["reserved_bytes"] != reserved
                or reserved > monthly_limit_bytes):
            raise EvidenceTransportError(f"GCS reservation lock total is invalid: {lock_key}")
        ceilings = state.get("preflight_ceilings", {})
        pending = state.get("pending_reservations", [])
        if (not isinstance(ceilings, dict) or not isinstance(pending, list)
                or any(not isinstance(identity, str) for identity in pending)
                or len(set(pending)) != len(pending)
                or any(identity not in ceilings for identity in pending)):
            raise EvidenceTransportError(f"Invalid preflight ledger: {lock_key}")
        for identity, ceiling in ceilings.items():
            if (identity not in reservations or type(ceiling) is not int
                    or ceiling < reservations[identity]
                    or (identity in pending and ceiling != reservations[identity])):
                raise EvidenceTransportError(f"Invalid preflight ceiling: {lock_key}")
        previous = reservations.get(reservation_id)
        settling = phase == "settle" and reservation_id in pending
        if phase == "settle" and reservation_id not in ceilings:
            raise EvidenceTransportError("Evidence upload has no early budget reservation")
        if previous is not None:
            if settling:
                if required_bytes > ceilings[reservation_id]:
                    raise EvidenceTransportError("Evidence exceeds its early reservation ceiling")
                reservations[reservation_id] = required_bytes
                pending.remove(reservation_id)
                reserved += required_bytes-previous
            elif previous != required_bytes:
                raise EvidenceTransportError(
                    f"Reservation {reservation_id} was already created with a different size"
                )
            else:
                return state
        elif reserved + required_bytes > monthly_limit_bytes:
            raise EvidenceTransportError(
                "GCS evidence reservation would exceed the configured monthly cap: "
                f"reserved={reserved}, requested={required_bytes}, cap={monthly_limit_bytes}"
            )
        else:
            reservations[reservation_id] = required_bytes
            reserved += required_bytes
            if phase == "pending":
                ceilings[reservation_id] = required_bytes
                pending.append(reservation_id)
        state["preflight_ceilings"] = ceilings
        state["pending_reservations"] = pending
        state["reserved_bytes"] = reserved
        state["updated_at_utc"] = datetime.now(UTC).isoformat()
        try:
            store.write(
                lock_key,
                json.dumps(state, sort_keys=True, separators=(",", ":")).encode("utf-8"),
                if_generation_match=generation,
            )
            return state
        except GenerationMismatch:
            continue
    raise EvidenceTransportError(
        "Unable to reserve GCS evidence budget after concurrent updates"
    )


def upload_evidence(
    store: ObjectStore,
    *,
    source: Path,
    object_prefix: str,
    reservation_prefix: str,
    reservation_id: str,
    max_run_bytes: int,
    monthly_limit_bytes: int,
    month: str,
    require_preflight: bool = False,
) -> dict[str, Any]:
    """Archive, reserve, then upload evidence with a manifest-last commit."""

    cost_envelope_usd = _check_cost_envelope(
        monthly_limit_bytes, DEFAULT_MONTHLY_DOWNLOAD_BYTES
    )
    with tempfile.TemporaryDirectory(prefix="scaffold-gcs-evidence-") as temporary:
        archive_path = Path(temporary) / "evidence.zip"
        archive = _build_archive(source, archive_path)
        _enforce_payload_cap(archive, max_run_bytes=max_run_bytes)
        archive_size = int(archive["archive_size_bytes"])
        reservation = reserve_budget(
            store,
            reservation_prefix=reservation_prefix,
            reservation_id=reservation_id,
            required_bytes=archive_size,
            monthly_limit_bytes=monthly_limit_bytes,
            month=month,
            phase="settle" if require_preflight else "committed",
        )
        prefix = _safe_key(object_prefix)
        evidence_key = f"{prefix}/evidence.zip"
        manifest_key = f"{prefix}/manifest.json"
        archive_payload = archive_path.read_bytes()
        try:
            archive_generation = store.write(
                evidence_key, archive_payload, if_generation_match=0
            )
        except GenerationMismatch:
            existing_archive = store.read(evidence_key)
            if _sha256(existing_archive.payload) != archive["archive_sha256"]:
                raise EvidenceTransportError(
                    "Existing evidence archive differs from this immutable run payload"
                )
            archive_generation = existing_archive.generation
        manifest = {
            "schema": SCHEMA_VERSION,
            "transport": "gcs_fallback",
            "created_at_utc": datetime.now(UTC).isoformat(),
            "object_prefix": prefix,
            "evidence_object": evidence_key,
            "evidence_generation": archive_generation,
            "reservation": {
                "id": reservation_id,
                "month": month,
                "reserved_bytes": archive_size,
                "monthly_limit_bytes": monthly_limit_bytes,
                "lock_reserved_bytes": int(reservation["reserved_bytes"]),
            },
            **archive,
        }
        manifest_payload = json.dumps(
            manifest, indent=2, sort_keys=True
        ).encode("utf-8")
        try:
            manifest_generation = store.write(
                manifest_key, manifest_payload, if_generation_match=0
            )
        except GenerationMismatch:
            existing_manifest = store.read(manifest_key)
            try:
                committed = json.loads(existing_manifest.payload.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                raise EvidenceTransportError(
                    "Existing evidence manifest is unreadable"
                ) from error
            if (
                committed.get("schema") != SCHEMA_VERSION
                or committed.get("object_prefix") != prefix
                or committed.get("archive_sha256") != archive["archive_sha256"]
                or committed.get("evidence_generation") != archive_generation
            ):
                raise EvidenceTransportError(
                    "Existing evidence manifest differs from this immutable run payload"
                )
            manifest_generation = existing_manifest.generation
        return {
            "archive_sha256": archive["archive_sha256"],
            "archive_size_bytes": archive_size,
            "manifest_generation": manifest_generation,
            "manifest_object": manifest_key,
            "object_prefix": prefix,
            "transport": "gcs_fallback",
            "cost_envelope_usd": cost_envelope_usd,
        }


def download_evidence(
    store: ObjectStore,
    *,
    object_prefix: str,
    destination: Path,
    reservation_prefix: str,
    reservation_id: str,
    month: str,
    monthly_download_limit_bytes: int = DEFAULT_MONTHLY_DOWNLOAD_BYTES,
) -> dict[str, Any]:
    """Fetch, verify, and safely expand a manifest-committed evidence archive."""

    cost_envelope_usd = _check_cost_envelope(
        DEFAULT_MONTHLY_RESERVATION_BYTES, monthly_download_limit_bytes
    )
    prefix = _safe_key(object_prefix)
    manifest_key = f"{prefix}/manifest.json"
    manifest_object = store.read(manifest_key)
    try:
        manifest = json.loads(manifest_object.payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise EvidenceTransportError(f"GCS evidence manifest is unreadable: {manifest_key}") from error
    if (
        manifest.get("schema") != SCHEMA_VERSION
        or manifest.get("transport") != "gcs_fallback"
        or manifest.get("object_prefix") != prefix
    ):
        raise EvidenceTransportError(f"GCS evidence manifest is not a valid fallback record: {manifest_key}")
    archive_key = str(manifest.get("evidence_object") or "")
    if archive_key != f"{prefix}/evidence.zip":
        raise EvidenceTransportError("GCS evidence manifest points outside its expected prefix")
    archive_size = int(manifest.get("archive_size_bytes") or 0)
    egress_reservation = reserve_budget(
        store,
        reservation_prefix=f"{_safe_key(reservation_prefix)}/downloads",
        reservation_id=reservation_id,
        required_bytes=archive_size,
        monthly_limit_bytes=monthly_download_limit_bytes,
        month=month,
    )
    archive_object = store.read(archive_key)
    archive_payload = archive_object.payload
    if _sha256(archive_payload) != manifest.get("archive_sha256"):
        raise EvidenceTransportError("GCS evidence archive SHA-256 does not match its manifest")
    if archive_object.generation != str(manifest.get("evidence_generation") or ""):
        raise EvidenceTransportError("GCS evidence archive generation does not match its manifest")
    if len(archive_payload) != int(manifest.get("archive_size_bytes") or -1):
        raise EvidenceTransportError("GCS evidence archive size does not match its manifest")
    destination_root = destination.resolve()
    destination_root.mkdir(parents=True, exist_ok=True)
    expected_files = {
        str(item["path"]): item
        for item in manifest.get("files", [])
        if isinstance(item, dict) and item.get("path")
    }
    with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as temporary:
        temporary.write(archive_payload)
        archive_path = Path(temporary.name)
    try:
        with zipfile.ZipFile(archive_path) as archive:
            archive_names = {
                member.filename
                for member in archive.infolist()
                if not member.is_dir()
            }
            if archive_names != set(expected_files):
                raise EvidenceTransportError("GCS evidence archive members differ from its manifest")
            for member in archive.infolist():
                if member.is_dir():
                    continue
                target = (destination_root / member.filename).resolve()
                try:
                    target.relative_to(destination_root)
                except ValueError as error:
                    raise EvidenceTransportError(
                        f"GCS evidence archive has an unsafe member: {member.filename}"
                    ) from error
                payload = archive.read(member)
                expected = expected_files[member.filename]
                if (
                    len(payload) != int(expected["size_bytes"])
                    or _sha256(payload) != expected["sha256"]
                ):
                    raise EvidenceTransportError(
                        f"GCS evidence member hash mismatch: {member.filename}"
                    )
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(payload)
    finally:
        archive_path.unlink(missing_ok=True)
    return {
        "archive_sha256": manifest["archive_sha256"],
        "file_count": len(expected_files),
        "manifest_generation": manifest_object.generation,
        "manifest_sha256": _sha256(manifest_object.payload),
        "manifest_object": manifest_key,
        "object_prefix": prefix,
        "reservation": manifest.get("reservation", {}),
        "transport": "gcs_fallback",
        "download_reservation": {
            "id": reservation_id,
            "month": month,
            "reserved_bytes": archive_size,
            "lock_reserved_bytes": int(egress_reservation["reserved_bytes"]),
        },
        "cost_envelope_usd": cost_envelope_usd,
    }


def _store_from_args(arguments: argparse.Namespace) -> ObjectStore:
    if arguments.local_root:
        return LocalObjectStore(Path(arguments.local_root))
    bucket = os.environ.get("GCS_EVIDENCE_FALLBACK_BUCKET", "")
    if not bucket:
        raise EvidenceTransportError(
            "GCS_EVIDENCE_FALLBACK_BUCKET is required for GCS-primary evidence transport"
        )
    return GoogleCloudStorage(bucket)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--local-root",
        help="Filesystem-backed object store for tests only; never set in CD.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    upload = subparsers.add_parser("upload")
    upload.add_argument("--source", type=Path, required=True)
    upload.add_argument("--object-prefix", required=True)
    upload.add_argument("--reservation-prefix", required=True)
    upload.add_argument("--reservation-id", required=True)
    upload.add_argument("--month", default=datetime.now(UTC).strftime("%Y-%m"))
    upload.add_argument("--max-run-bytes", type=int, default=DEFAULT_MAX_RUN_BYTES)
    upload.add_argument("--require-preflight", action="store_true")
    upload.add_argument(
        "--monthly-reservation-bytes",
        type=int,
        default=DEFAULT_MONTHLY_RESERVATION_BYTES,
    )

    measure = subparsers.add_parser("measure")
    measure.add_argument("--source", type=Path, required=True)
    measure.add_argument("--max-run-bytes", type=int, default=DEFAULT_MAX_RUN_BYTES)

    reserve = subparsers.add_parser("reserve")
    reserve.add_argument("--reservation-prefix", required=True)
    reserve.add_argument("--reservation-id", required=True)
    reserve.add_argument("--month", default=datetime.now(UTC).strftime("%Y-%m"))
    reserve.add_argument("--max-run-bytes", type=int, default=DEFAULT_MAX_RUN_BYTES)
    reserve.add_argument("--monthly-reservation-bytes", type=int, default=DEFAULT_MONTHLY_RESERVATION_BYTES)

    download = subparsers.add_parser("download")
    download.add_argument("--object-prefix", required=True)
    download.add_argument("--destination", type=Path, required=True)
    download.add_argument("--reservation-prefix", required=True)
    download.add_argument("--reservation-id", required=True)
    download.add_argument("--month", default=datetime.now(UTC).strftime("%Y-%m"))
    download.add_argument(
        "--monthly-download-bytes", type=int, default=DEFAULT_MONTHLY_DOWNLOAD_BYTES
    )
    download.add_argument(
        "--receipt-path",
        type=Path,
        help="Write the verified fallback transport receipt after extraction.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "measure":
            result = measure_evidence(
                arguments.source,
                max_run_bytes=arguments.max_run_bytes,
            )
        else:
            store = _store_from_args(arguments)
            if arguments.command == "reserve":
                envelope = _check_cost_envelope(arguments.monthly_reservation_bytes,
                                               DEFAULT_MONTHLY_DOWNLOAD_BYTES)
                result = reserve_budget(store, reservation_prefix=arguments.reservation_prefix,
                    reservation_id=arguments.reservation_id, required_bytes=arguments.max_run_bytes,
                    monthly_limit_bytes=arguments.monthly_reservation_bytes, month=arguments.month,
                    phase="pending")
                result = {**result, "cost_envelope_usd": envelope}
            elif arguments.command == "upload":
                result = upload_evidence(
                    store,
                    source=arguments.source,
                    object_prefix=arguments.object_prefix,
                    reservation_prefix=arguments.reservation_prefix,
                    reservation_id=arguments.reservation_id,
                    max_run_bytes=arguments.max_run_bytes,
                    monthly_limit_bytes=arguments.monthly_reservation_bytes,
                    month=arguments.month,
                    require_preflight=arguments.require_preflight,
                )
            else:
                result = download_evidence(
                    store,
                    object_prefix=arguments.object_prefix,
                    destination=arguments.destination,
                    reservation_prefix=arguments.reservation_prefix,
                    reservation_id=arguments.reservation_id,
                    month=arguments.month,
                    monthly_download_limit_bytes=arguments.monthly_download_bytes,
                )
                if arguments.receipt_path:
                    receipt_path = arguments.receipt_path.resolve()
                    receipt_path.parent.mkdir(parents=True, exist_ok=True)
                    receipt_path.write_text(
                        json.dumps(result, indent=2, sort_keys=True),
                        encoding="utf-8",
                    )
    except EvidenceTransportError as error:
        print(f"::error::{error}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
