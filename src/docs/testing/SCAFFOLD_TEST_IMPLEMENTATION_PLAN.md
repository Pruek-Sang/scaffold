# SCAFFOLD — Test Implementation Plan (Verify-First) v2.0

**Document:** `SCAFFOLD_TEST_IMPLEMENTATION_PLAN.md`
**Created:** 2026-05-22
**Status:** LOCKED v2.0 — supersedes the convention/coverage spec's "ready" claims
**Audience:** Cipher (in-repo implementer) + นายท่าน + CD pipeline
**Replaces stale parts of:** `SCAFFOLD_TEST_CANONICAL_AND_COVERAGE.md`
**Core principle:** VERIFY against real code FIRST. Never claim coverage from docs.
**Implementation location:** verification utilities live under `scratch/verify_test_contracts/` per `AGENTS.md`; do not create `scripts/verify/`.

---

## 0. Why v2 Exists (the honest reset)

```
v1 (CANONICAL_AND_COVERAGE) got 7/10 from external review. Five blockers found,
ALL valid:

  B1. STALE mapping — v1 said "16 generators, A6/A7/C4/X2/X3 missing."
      Real exports.py NOW has ~21 codes (those 5 were added since the handoff).
      Root cause: v1 trusted the uploaded handoff (a snapshot) as truth.
      → Truth is the CODE, not any document. Documents go stale. Code doesn't lie.

  B2. MARKERS don't match pytest.ini — v1 invented needs_calc/smoke/llm/a11y/visual.
      Real pytest.ini has: current/future/live/golden_fast/golden_full/
      isolation/evidence/flaky/post_test.

  B3. data-testid UNPROVEN — login-email/doc-row/skip-to-content-link
      don't exist in the frontend yet. Tests written against them WILL fail.

  B4. CODE is EXAMPLE, not implementation — console_network.ts, copy-qa/, a11y/
      don't exist as files; @axe-core/playwright, cspell not installed.

  B5. NOT a real CD gate — v1's "pyramid" wasn't wired into post-deploy jobs
      with fail-on-missing/skip.

THE FIX (this doc):
  - Step 0 VERIFY: scripts that read the REAL code and emit ground truth.
    Cipher runs these FIRST. No human/AI guessing.
  - Then implement against verified reality.
  - Then wire the existing `.github/workflows/ci-cd.yml` post-deploy jobs so
    missing/skipped suites and `NEEDS_EVIDENCE` verdicts fail closed.
  - Coverage is claimed ONLY after a suite runs green in CD against live — never
    from a snippet in a doc.

THE RULE THIS DOC ENFORCES (ChatGPT's words, adopted):
  "Do not claim coverage from documentation snippets."
```

---

## Table of Contents

```
STEP 0 — VERIFY FIRST (run before anything)
  1. The Verification Scripts (5 — one per blocker)
  2. How to Read Their Output

STEP 1 — RECONCILE THE CANON (using verified output)
  3. Regenerate the Generator Mapping
  4. Align the Marker Registry
  5. Classify data-testids (exists vs must-add)

STEP 2 — IMPLEMENT (real files, real deps)
  6. Console/Network Suite
  7. Copy QA Suite
  8. Accessibility Suite

STEP 3 — GATE (real CD, fail-closed)
  9. Post-Deploy Live Workflow
  10. The Golden Guard (fail if missing/skipped)

STEP 4 — PROVE
  11. Evidence & Coverage Ledger (the only place coverage is claimed)
  12. Definition of Done
  13. Glossary
```

---

# STEP 0 — VERIFY FIRST

The antidote to B1/B2/B3. Cipher runs these; the OUTPUT is ground truth, not this doc.

## 1. The Verification Scripts

### 1.1 verify_generators.py — ground truth for the registry (fixes B1)

