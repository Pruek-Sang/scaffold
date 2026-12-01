"""Exercise archive transport failures ahead of the real validator install."""

from hashlib import sha256
from io import BytesIO

import pytest

from scratch.ci import install_verapdf as setup


@pytest.fixture
def pinned_bytes(monkeypatch):
    content = b"test transport bytes"
    monkeypatch.setattr(setup, "ARCHIVE_SHA256", sha256(content).hexdigest())
    return content


def test_transient_timeout_retries_and_writes_verified_archive(tmp_path, monkeypatch, pinned_bytes):
    attempts = []
    pauses = []

    def urlopen(url, *, timeout):
        attempts.append((url, timeout))
        if len(attempts) == 1:
            raise TimeoutError("test first attempt")
        return BytesIO(pinned_bytes)

    monkeypatch.setattr(setup.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(setup, "sleep", pauses.append)
    target = tmp_path / "artifact" / "installer.zip"
    setup.download_archive(target)
    setup.download_archive(target)
    assert target.read_bytes() == pinned_bytes
    assert attempts == [(setup.URL, 60), (setup.URL, 60)]
    assert pauses == [2]


def test_corrupt_download_fails_without_publishing_or_retrying(tmp_path, monkeypatch, pinned_bytes):
    attempts = []

    def urlopen(url, *, timeout):
        attempts.append((url, timeout))
        return BytesIO(pinned_bytes + b"corrupt")

    monkeypatch.setattr(setup.urllib.request, "urlopen", urlopen)
    target = tmp_path / "installer.zip"
    with pytest.raises(RuntimeError, match="VERAPDF_INSTALLER_SHA256_MISMATCH"):
        setup.download_archive(target)
    assert len(attempts) == 1 and not target.exists()


def test_reused_installation_cannot_accept_corrupt_shared_archive(tmp_path, pinned_bytes):
    target = tmp_path / "installer.zip"
    target.write_bytes(pinned_bytes + b"corrupt")
    existing = tmp_path / "validator"
    existing.mkdir()
    (existing / "installation.json").write_text("{}", encoding="utf-8")
    with pytest.raises(RuntimeError, match="VERAPDF_INSTALLER_SHA256_MISMATCH"):
        setup.install(existing, target)
