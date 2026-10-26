# Phase 28I Native Parallel Wall Metrology Review

## Task Identity

2026-10-11, Artesia self-review, original goal ACTIVE. Canonical worktree
`D:/Linux_Work/SCAFFOLD_canvas_detail`, branch `codex/phase28-engineer-ready-cad`,
HEAD `299a94b6693ba2fc1a2620d8b5be5b0708818763`. Inherited dirty files preserved.
Previous turn PROGRESS: restored legacy router interface and froze new native
FAIL evidence. This continuation establishes actual transverse wall constraints
and strengthens independent native/live-reader mutation checks. LOCAL_PARTIAL;
full acceptance FAIL / NEEDS_EVIDENCE, not LOD350 or construction acceptance.

## Authority References

- `AGENTS.md`, `.planning/ROADMAP.md`, `.planning/STATE.md`.
- Active `28-SPEC.md`, `28-CONTEXT.md`, `28I-PLAN.md` in
  `.planning/phases/28-engineer-ready-cad-cross-artifact/`.
- Required attachment
  `C:/Users/Welcome/.codex/attachments/2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt`.
- `src/docs/SECOND_BRAIN_AGENT_OS.md`, governance constitution/skill and
  `src/docs/governance/REVIEW_PACKET_CONTRACT.md`.
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`, `SCAFFOLD_CAD_QUALITY_GATE.md`.
- `src/docs/50_LLM_WIKI/gpt-reviewer-operating-contract.md` and
  `src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md`.
- Canonical CAD quality skill; previous source-crop and power-search review packets.
- Autodesk [PDF presets](https://help.autodesk.com/cloudhelp/2024/ENU/AutoCAD-Core/files/GUID-220474C0-4743-4428-B440-4451DC5F0162.htm)
  and [Export PDF options](https://help.autodesk.com/cloudhelp/2025/ENU/AutoCAD-Core/files/GUID-36D8C81E-754F-4C7A-844E-3A5A131801D9.htm):
  vector quality exists; this is NOT proof our command consumed a particular preset.

## Acceptance Contract

1. R1 MUST prove both planar model directions from real wall ink; a parallel
   wall's source-derived perpendicular separation can constrain the second
   direction. Never substitute crop width, scale bars or room outlines.
2. R2 MUST keep 0.05 mm endpoint, length AND separation tolerances; no fitting
   scale/rotation or invented geometry. Wrong transverse scale must fail even
   when individual endpoints are within tolerance.
3. R3 MUST recompute exact-byte native evidence through the existing live
   consumer and reject forged/missing separation receipts and scaled PDFs.
4. R4 MUST preserve source models, calculators, ledgers and artifact bytes;
   use existing bounded fixtures/jobs, no new export matrix or uploads.
5. R5 MUST keep actual full-house routing, native scale, all required Ref detail,
   same-run documents, deployed UI/isolation/cleanup and human/engineer gates.

## Changed Files

- `src/backend/app/services/generators/cad_native_scale_proof.py`: when visible
  real walls are parallel, additionally measure source-face separation >=5 paper
  mm on the same active wall layer. Bind measurements to source handles and
  actual native matched endpoints. The source-span test is not a declaration
  of architectural wall completeness. Existing length/endpoint failures remain.
- `src/backend/tests/services/test_phase28i_cad_truth_contracts.py`: 14 cheap
  0/90-degree controls for healthy wall faces, transverse/longitudinal scaling,
  deletion, one edge, shift and white ink. Independent synthetic PDF mechanics,
  explicitly not native/live acceptance output.
- `src/backend/tests/golden/test_live_acceptance_test_contracts.py`: extend the
  existing consumer test by four cases: real parallel controls, forged/missing
  separation report and scaled transverse PDF with refreshed hash.
- `scratch/probe_native_wall_clipping.py`: read-only frozen geometry/clip diagnostic.
- `scratch/probe_native_pdf_precision.ps1`: isolated unsaved native-device
  diagnostic; fresh output, immutable DWG, explicit per-layout readback and
  rejection of command errors. Not part of acceptance or production plotting.
- This packet and four latest-state headers; no Obsidian image/comment/ref edits.

No generator, engineering geometry, calculation, PDF/XLSX business logic,
routing policy, normal CI job/time budget or production native harness changes.

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | Real source wall lengths/separations | P-702 length167.957491/168 mm; separation5.990160/6 mm | PASS | Local frozen fixture only |
| R2 | MUST | Independent length and transverse constraints | 67 reader controls PASS; P-7010.052837 mm length error remains FAIL | PASS | Original native package still FAIL |
| R3 | MUST | Existing live final consumer re-reads PDF | 12 consumer cases plus wiring and reader controls:80 PASS | PASS | Not a deployed test result |
| R4 | MUST | Immutable source/native ZIP binding, existing jobs | Same captured package reused; uploads0;14 extra cheap controls | PASS | No fresh actual-house complete ZIP |
| R5 | MUST | Retained critical/native/full acceptance gates | Critical453 PASS /1 actual36 FAIL; P-701 native FAIL | FAIL | Full original goal remains incomplete |

### Current 25-Row CAD Quality Boundary

Q = quality checker; T = independent truth reader. Current live/post-deploy
proof is absent for this working-tree candidate, regardless of earlier releases.

| Requirement | Doc row | Code exists | Parser test exists | Live/post-deploy proof exists | Status | Fix owner |
|---|---|---|---|---|---|---|
| AC1024 / mm | 12.1 | T header checker | Exact mapping open | No | PARTIAL_SHALLOW | CAD |
| Canonical layers | 12.2 | Q layer checker | Exact mapping open | No | PARTIAL_SHALLOW | CAD |
| Audit XDATA per floor | 12.3 | Mapping not refreshed | Unmapped | No | PARTIAL_SHALLOW | CAD |
| Manifest lineage | 12.4 | T binding reader | Bound frozen native readback | No | LOCAL_ONLY | CAD |
| Building differs from run | 12.5 | Mapping not refreshed | Unmapped | No | PARTIAL_SHALLOW | CAD |
| Contiguous floors | 12.6 | T floor count | Exact mapping open | No | PARTIAL_SHALLOW | CAD |
| Viewport equals scale label | 12.7 | Q/native reader | Native controls; P-701FAIL | No | LOCAL_ONLY | CAD |
| Scale bar matches | 12.8 | T/native bar reader | BarsPASS; not model-scale waiver | No | LOCAL_ONLY | CAD |
| At least four dimensions | 12.9 | Threshold mapping open | Unmapped | No | PARTIAL_SHALLOW | CAD |
| Dimension source/value | 12.10 | Q source-map checker | Exact mapping open | No | PARTIAL_SHALLOW | CAD/source |
| DIMSTYLE locked | 12.11 | Q style checker | Exact mapping open | No | PARTIAL_SHALLOW | CAD |
| Dimension arrow type | 12.12 | Mapping open | Unmapped | No | PARTIAL_SHALLOW | CAD |
| Layer lineweight | 12.13 | Q checker | Exact mapping open | No | PARTIAL_SHALLOW | CAD |
| Ten title-block fields | 12.14 | T attribute reader | Ten-field mapping open | No | PARTIAL_SHALLOW | CAD |
| Source-status enum | 12.15 | Q/T status reader | Provenance controls | No | LOCAL_ONLY | CAD/source |
| PDF/DXF scale parity | 12.16 | Native reader | P-701FAIL; sibling PDF unproven | No | FAIL_CONTRACT | CAD/Documents |
| PDF/DXF dimensions | 12.17 | Mapping open | Unmapped | No | PARTIAL_SHALLOW | CAD/Documents |
| PDF mojibake | 12.18 | Mapping open | Unmapped | No | PARTIAL_SHALLOW | Documents |
| Mode2 no stacking | 12.19 | Mapping open | Unmapped | No | PARTIAL_SHALLOW | CAD |
| Verdict fail-closed | 12.20 | Native consumer and sentinel | Forged/separation mutations; actual36FAIL | No | LOCAL_ONLY | CAD/CI |
| A6 section markers | 12.21 | Section path exists | Full source unproven | No | NEEDS_DATA | Architecture/source |
| A7 roof geometry | 12.22 | Roof path exists | Full material source unproven | No | NEEDS_DATA | Architecture/source |
| X3 setbacks | 12.23 | Mapping open | Unmapped | No | PARTIAL_SHALLOW | Site/source |
| Per-layout DIMSCALE | 12.24 | Q comparison | Exact mapping open | No | PARTIAL_SHALLOW | CAD |
| Visual UI gate | 12.25 | Separate live workflow | Not run | No | SEPARATE_GATE_NOT_CAD_QUALITY | UI/live |

## Verification Log

Canonical cwd, existing local Python runtime; `PYTHONPATH=src/backend;src`,
`SCAFFOLD_SKIP_DB_SEED=1` for pure mechanics, no fake backend/UI output.

- New controls red:4 FAIL/10 PASS,4.19 s. The healthy parallel geometry was
  previously unrecognized. Transverse measured-field proof did not exist.
- First candidate:63 PASS/4 FAIL,5.67 s, due non-JSON-native NumPy booleans;
  normalize measured distances to Python floats, retain assertions unchanged.
- Final reader controls:67 PASS,5.77 s.
- Final reader+consumer+wiring controls:80 PASS,6.92 s, exit0.
- Final critical:454 collected,453 PASS/1 FAIL,180.87 s, exit1,errors0/skips0.
  Unchanged actual36 joint power route exhausts24 attempts; not suppressed.
- Existing exact24-page native package readback: exit1; drafting24 PASS,
  sanitary schedule cells PASS, P-701 length FAIL. No native package regeneration.
- Precision diagnostic v1: native terminalexit0 but LISP `layoutlist` unavailable;
  override did NOT execute. Receipt/PDF NOT valid evidence for preset behavior.
- Precision diagnostic v2: terminalexit0, seven explicit layout device readbacks
  verified, no command errors, original audited DWG unchanged. Native PDF still
  has the same P-701 crop length error. Layout-device override alone is NOT a fix.
- Scoped Ruff, `git diff --check`, required-CI wiring PASS; wiring only, not cloud
  execution. Required truth module collects new14 controls; existing CD
  `golden_fast` module collects consumer controls. No extra job/timeout/upload.
- All owned handles terminal:61678 precision-v1,59487 native readback,
  44183 final critical; precision-v2 and focused controls returned exit codes.

Reader SHA256 `a192acc1d82ad5a882c65db6739b0d028d985d3e7a1da3bb30a50d460d7ca1cd`.
Truth-test SHA256 `4fcdf5e78ff2ae2cc592f825ddb9ba94831ae358e380e753110372fcc978a12b`.
Consumer-test SHA256 `65a81109f55ab1d04b4cbd6893d96ab452f61591463fc3080444e815c645b66a`.

## Visual And Runtime Evidence

Exact immutable fixture ZIP
`scratch/power-route-policy-final-variation-20261011/scenario-1.zip`, SHA256
`312e6c433a84272a69b991539b40bc10442437888b659c2e7ba018f8ef95e2d0`.
Bound native root `scratch/acceptance-runs/power-route-policy-final-20261011/`.
Native sanitary PDF SHA256
`5f6555e37d1e3252cff3233cca8cfb7c3df0e904a35098f30bf0577ee16e5713`.

New actual readback `scratch/native-parallel-wall-readback-20261011.json`:
P-701 handles504/506, source150 mm thickness at1:25 ->6 mm paper,
native5.990171 mm; wall length170 mm ->169.947163 mm, FAIL0.052837>0.05.
P-702 handles54E/550, same6 mm source separation ->5.990160 mm,
168 mm wall length ->167.957491 mm, local metrology PASS.
No changed rendered image or visual Ref score claimed; this is a reader change.

Synthetic mutation controls: transverse1% expands6 mm to6.06 mm; individual
endpoints differ only0.03 mm yet separation FAIL0.06>0.05. Cloud consumer
rejects these actual changed PDF bytes even with refreshed hashes; no declaration
or healthy scale bar can override it. Missing/forged constraint records rejected.

Frozen clip diagnostic `scratch/native-wall-clipping-diagnostic-20261011.json`:
P-701 has only two real parallel long faces, not a guessed rectangular room-wall
enclosure. Their separation genuinely constrains the transverse physical scale.
Native log reports crop169.97 mm; source viewport170 mm. Driver/configuration
cause is still unresolved; do not call it repaired from a preset name.

Measured new local retained evidence including failed diagnostics/retries:
1,081,536 bytes. Reused24-page native package excluded from new-byte count;
zero Actions/GCS uploaded bytes, no external evidence download or deploy.
This is local evidence footprint, NOT a monthly bill or budget hard-cap proof.

## Known Risks

- Parallel source walls need >=5 paper mm separation; very thin walls or a
  single face remain insufficient evidence, not silently accepted. Layer/source
  authority is still checked by independent package truth gates, not this reader.
- This proves plotted wall scale only within the frozen fixture. It does not
  establish complete building geometry, calculated routes or all same-run values.
- P-701 clipped native length still fails unchanged strict tolerance. Do not
  alter source endpoints, fit output scale or replace walls with room outlines.
- Existing actual-house E-201 blocker persists. No latest complete actual-house
  ZIP, no replacement of Obsidian actual-house images by synthetic fixtures.
- Device-only diagnostic did not establish export preset/vector resolution
  actually consumed by `-EXPORT`. First diagnostic was invalid and retained.
- Self-review only per user; no GLM/GPT/Opus external reviewer calls or fabricated PASS.

## Unverified Items

Full original goal remains ACTIVE: complete actual-house export, coupled E-201/
E-202 leader routing; P-701 strict native crop/scale; source-derived architectural
material/opening/slab/stair detail; electrical panel/device authority; every
mandatory Ref category >=80; same-run Canvas/PDF/XLSX/BOQ/Files numeric parity;
exact-SHA deploy/UI/native/live/account-isolation/cleanup; human editing and
engineer review; GCS registry, retention and enforced cost ledger.

Next action: inspect export-specific PDF precision/configuration independently
or repair source-backed sheet composition, without touching numerical truth or
waiving native checks; continue actual-house coupled allocation/routing work.
No goal completion, broad commit/push/deploy or acceptance waiver in this turn.
