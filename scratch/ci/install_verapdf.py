"""Install the independently signature-verified, SHA-pinned veraPDF test tool."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import urllib.request
from xml.etree import ElementTree
import zipfile

VERSION = "1.30.4"
ARCHIVE_SHA256 = "04415ef3f149526a3048b9889723e81320ddf013bd891bcc7f0f297f3eadcc23"
URL = f"https://software.verapdf.org/releases/1.30/verapdf-greenfield-{VERSION}-installer.zip"


def install(directory: Path, archive: Path | None = None) -> Path:
    directory = directory.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    receipt_path = directory / "installation.json"
    tool = directory / "installed" / ("verapdf.bat" if os.name == "nt" else "verapdf")
    if not receipt_path.exists():
        if tool.exists():
            raise RuntimeError("VERAPDF_UNVERIFIED_EXISTING_INSTALLATION")
        if archive is None:
            archive = directory / "installer.zip"
            with urllib.request.urlopen(URL, timeout=120) as response:
                content = response.read()
            archive.write_bytes(content)
        content = archive.read_bytes()
        if sha256(content).hexdigest() != ARCHIVE_SHA256:
            raise RuntimeError("VERAPDF_INSTALLER_SHA256_MISMATCH")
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
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    tool = install(args.directory, args.archive)
    if os.environ.get("GITHUB_ENV"):
        with Path(os.environ["GITHUB_ENV"]).open("a", encoding="utf-8") as output:
            output.write(f"SCAFFOLD_VERAPDF={tool}\n")
    print(json.dumps({"validator": str(tool), "version": VERSION, "installer_sha256": ARCHIVE_SHA256}))


if __name__ == "__main__":
    main()