```python
#!/usr/bin/env python3
# scratch/verify_test_contracts/verify_generators.py
"""Read the REAL generator registry from exports.py and emit ground truth.

Run:  python scratch/verify_test_contracts/verify_generators.py
Out:  scratch/verify_test_contracts/_out/generators.json  + console table

This REPLACES any hand-written mapping. The mapping in any doc is advisory;
THIS output is authoritative. If they differ, the doc is stale — fix the doc.
"""
from __future__ import annotations

import importlib
import inspect
import json
import os
import sys
from pathlib import Path

# Adjust if your layout differs:
BACKEND = Path(__file__).resolve().parents[2] / "src" / "backend"
sys.path.insert(0, str(BACKEND))

OUT = Path(__file__).resolve().parent / "_out"
OUT.mkdir(exist_ok=True)


def discover_registry() -> dict:
    """Import the export service and read its registry.

    We DO NOT hard-code 16 or 21. We read whatever the code actually exposes.
    Adapt the import path / attribute name to the real module.
    """
    # Common patterns — try them in order, fail loudly if none work.
    candidates = [
        ("app.services.exports", "GENERATOR_REGISTRY"),
        ("app.services.exports", "REGISTRY"),
        ("app.services.exports", "DOCUMENT_GENERATORS"),
        ("app.services.exports", "ExportService"),  # class with .registry
    ]
    errors = []
    for module_name, attr in candidates:
        try:
            mod = importlib.import_module(module_name)
            obj = getattr(mod, attr, None)
            if obj is None:
                continue
            # dict-like registry
            if isinstance(obj, dict):
                return {code: _describe(gen) for code, gen in obj.items()}
            # class exposing a registry attribute/property
            if inspect.isclass(obj):
                inst_registry = getattr(obj, "registry", None) or getattr(obj, "REGISTRY", None)
                if isinstance(inst_registry, dict):
                    return {code: _describe(gen) for code, gen in inst_registry.items()}
        except Exception as e:  # noqa: BLE001
            errors.append(f"{module_name}.{attr}: {e}")
    raise SystemExit(
        "Could not locate the generator registry. Tried:\n  " +
        "\n  ".join(f"{m}.{a}" for m, a in candidates) +
        "\nErrors:\n  " + "\n  ".join(errors) +
        "\n→ EDIT this script's `candidates` to match the real module/attr."
    )


def _describe(gen) -> dict:
    name = getattr(gen, "__name__", None) or type(gen).__name__
    fmt = getattr(gen, "format", None) or getattr(gen, "FORMAT", None) or "unknown"
    return {"generator": str(name), "format": str(fmt)}


def main() -> int:
    registry = discover_registry()
    codes = sorted(registry.keys())
    result = {
        "generator_count": len(codes),
        "codes": codes,
        "detail": registry,
    }
    (OUT / "generators.json").write_text(json.dumps(result, indent=2, ensure_ascii=False))

    print(f"REAL generator count: {len(codes)}")
    print("Codes:", ", ".join(codes))
    print(f"→ written to {OUT / 'generators.json'}")

    # Optional drift check vs an expected list passed by env (CI use)
    expected = os.environ.get("EXPECTED_CODES")
    if expected:
        exp = set(c.strip() for c in expected.split(","))
        got = set(codes)
        missing = exp - got
        extra = got - exp
        if missing or extra:
            print(f"DRIFT — missing: {sorted(missing)} | extra: {sorted(extra)}")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

```
WHAT THIS FIXES (B1):
  - No one writes "16" or "21" by hand again.
  - The registry is read from the code. generators.json is the truth.
  - Any doc's mapping table must be regenerated from this (see §3).
  - CI can set EXPECTED_CODES to detect drift (registry changed unexpectedly).

CIPHER ACTION:
  1. Edit `candidates` to match the real module/attr in exports.py.
  2. Run it. Commit generators.json.
  3. Use generators.json wherever a mapping is needed (§3).
```

### 1.2 verify_markers.py — ground truth for pytest markers (fixes B2)

```python
#!/usr/bin/env python3
# scratch/verify_test_contracts/verify_markers.py
"""Read registered pytest markers from pytest.ini/pyproject and report.

Run:  python scratch/verify_test_contracts/verify_markers.py
Tells you which markers EXIST and which a doc REFERENCES but are MISSING.
"""
from __future__ import annotations

import configparser
import json
import re
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2] / "src" / "backend"
OUT = Path(__file__).resolve().parent / "_out"
OUT.mkdir(exist_ok=True)


def read_registered_markers() -> set[str]:
    markers: set[str] = set()

    ini = BACKEND / "pytest.ini"
    if ini.exists():
        cp = configparser.ConfigParser()
        cp.read(ini)
        if cp.has_option("pytest", "markers"):
            for line in cp.get("pytest", "markers").splitlines():
                line = line.strip()
                if line:
                    markers.add(line.split(":")[0].strip())

    pyproject = BACKEND / "pyproject.toml"
    if pyproject.exists():
        text = pyproject.read_text(encoding="utf-8")
        # crude: find markers = [ ... ] under [tool.pytest.ini_options]
        m = re.search(r"markers\s*=\s*\[(.*?)\]", text, re.DOTALL)
        if m:
            for item in re.findall(r'["\']([^"\':]+)', m.group(1)):
                markers.add(item.strip())
    return markers


