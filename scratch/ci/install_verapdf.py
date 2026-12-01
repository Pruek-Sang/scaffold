"""Install the independently signature-verified, SHA-pinned veraPDF test tool."""
from __future__ import annotations

import argparse
from hashlib import sha256
from http.client import IncompleteRead
import json
import os
from pathlib import Path
import re
import subprocess
from time import sleep
from urllib.error import HTTPError, URLError
import urllib.request
from xml.etree import ElementTree
import zipfile

VERSION = "1.30.4"
ARCHIVE_SHA256 = "04415ef3f149526a3048b9889723e81320ddf013bd891bcc7f0f297f3eadcc23"
URL = f"https://software.verapdf.org/releases/1.30/verapdf-greenfield-{VERSION}-installer.zip"


def verify_archive(content: bytes) -> None:
    if sha256(content).hexdigest() != ARCHIVE_SHA256:
        raise RuntimeError("VERAPDF_INSTALLER_SHA256_MISMATCH")


def download_archive(path: Path) -> None:
    if path.is_file():
        verify_archive(path.read_bytes())
        return
    for attempt in range(1, 4):
        try:
            with urllib.request.urlopen(URL, timeout=60) as response:
                content = response.read()
        except (TimeoutError, ConnectionError, IncompleteRead, URLError) as error:
            permanent_http_error = isinstance(error, HTTPError) and 400 <= error.code < 500 and error.code not in (408, 429)
            if permanent_http_error or attempt == 3:
                raise
            print(f"veraPDF download attempt {attempt} failed: {error}; retrying", flush=True)
            sleep(2**attempt)
        else:
            verify_archive(content)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            return


def install(directory: Path, archive: Path | None = None) -> Path:
    directory = directory.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    receipt_path = directory / "installation.json"
    tool = directory / "installed" / ("verapdf.bat" if os.name == "nt" else "verapdf")
    if archive is not None:
        verify_archive(archive.read_bytes())
    if not receipt_path.exists():
        if tool.exists():
            raise RuntimeError("VERAPDF_UNVERIFIED_EXISTING_INSTALLATION")
        if archive is None:
            archive = directory / "installer.zip"
            download_archive(archive)
        with zipfile.ZipFile(archive) as package:
            jars = [name for name in package.namelist()
                    if Path(name).name == f"verapdf-izpack-installer-{VERSION}.jar"]
            if len(jars) != 1:
                raise RuntimeError("VERAPDF_INSTALLER_JAR_INVENTORY")
            jar = directory / Path(jars[0]).name
            jar.write_bytes(package.read(jars[0]))
        root = ElementTree.Element("AutomatedInstallation", langpack="eng")
        for kind, identity in (("htmlhello.HTMLHelloPanel", "welcome"),
                               ("target.TargetPanel", "install_dir"),
                               ("packs.PacksPanel", "sdk_pack_select"),
                               ("install.InstallPanel", "install"),
                               ("finish.FinishPanel", "finish")):
            panel = ElementTree.SubElement(root, f"com.izforge.izpack.panels.{kind}", id=identity)
            if identity == "install_dir":
                ElementTree.SubElement(panel, "installpath").text = str(tool.parent)
            if identity == "sdk_pack_select":
                for index, name in enumerate(("veraPDF GUI", "veraPDF CLI", "veraPDF Documentation", "veraPDF Sample Plugins")):
                    ElementTree.SubElement(panel, "pack", index=str(index), name=name,
                                           selected="true" if index == 1 else "false")
        configuration = directory / "auto-install.xml"
        ElementTree.ElementTree(root).write(configuration, encoding="utf-8", xml_declaration=True)
        subprocess.run(["java", "-jar", str(jar), str(configuration)], check=True, timeout=240)
        if not tool.is_file():
            raise RuntimeError("VERAPDF_CLI_NOT_INSTALLED")
        files = {path.relative_to(tool.parent).as_posix(): sha256(path.read_bytes()).hexdigest()
                 for path in tool.parent.rglob("*") if path.is_file()}
        receipt_path.write_text(json.dumps({"version": VERSION, "installer_sha256": ARCHIVE_SHA256,
                                           "url": URL, "files": files}, indent=2), encoding="utf-8")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    if receipt["version"] != VERSION or receipt["installer_sha256"] != ARCHIVE_SHA256 or not receipt["files"]:
        raise RuntimeError("VERAPDF_INSTALLATION_RECEIPT_INVALID")
    for relative, expected in receipt["files"].items():
        path = (tool.parent / relative).resolve()
        if not path.is_relative_to(tool.parent) or sha256(path.read_bytes()).hexdigest() != expected:
            raise RuntimeError(f"VERAPDF_INSTALLED_FILE_CHANGED:{relative}")
    env = dict(os.environ)
    env["JAVA_OPTS"] = env.get("JAVA_OPTS", "") + " -Duser.language=en -Duser.country=US"
    version = subprocess.run([str(tool), "--version"], check=True, capture_output=True,
                             text=True, env=env, timeout=30).stdout
    if not re.search(r"^veraPDF 1\.30\.4\s", version):
        raise RuntimeError(f"VERAPDF_VERSION_MISMATCH:{version}")
    return tool


def main() -> None:
    parser = argparse.ArgumentParser()
    destination = parser.add_mutually_exclusive_group(required=True)
    destination.add_argument("--directory", type=Path)
    destination.add_argument("--download-to", type=Path)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    if args.download_to is not None:
        if args.archive is not None:
            parser.error("--archive is only available with --directory")
        download_archive(args.download_to)
        print(json.dumps({"archive": str(args.download_to), "version": VERSION, "installer_sha256": ARCHIVE_SHA256}))
        return
    tool = install(args.directory, args.archive)
    if os.environ.get("GITHUB_ENV"):
        with Path(os.environ["GITHUB_ENV"]).open("a", encoding="utf-8") as output:
            output.write(f"SCAFFOLD_VERAPDF={tool}\n")
    print(json.dumps({"validator": str(tool), "version": VERSION, "installer_sha256": ARCHIVE_SHA256}))


if __name__ == "__main__":
    main()
