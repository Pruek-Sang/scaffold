Review the SCAFFOLD Canvas architectural baseline as a strict read-only reviewer.

Read first:
1. `AGENTS.md`
2. `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
3. `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
4. `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md`
5. `scratch/acceptance-runs/canvas-architectural-baseline/REVIEW_PACKET.md`

Then inspect the complete staged patch with `git diff --cached origin/main`.
Ignore unrelated untracked cache, temporary, transcript, and local preview files.
The main purpose of this round is to determine whether any code-level blocker
remains after the single-floor package and fixture-only lineage corrections.
Do not turn the expected pre-deploy live/AutoCAD evidence gaps into invented
code defects; report those as `NEEDS_EVIDENCE`.

Review scope:
- Brief-driven room program and layout variants.
- Persisted room/wall/opening geometry and lineage.
- Canvas fit stability, accessibility, readable visual detail, and responsive layout.
- `FLR-PLAN-DXF` editability, units, layers, XDATA, manifest, dimensions, and no fake quantity data.
- Persisted sanitary fixture/route mapping, canonical pipe vocabulary, and anti-tamper parser checks.
- RCP/roof/site named layouts, viewport fit, and per-sheet title-block lineage.
- Tests and live acceptance assertions for false-pass risks.

Explicit boundaries:
- Do not edit files.
- Do not claim construction-grade, 80% similarity, live deployment, or AutoCAD compatibility without evidence.
- Reference images are visual guidance, never product data.
- `NEEDS_EVIDENCE` is not PASS.
- Local DB-backed test startup failures are documented and must not be called product failures or successes.

Return exactly:

VERDICT: PASS | FAIL | NEEDS_EVIDENCE

REQUIREMENT TRACE
R1: PASS/FAIL/NEEDS_EVIDENCE - evidence used
R2: PASS/FAIL/NEEDS_EVIDENCE - evidence used
R3: PASS/FAIL/NEEDS_EVIDENCE - evidence used
R4: PASS/FAIL/NEEDS_EVIDENCE - evidence used
R5: PASS/FAIL/NEEDS_EVIDENCE - evidence used
R6: PASS/FAIL/NEEDS_EVIDENCE - evidence used
R7: PASS/FAIL/NEEDS_EVIDENCE - evidence used
R8: PASS/FAIL/NEEDS_EVIDENCE - evidence used
R9: PASS/FAIL/NEEDS_EVIDENCE - evidence used

BLOCKERS
- ...

FALSE PASS RISKS
- ...

REQUIRED NEXT EVIDENCE
- ...

SUMMARY
- ...
