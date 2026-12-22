"""Deploy an existing AGY environment only. Never bootstraps, migrates or seeds a DB."""

import json
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import release as cd

REPO = "Pruek-Sang/scaffold"
WORKFLOW = ".github/workflows/scaffold.yml"
SITE = "https://scaffold-web-portal-rc5mtgajza-as.a.run.app"


def read(*args):
    return subprocess.check_output(args, text=True, timeout=180).strip()


def check_dispatch():
    env = os.environ
    sha = env["SOURCE_SHA"]
    event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text())
    flags = event["inputs"]
    cd.require(
        cd.agy_test() and env["RELEASE_MODE"] == "preview"
        and env["DEPLOY_PRODUCTION"] == "false"
        and env["GITHUB_EVENT_NAME"] == "workflow_dispatch"
        and env["GITHUB_REPOSITORY"] == REPO and env["GITHUB_REF"] == "refs/heads/main"
        and env["GITHUB_WORKFLOW_REF"] == f"{REPO}/{WORKFLOW}@refs/heads/main"
        and env["RUNNER_ENVIRONMENT"] == "github-hosted"
        and env["RELEASE_BUILD"] == env["GITHUB_RUN_ID"] + "-" + env["GITHUB_RUN_ATTEMPT"]
        and flags["mode"] == "preview"
        and all(str(flags[key]).lower() == "true" for key in ("agy_test", "confirm_production"))
        and sha == env["GITHUB_SHA"] == read("git", "rev-parse", "HEAD")
        and sha == read("gh", "api", f"repos/{REPO}/commits/main", "--jq", ".sha"),
        "Only a confirmed isolated preview on current main is permitted",
    )


def check_baseline(old, urls):
    cd.require(urls[cd.GATEWAY] == cd.API and urls[cd.WEB] == SITE, "Unexpected website")
    tags = {old[name].removeprefix(name + "-") for name in cd.ORDER}
    cd.require(len(tags) == 1, "Mixed releases")
    match = re.fullmatch(r"(?:gh|qa)-([1-9]\d*)-([1-9]\d*)", tags.pop())
    if not match:
        raise RuntimeError("Unknown baseline")
    for name in (cd.GATEWAY, cd.RAG):
        revision = cd.cloud("run", "revisions", "describe", old[name])
        cd.verify_bindings(name, revision["spec"]["containers"][0])
    cd.require(b"<title>[AGY TEST] SCAFFOLD" in cd.fetch(SITE + "/"), "AGY site required")
    prior = json.loads(read("gh", "api", f"repos/{REPO}/actions/runs/{match[1]}/attempts/{match[2]}"))
    cd.require(prior["event"] == "workflow_dispatch" and prior["path"] == WORKFLOW
               and prior["head_branch"] == "main", "Unknown previous deployment")
    base = prior["head_sha"]
    cd.require(re.fullmatch("[0-9a-f]{40}", base), "Unexpected previous SHA")
    read("git", "merge-base", "--is-ancestor", base, "HEAD")
    cd.require(not read("git", "diff", "--name-only", base, "HEAD", "--",
                        "src/database", "src/deploy/cloudbuild/migrate.py",
                        "src/deploy/cloudbuild/Dockerfile.migrate"),
               "Database changes require a full deployment")


def publish(name):
    prefix = f"{cd.REGISTRY}/{name}"
    image = f"{prefix}:qa-{os.environ['RELEASE_BUILD']}"
    read("docker", "tag", f"{name}:preview", image)
    read("docker", "push", image)
    digests = json.loads(read("docker", "image", "inspect", "--format", "{{json .RepoDigests}}", image))
    digest, = [d for d in digests if re.fullmatch(re.escape(prefix) + r"@sha256:[a-f0-9]{64}", d)]
    return digest


def main():
    check_dispatch()
    services = {name: cd.service(name) for name in cd.ORDER}
    old = {name: cd.active(s) for name, s in services.items()}
    urls = {name: s["status"]["url"] for name, s in services.items()}
    check_baseline(old, urls)
    for name in cd.ORDER:
        cd.probe(name, urls[name])
    with ThreadPoolExecutor(max_workers=3) as pool:
        refs = dict(zip(cd.ORDER, pool.map(publish, cd.ORDER), strict=True))
    tag = "qa-" + os.environ["RELEASE_BUILD"]
    staged = []
    try:
        new = {}
        for name in cd.ORDER:
            staged.append(name)
            revision, url = cd.candidate(name, refs[name], tag, old[name])
            if name == cd.WEB:
                cd.require(b"<title>[AGY TEST] SCAFFOLD" in cd.fetch(url + "/"), "Missing AGY marker")
            new[name] = revision
        check_dispatch()
        check_baseline(old, urls)
        cd.promote(old, new, urls)
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a") as summary:
            print(f"AGY preview {tag} · {os.environ['SOURCE_SHA']} · [Open website]({SITE}/login)", file=summary)
            print("Preliminary only. Check the independent Full and Viewer results separately.", file=summary)
    finally:
        for name in reversed(staged):
            if any(row.get("tag") == tag for row in cd.service(name)["status"]["traffic"]):
                cd.cloud("run", "services", "update-traffic", name, f"--remove-tags={tag}")


if __name__ == "__main__":
    main()
