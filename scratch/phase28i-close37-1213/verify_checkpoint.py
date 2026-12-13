"""Read-only checkpoint audit. Report drift, never apply a patch or reset local work."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = json.loads((HERE / "checkpoint-49.json").read_bytes())


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode("utf-8").strip()


def check(path, expected):
    candidate = (ROOT / path).resolve()
    return (candidate.is_relative_to(ROOT) and candidate.is_file()
            and sha256(candidate.read_bytes()).hexdigest() == expected)


def main():
    errors = []
    if git("rev-parse", "HEAD") != DATA["base"]:
        errors.append("HEAD")
    if git("branch", "--show-current") != DATA["branch"]:
        errors.append("branch")
    for bucket in ("paths", "checkpoint_config", "evidence"):
        mismatches = [path for path, digest in DATA[bucket].items() if not check(path, digest)]
        print(bucket, "checked", len(DATA[bucket]), "changed or missing", len(mismatches))
        errors.extend(mismatches)
    patch = HERE / "checkpoint-49.patch"
    if not check(patch.relative_to(ROOT), DATA["patch_sha256"]):
        errors.append("checkpoint patch")
    elif not errors:
        subprocess.run(
            ["git", "apply", "--reverse", "--check", "--whitespace=nowarn", "-"],
            input=patch.read_bytes(), cwd=ROOT, check=True,
        )
    for group in ("issueall2", "issueroofs"):
        outputs = [p for p in DATA["evidence"] if f"/{group}/" in p and p.endswith("-sha.json")]
        for rel in outputs:
            if rel in errors:
                continue
            meta = ROOT / rel
            receipt = json.loads(meta.read_bytes())
            files = [p for p in meta.parent.glob(meta.name[:-9]+".*")
                     if p.suffix in (".pdf", ".xlsx", ".ifc")]
            if len(files) != 1 or not check(files[0].relative_to(ROOT), receipt["sha256"]):
                errors.append("export " + rel)
        print(group, "export receipts", len(outputs))
    if errors:
        for e in errors:
            print("REVIEW", e)
        print("Compare changes against the current work. No files were modified.")
        return 1
    print("MATCH - continue in place. Do not reapply the patch.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