def markers_used_in_tests() -> set[str]:
    used: set[str] = set()
    for p in BACKEND.rglob("test_*.py"):
        for m in re.findall(r"@pytest\.mark\.([a-z_]+)", p.read_text(encoding="utf-8", errors="ignore")):
            used.add(m)
    return used


def main() -> int:
    registered = read_registered_markers()
    used = markers_used_in_tests()
    missing = used - registered - {"parametrize", "skipif", "skip", "usefixtures", "xfail"}

    result = {
        "registered": sorted(registered),
        "used_in_tests": sorted(used),
        "used_but_unregistered": sorted(missing),
    }
    (OUT / "markers.json").write_text(json.dumps(result, indent=2))
    print("Registered:", ", ".join(sorted(registered)) or "(none)")
    print("Used but UNREGISTERED:", ", ".join(sorted(missing)) or "(none)")
    print(f"→ {OUT / 'markers.json'}")
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
```

```
WHAT THIS FIXES (B2):
  - Stops inventing markers. Shows the REAL registered set + what's used.
  - Decision rule (see §4): reuse existing markers where possible; only ADD
    a marker after this script confirms it's missing AND you register it.

KNOWN REAL MARKERS (per review — verify with the script):
  current, future, live, golden_fast, golden_full, isolation, evidence,
  flaky, post_test
```

### 1.3 verify_testids.sh — ground truth for data-testid (fixes B3)

```bash
#!/usr/bin/env bash
# scratch/verify_test_contracts/verify_testids.sh
# Report which data-testids the contract wants vs which the frontend renders.
#
# Run:  bash scratch/verify_test_contracts/verify_testids.sh
# Reads a contract list, greps the frontend source, classifies EXISTS/MISSING.

set -euo pipefail

FRONTEND_SRC="${FRONTEND_SRC:-src/frontend/src}"
CONTRACT="${CONTRACT:-scratch/verify_test_contracts/testid_contract.txt}"
OUT="scratch/verify_test_contracts/_out"
mkdir -p "$OUT"

if [[ ! -f "$CONTRACT" ]]; then
  echo "Missing contract file: $CONTRACT"
  echo "Create it with one data-testid per line (the values you intend to use)."
  exit 2
fi

echo "testid,status" > "$OUT/testids.csv"
exists=0; missing=0

while IFS= read -r tid; do
  [[ -z "$tid" || "$tid" == \#* ]] && continue
  # Search for data-testid="tid" OR testId="tid" OR 'tid' in source
  if grep -rqE "(data-testid|testID|testId)=[\"']${tid}[\"']" "$FRONTEND_SRC" 2>/dev/null; then
    echo "$tid,EXISTS" >> "$OUT/testids.csv"; exists=$((exists+1))
  else
    echo "$tid,MISSING" >> "$OUT/testids.csv"; missing=$((missing+1))
  fi
done < "$CONTRACT"

echo "testids: $exists EXISTS, $missing MISSING"
echo "→ $OUT/testids.csv"
# Non-zero exit if any missing (so CI/Cipher must address them)
[[ "$missing" -eq 0 ]]
```

```
WHAT THIS FIXES (B3):
  - Proves which testids the FRONTEND actually renders.
  - MISSING ones are NOT usable yet → either add them to the UI, or don't
    write tests against them. No more assuming.

CIPHER ACTION:
  1. Put the intended testids in scratch/verify_test_contracts/testid_contract.txt
     (start from §5's list).
  2. Run the script. Anything MISSING = a frontend task, not a test task.
  3. Tests may only use EXISTS testids (until the UI adds the rest).
```

### 1.4 verify_deps.sh — ground truth for tooling (fixes B4)

```bash
#!/usr/bin/env bash
# scratch/verify_test_contracts/verify_deps.sh
# Confirm the test tooling is actually installed (not just mentioned in a doc).
set -uo pipefail

FRONTEND="${FRONTEND:-src/frontend}"
OUT="scratch/verify_test_contracts/_out"; mkdir -p "$OUT"
fail=0

check_npm () {
  local pkg="$1"
  if (cd "$FRONTEND" && node -e "require.resolve('$pkg')" >/dev/null 2>&1); then
    echo "$pkg,INSTALLED"
  else
    echo "$pkg,MISSING"; fail=1
  fi
}
check_bin () {
  local bin="$1"
  if command -v "$bin" >/dev/null 2>&1 || (cd "$FRONTEND" && npx --no-install "$bin" --version >/dev/null 2>&1); then
    echo "$bin,AVAILABLE"
  else
    echo "$bin,MISSING"; fail=1
  fi
}

{
  echo "tool,status"
  check_npm "@playwright/test"
  check_npm "@axe-core/playwright"
  check_npm "axe-core"
  check_bin "cspell"
} | tee "$OUT/deps.csv"

echo "→ $OUT/deps.csv"
[[ "$fail" -eq 0 ]]
```

```
WHAT THIS FIXES (B4):
  - Confirms @axe-core/playwright, axe-core, cspell are INSTALLED.
  - MISSING → run the install commands (§6-8) before claiming those suites exist.
```

### 1.5 verify_suites_present.sh — ground truth for suite files (fixes B4/B5)

```bash
#!/usr/bin/env bash
# scratch/verify_test_contracts/verify_suites_present.sh
# Confirm the suite FILES exist on disk (not just code blocks in a doc).
set -uo pipefail
OUT="scratch/verify_test_contracts/_out"; mkdir -p "$OUT"
fail=0

required=(
  "src/frontend/e2e/helpers/console_network.ts"
  "src/frontend/e2e/console-network/journey-clean.spec.ts"
  "src/frontend/e2e/copy-qa/helpers/copy_scanner.ts"
  "src/frontend/e2e/copy-qa/copy-qa.spec.ts"
  "src/frontend/e2e/a11y/helpers/axe_audit.ts"
  "src/frontend/e2e/a11y/a11y.spec.ts"
)

echo "file,status" > "$OUT/suites.csv"
for f in "${required[@]}"; do
  if [[ -f "$f" ]]; then echo "$f,PRESENT" >> "$OUT/suites.csv"
  else echo "$f,MISSING" >> "$OUT/suites.csv"; fail=1; fi
done
cat "$OUT/suites.csv"
echo "→ $OUT/suites.csv"
[[ "$fail" -eq 0 ]]
```

```
WHAT THIS FIXES (B4/B5):
  - The golden guard (§10) calls this. If a suite FILE is missing → CD FAILS.
  - This is how "coverage" stops being claimable from a doc snippet:
    no file on disk = no coverage = gate fails.
```

## 2. How to Read Their Output

```
After Cipher runs all 5 (in scratch/verify_test_contracts/_out/):
  generators.json   → the REAL codes (use for §3 mapping)
  markers.json      → registered vs used (use for §4)
  testids.csv       → EXISTS vs MISSING (use for §5)
  deps.csv          → INSTALLED vs MISSING (install before §6-8)
  suites.csv        → PRESENT vs MISSING (golden guard input)

GROUND-TRUTH RULE:
  These five files override every table in every doc, including this one.
  If this doc's §3/§4/§5 disagree with the _out files → the _out files win.
  Regenerate the doc tables from _out, never the reverse.
```

---

# STEP 1 — RECONCILE THE CANON

## 3. Regenerate the Generator Mapping (consume generators.json)

```
DO NOT hand-write the count. After verify_generators.py:

  generator_count = <whatever generators.json says>   # likely ~21 now, not 16

Then build the mapping table from generators.json + DoD codes:

  for each code in generators.json.codes:
      map DoD spec code (A1..X3) ↔ real code
      (A1↔FLR-PLAN-PDF, A6↔<the new A6 code>, etc.)

If A6/A7/C4/X2/X3 are now PRESENT in generators.json:
  → their tier moves from FUTURE → CURRENT or PRODUCT-FIX
  → their tests move from @future → @current (after they pass against real output)
  → the Implementation Guide's tiering for those docs is UPDATED accordingly

⚠ Do not assume the NEW generators are LOD 300. A generator existing ≠ it being
  complete. Run the semantic tests (Detail Spec §9) against their real output to
  decide their true tier. "Exists" and "correct" are different verifications.

CIPHER ACTION:
  - Regenerate the mapping table in CANONICAL doc §1.2/§1.3 from generators.json.
  - For each newly-present generator, run its semantic test; record real tier in
    the Coverage Ledger (§11), not from assumption.
```

## 4. Align the Marker Registry (consume markers.json)

```
DECISION RULE (avoid inventing markers):

  PREFER reusing existing real markers:
    current, future, live, golden_fast, golden_full, isolation, evidence,
    flaky, post_test

  MAP the new suites onto existing markers where sensible:
    console/network clean  → @pytest.mark.live   (it's a live-journey assertion)
                             (TS: tag @live or a Playwright project)
    copy QA (live scan)    → @pytest.mark.live
    a11y                   → ADD @pytest.mark.a11y ONLY IF markers.json says missing
    visual                 → ADD @pytest.mark.visual ONLY IF missing
    post-deploy gating     → @pytest.mark.post_test  (already exists — use it!)

  ADD a marker only when ALL true:
    1. markers.json shows it's not registered
    2. no existing marker fits
    3. you register it in pytest.ini in the SAME change

  NOTE: most new work is FRONTEND (Playwright/TS), which uses tags/projects,
        not pytest markers. Use Playwright `--grep @tag` or projects there.
        pytest markers apply to the BACKEND tests only.

CIPHER ACTION:
  - Run verify_markers.py. For each "used_but_unregistered", either remap to an
    existing marker or register it. Re-run until used_but_unregistered = [].
  - Update CANONICAL §1.6 to list ONLY markers that markers.json confirms.
```

## 5. Classify data-testids (consume testids.csv)

```
The contract list is a WISH until the frontend renders it. testids.csv tells truth.

Build the contract file scratch/verify_test_contracts/testid_contract.txt from the intended set
(the 21 existing + the additions). Run verify_testids.sh. Then:

  EXISTS  → tests may use it now.
  MISSING → it's a FRONTEND TASK. Two honest options:
     (a) add the testid to the UI component, then it becomes EXISTS, OR
     (b) rewrite the test to use an EXISTS testid / role / accessible name.

  NEVER write a test asserting a MISSING testid and call it "coverage."

PRACTICAL FALLBACKS for MISSING testids (so tests aren't blocked):
  login-email        → fall back to input[name="email"] (likely EXISTS)
  login-password     → input[name="password"]
  login-submit       → button[type="submit"]
  doc-row            → if missing, derive from a stable container + text;
                       BUT prefer adding data-testid + data-doc-code (worth it)
  skip-to-content    → if missing, a11y test reports it as a REAL gap to fix
                       (don't fake-pass; a missing skip link IS an a11y finding)

CIPHER ACTION:
  - Produce testid_contract.txt, run the script, commit testids.csv.
  - For each MISSING: file a frontend task OR switch the test to an EXISTS locator.
  - CANONICAL §1.4 must annotate each testid with EXISTS/MUST-ADD from testids.csv.
```

---

# STEP 2 — IMPLEMENT (real files, real deps)

These are the SAME helpers as v1, but now: (a) installed deps, (b) real file paths,
(c) using only verified testids/markers, (d) referenced by the golden guard.

## 6. Console/Network Suite

```
INSTALL (none beyond Playwright — uses built-in events):
   (already have @playwright/test — verify_deps.sh confirms)

FILES TO CREATE (verify_suites_present.sh checks these):
   src/frontend/e2e/helpers/console_network.ts        ← helper (v1 §2.1.2 code)
   src/frontend/e2e/console-network/journey-clean.spec.ts  ← spec (v1 §2.1.3)

IMPLEMENTATION NOTES:
   - Use the v1 helper code as-is (it only uses Playwright built-ins — no missing deps).
   - The spec uses ONLY testids marked EXISTS in testids.csv. For any MISSING,
     use the §5 fallback locator.
   - Tag the spec @live (real marker) — it runs post-deploy.

VERIFY IT'S REAL (not a doc claim):
   cd src/frontend && SCAFFOLD_LIVE_E2E=1 npx playwright test \
     e2e/console-network --grep @live
   → must run + pass against the deployed URL. THEN it counts as coverage.
```

## 7. Copy QA Suite

```
INSTALL:
   cd src/frontend && npm i -D cspell
   # copy_scanner uses Playwright built-ins (no extra runtime dep)

FILES TO CREATE:
   src/frontend/e2e/copy-qa/helpers/copy_scanner.ts   ← v1 §2.2.2 code
   src/frontend/e2e/copy-qa/copy-qa.spec.ts           ← v1 §2.2.3
   cspell.config.yaml                                  ← v1 §2.2.4
   cspell-words.txt                                    ← project terms

IMPLEMENTATION NOTES:
   - Live scan spec tagged @live.
   - cspell runs in PR job (static), not post-deploy.
   - testids: copy scan reads whole page text — minimal testid dependency
     (uses page navigation via EXISTS testids only).

VERIFY:
   cd src/frontend && npx cspell "src/**/*.{ts,tsx}" "src/locales/**/*.json"
   cd src/frontend && SCAFFOLD_LIVE_E2E=1 npx playwright test e2e/copy-qa --grep @live
```

## 8. Accessibility Suite

```
INSTALL:
   cd src/frontend && npm i -D @axe-core/playwright axe-core

FILES TO CREATE:
   src/frontend/e2e/a11y/helpers/axe_audit.ts         ← v1 §2.3.2 code
   src/frontend/e2e/a11y/a11y.spec.ts                 ← v1 §2.3.3

IMPLEMENTATION NOTES:
   - verify_deps.sh must show @axe-core/playwright + axe-core INSTALLED first.
   - Tag specs @a11y (register marker if backend; for Playwright use tag/project).
   - skip-to-content-link: if testids.csv shows MISSING, the keyboard test
     treats it as a REAL a11y finding (report it), not a fake pass.
   - Start gate: serious+critical FAIL; moderate/minor report-only.

VERIFY:
   cd src/frontend && npx playwright test e2e/a11y --grep @a11y
   → run against staging/preview. Violations are real findings, not doc claims.
```

---

# STEP 3 — GATE (real CD, fail-closed)

The antidote to B5. Coverage only counts when these gates pass in CD.

## 9. Post-Deploy Live Workflow

```yaml
# Patch the EXISTING .github/workflows/ci-cd.yml post-deploy jobs.
# Do NOT create a separate post-deploy-live.yml unless the pipeline is formally split later.
# The current source of truth is ci-cd.yml:
#   - post-deploy-live-file-open
#   - post-deploy-live-e2e
#   - post-deploy-catalog-guard
#   - post-deploy-live-gate
#
# Goal: after deploy, fail the pipeline if any live suite fails, is missing,
# is skipped, or writes verdict.json with FAIL/NEEDS_EVIDENCE for current requirements.

jobs:
  # In ci-cd.yml, add these guard steps before the existing post-deploy suites.
  # Keep current runner labels (stable-ci / docker) unless runner policy changes.

  post-deploy-live-file-open:
    steps:
      - name: Golden guard — file-open contract is not fake/skipped
        run: python -m pytest src/backend/tests/golden -m golden_fast -q -c src/backend/pytest.ini
      - name: Live file-open artifact proof
        run: |
          mkdir -p "scratch/acceptance-runs/post-test-${{ github.run_id }}"
          pytest scratch/test_live_file_open_artifacts.py -v --tb=short \
            --junitxml="scratch/acceptance-runs/post-test-${{ github.run_id }}/pytest-live-file-open.xml"
        env:
          LIVE_API_URL: ${{ needs.deploy.outputs.gateway_url }}
          SCAFFOLD_POST_TEST: "1"
          EVIDENCE_OUTPUT_DIR: "scratch/acceptance-runs/post-test-${{ github.run_id }}"
      - name: Golden guard — pytest did not skip post-test
        run: >
          python scratch/verify_test_contracts/assert_pytest_not_skipped.py
          scratch/acceptance-runs/post-test-${{ github.run_id }}/pytest-live-file-open.xml
          live-file-open
      - name: Golden guard — post-test verdict is releasable
        run: >
          python scratch/verify_test_contracts/assert_post_test_verdict.py
          scratch/acceptance-runs/post-test-${{ github.run_id }}/verdict.json
          --fail-on-needs-evidence-current

  post-deploy-live-e2e:
    steps:
      - name: Live E2E test against deployed frontend
        working-directory: src/frontend
        run: |
          mkdir -p "../../scratch/acceptance-runs/post-test-${{ github.run_id }}"
          npx playwright test e2e/live-integration.spec.ts --project=chromium --workers=1 \
            --reporter=json > "../../scratch/acceptance-runs/post-test-${{ github.run_id }}/playwright-live-e2e.json"
        env:
          PLAYWRIGHT_BASE_URL: ${{ needs.deploy.outputs.frontend_url }}
          LIVE_API_URL: ${{ needs.deploy.outputs.gateway_url }}
          SCAFFOLD_LIVE_E2E: "1"
      - name: Golden guard — Playwright did not skip live E2E
        run: >
          node scratch/verify_test_contracts/assert_playwright_not_skipped.js
          scratch/acceptance-runs/post-test-${{ github.run_id }}/playwright-live-e2e.json
          live-e2e

  # Add these as extra post-deploy steps/jobs only after the files and deps exist:
  #   npx playwright test e2e/console-network --grep @live --reporter=json > ...
  #   npx playwright test e2e/copy-qa --grep @live --reporter=json > ...
  #   npx playwright test e2e/a11y --grep @a11y --reporter=json > ...
  # Then call assert_playwright_not_skipped.js on each JSON report.
```

## 10. The Golden Guard (fail if missing/skipped/NEEDS_EVIDENCE)

Create these utilities under `scratch/verify_test_contracts/` only. They are
scratch governance utilities, not product code.

```javascript
// scratch/verify_test_contracts/assert_playwright_not_skipped.js
// Fails CI if a Playwright suite reported ZERO tests, any skipped tests, or failures.

const fs = require("fs");
const [, , reportPath, suiteName] = process.argv;
const report = JSON.parse(fs.readFileSync(reportPath, "utf-8"));

let total = 0, skipped = 0, failed = 0, passed = 0;
function walk(suite) {
  for (const spec of suite.specs || []) {
    for (const t of spec.tests || []) {
      total++;
      const status = t.results?.[t.results.length - 1]?.status || t.status;
      if (status === "skipped") skipped++;
      else if (status === "passed" || status === "expected") passed++;
      else failed++;
    }
  }
  for (const child of suite.suites || []) walk(child);
}
for (const s of report.suites || []) walk(s);

console.log(`[golden-guard:${suiteName}] total=${total} passed=${passed} skipped=${skipped} failed=${failed}`);
if (total === 0 || skipped > 0 || failed > 0) process.exit(1);
```

```python
# scratch/verify_test_contracts/assert_pytest_not_skipped.py
# Fails CI if a pytest JUnit XML report has ZERO tests, skipped tests, errors, or failures.
from __future__ import annotations

import sys
import xml.etree.ElementTree as ET

report_path, suite_name = sys.argv[1], sys.argv[2]
root = ET.parse(report_path).getroot()

tests = int(root.attrib.get("tests", "0"))
skipped = int(root.attrib.get("skipped", "0"))
failures = int(root.attrib.get("failures", "0"))
errors = int(root.attrib.get("errors", "0"))

print(f"[golden-guard:{suite_name}] tests={tests} skipped={skipped} failures={failures} errors={errors}")
if tests == 0 or skipped > 0 or failures > 0 or errors > 0:
    raise SystemExit(1)
```

```python
# scratch/verify_test_contracts/assert_post_test_verdict.py
# Fails CD when verdict.json is FAIL, or when current requirements are NEEDS_EVIDENCE.
from __future__ import annotations

import json
import sys
from pathlib import Path

verdict_path = Path(sys.argv[1])
fail_on_needs_current = "--fail-on-needs-evidence-current" in sys.argv
data = json.loads(verdict_path.read_text(encoding="utf-8"))

if data.get("verdict") == "FAIL":
    raise SystemExit(f"Post-test verdict is FAIL: {verdict_path}")

needs_count = int(data.get("needs_evidence_count", 0))
if fail_on_needs_current and needs_count:
    codes = data.get("needs_evidence_doc_codes", [])
    raise SystemExit(
        f"Post-test has NEEDS_EVIDENCE rows for current release gate: {codes}"
    )
```

```
WHAT THE GOLDEN GUARD ENFORCES (B5 + the coverage-claim rule):
  - Suite file missing       → verify_suites_present.sh fails before post-deploy claim.
  - Dep missing              → verify_deps.sh fails before post-deploy claim.
  - Suite ran 0 tests        → assert_*_not_skipped fails.
  - Any test skipped         → fails. Skipped live coverage is not coverage.
  - Any test failed/error    → fails.
  - verdict.json = FAIL      → fails.
  - current NEEDS_EVIDENCE   → fails the release gate; future gaps must be
                               recorded separately and not claimed as current PASS.

RESULT: coverage is REAL or the pipeline is RED. You cannot claim a suite
        "covers" something while it is missing, skipped, or unresolved.
```

---

# STEP 4 — PROVE

## 11. Evidence & Coverage Ledger (the ONLY place coverage is claimed)

```
Coverage is recorded HERE, and ONLY after a suite passes GREEN in post-deploy CD.
Not from this doc. Not from a snippet. From a green run with evidence.

scratch/verify_test_contracts/_out/coverage_ledger.md  (regenerated each CD run):

| Suite              | File present | Deps | Ran (n) | Skipped | Passed | Last green (CD run) | Evidence |
|--------------------|--------------|------|---------|---------|--------|---------------------|----------|
| post-deploy-smoke  | ✓            | ✓    | 7       | 0       | 7      | run #1234           | link     |
| console-network    | ✓            | ✓    | 1       | 0       | 1      | run #1234           | cn.json  |
| copy-qa            | ✓            | ✓    | 5       | 0       | 5      | run #1234           | copy.json|
| a11y               | ✓            | ✓    | 4       | 0       | 4      | run #1234           | a11y.json|
| human-journey      | ✓            | ✓    | 1       | 0       | 1      | run #1234           | screenshots |
| visual             | ?            | ?    | ?       | ?       | ?      | —                   | —        |

RULE: a row may show "Passed > 0 / Skipped 0 / Last green = <real run>" ONLY if
      that run exists in CD history. Empty = not yet covered. Honest by construction.
```

## 12. Definition of Done (for this whole effort)

```
VERIFY (Step 0) — all five scripts exist + run:
☐ verify_generators.py → generators.json committed; mapping regenerated from it
☐ verify_markers.py → markers.json; used_but_unregistered = []
☐ verify_testids.sh → testids.csv; every test uses an EXISTS testid (or filed task)
☐ verify_deps.sh → deps.csv all INSTALLED
☐ verify_suites_present.sh → suites.csv all PRESENT

RECONCILE (Step 1):
☐ CANONICAL §1.2/§1.3 mapping regenerated from generators.json (no hand "16/21")
☐ A6/A7/C4/X2/X3 tier set from REAL semantic-test results (not assumption)
☐ CANONICAL §1.6 markers = markers.json reality
☐ CANONICAL §1.4 testids annotated EXISTS/MUST-ADD from testids.csv

IMPLEMENT (Step 2) — real files on disk, deps installed:
☐ console_network.ts + spec
☐ copy_scanner.ts + spec + cspell config + words
☐ axe_audit.ts + spec + @axe-core/playwright + axe-core installed

GATE (Step 3) — fail-closed CD:
☐ `.github/workflows/ci-cd.yml` existing post-deploy jobs patched; no parallel workflow drift
☐ assert_pytest_not_skipped.py wired to `post-deploy-live-file-open`
☐ assert_playwright_not_skipped.js wired to `post-deploy-live-e2e` and new live suites
☐ assert_post_test_verdict.py fails on FAIL / current NEEDS_EVIDENCE
☐ guard fails if any suite file/dep/marker missing or registry drifted

PROVE (Step 4):
☐ coverage_ledger.md generated each CD run
☐ a suite is "covered" ONLY with a real green CD run + evidence link
☐ NO coverage claimed from this document or any snippet

THE GOLDEN TEST:
   "Is there a green CD run, with evidence, where this suite ran and nothing
    was skipped?"  If no → it's NOT covered, regardless of what any doc says.
```

## 13. Glossary

| Term | Meaning |
|---|---|
| **Verify-first** | Read real code before writing/claiming anything |
| **Ground truth** | The _out/*.json|csv files from Step 0 scripts |
| **Stale** | A doc whose claims no longer match the code (B1) |
| **Golden guard** | CD job that fails if suites missing/skipped (§10) |
| **Fail-closed** | Default to FAILURE unless proven passing |
| **assert_pytest_not_skipped** | JUnit XML guard: 0 tests, skipped, failure, or error = CI fail |
| **assert_playwright_not_skipped** | Playwright JSON guard: 0 tests, skipped, or failed = CI fail |
| **assert_post_test_verdict** | verdict.json guard: FAIL/current NEEDS_EVIDENCE = release gate fail |
| **Coverage ledger** | The only place coverage is claimed (§11) |
| **EXISTS / MISSING testid** | Whether the frontend really renders it (B3) |
| **Drift** | Registry changed vs EXPECTED_CODES (verify_generators) |
| **post_test marker** | Real existing marker for post-deploy tests |
| **EXPECTED_GENERATOR_CODES** | CI var listing expected codes (drift check) |

---

## Revisions

| Revision | Date | Author | Changes |
|---|---|---|---|
| 1.0 | 2026-05-20 | Omnia | (was CANONICAL_AND_COVERAGE — convention + 3 layers) |
| 2.0 | 2026-05-22 | Omnia + นายท่าน | Verify-first: 5 scripts fix the 5 blockers; real CD gate; coverage only from green runs |

---

## End of Test Implementation Plan v2.0

```
The 7/10 review was right. v2 answers each blocker with VERIFICATION, not prose:

  B1 stale mapping   → verify_generators.py reads the REAL registry (~21, not 16)
  B2 wrong markers   → verify_markers.py reads the REAL pytest.ini
  B3 unproven testid → verify_testids.sh greps the REAL frontend
  B4 example code    → verify_deps.sh + verify_suites_present.sh prove files/deps
  B5 weak gate       → ci-cd.yml post-deploy jobs + golden guard, fail-closed

The discipline this enforces:
  - Code is the only source of truth. Every doc (including this one) is advisory.
  - The Step-0 _out files override every table everywhere.
  - Coverage is claimed ONLY in the ledger, ONLY after a green CD run with evidence.
  - A missing or skipped live suite turns the pipeline RED.

"Do not claim coverage from documentation snippets." — now enforced by machines,
not promised by prose.

This is how the suite goes from 6-7/10 (good spec) toward a real, runnable,
fail-closed acceptance system. The remaining points are earned by RUNNING it,
not by writing more.
```
