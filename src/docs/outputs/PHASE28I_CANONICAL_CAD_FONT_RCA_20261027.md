# Canonical CAD Font RCA

Status: ENGINE_NOT_FIXED; F1 local/hosted verified, F2 local reader verified.

## F1 Hosted / F2 Reader Checkpoint - 2026-10-28

F1 commitacfe67fae9f5ea16bcadba64177ba06d53ced849/run40645957371:
actual Ubuntu profile step21PASS5.590s, zero error/skip. The following legacy
Arial diagnostic FAILs as expected; whole canary FAIL, backend golden still
FAIL, frontend PASS. No deploy or default-font repair claimed. Small retained
artifact scratch/phase28i-cloud-font-foundation-acfe67f-20261028/ contains real
JUnit and145981-byte legacy geometry JSON. No full CAD upload.

F2 actual missing-reader contract30FAIL7.44s before implementation. New reader
checks actual ZIP/member/font/license/profile/active style/glyph identity.
Intermediate50PASS/1FAIL was test ZIP name normalization on Windows, not a
production routing defect; literal ZipInfo filename and raw orig_filename now
exercise the actual unsafe name without changing assertions. No core mocks.
Final51PASS11.22s; one additional real legacy-package forgery control included
in final profile/reader/protocol85PASS12.73s, exit0/no error/skip. Counts overlap.
1202source/dependency inputs verified unchanged after frozen run:
ac53e85627bea180952785b8629ae00aca10b197049844a9203a5f4e481f8430.
Scoped mypy/Ruff/actionlint exit0. F2 reader not yet wired to production ZIP;
F3-F6 and actual hosted reader proof remain mandatory. DefaultArial NOT_FIXED.

Final F1 local receipts: profile+harness54PASS12.25s; related pinned-stack
233PASS300.939s; actual frozen-source generator18PASS110.518s. Counts overlap.
JUnit: scratch/phase28i-canonical-font-related-pinned-20261027.xml and
scratch/phase28i-canonical-font-stack-source-replay-20261027.xml, zero failures,
errors or skips. Freeze1200files/dependencies verified unchanged after both:
7229d33840483bebf26d072a0bbd62e96ff42d0c631753f31a72b973586b4d0e.
Original session handles expired across context transition; final completed
JUnit receipts and absence of live pytest processes were inspected, not rerun
or presented as recovered process exit codes. Earlier targeted54 run exit0.
Current product still usesArial; F2-F6/default activation remain OPEN.

## F1 Local Foundation Checkpoint

Added complete opt-in `cad_font_profile.py`, not activated in current generators.
Actual missing-contract RED precedes implementation. Actual font/license
mutations, unsupported codepoints, real alternate face and stale loaded glyph
cache are exercised without mocks. Saved DXF STYLE/regular metadata and editable
TEXT use the actual pinned face. Exact SW-C-01-5 cap3mm advance19.77857142857143mm
is asserted across isolated actual resource configurations.

Git-byte-policy test RED before `.gitattributes` correction; exact source version
test RED before dependency pins. Real old ezdxf1.4.4 runtime was then explicitly
rejected by the new preflight. Only isolated phase28i-checks tool packages were
upgraded to1.4.5/fonttools4.67.0; original global packages were not uninstalled.
Prior16/17/53PASS checkpoints precede the final pinned-stack checks; do not sum
overlapping counts. Final local/hosted evidence still being collected here.

Policy: `src/docs/policies/CAD_FONT_PROFILE_POLICY.md`. Existing Arial failure
remains NOT_FIXED; F2 asset/readback, F3 default adoption, F4 native same-face and
F5/F6 actual full regression/Cloud/live are required, not optional follow-ups.

## Confirmed Evidence And Owners

See PHASE28I_RCP_DETAIL_COVERAGE_RCA_20261027.md. Actual hosted source ZIP
a2c601df13d6542387505d281bb0316f7200a1396c6a214b1ab59f8adde5c865 usesArial.ttf.
Actual Ubuntu diagnostic150d334/run40499339474 resolves it toDejaVuSansCondensed.
Actual native Windows usesArialMT. Centered reference SW-C-01-5 moves from its
measured native landing tolerance to2.535510mm in the alternate font, over2mm.
This is host-dependent font resolution, not missing devices/calculations or A*.

Owners: discipline_dxf_package._rcp_text_style and measured annotation builders;
cad_package_contract._rcp_material_schedule_height; electrical panel/SLD and
sanitary schedule presentation metrics; cad_rendered_drafting_gate._entity_bounds;
cad_native_rcp_proof._font_and_glyphs; actual export asset/manifest and native
session boundary. CodeGraph locates the real source owners, not runtime proof.

## Selected Canonical Resource

Use the existing bundled, unmodified Sarabun-Regular.ttf as a NEW explicit CAD
profile, not as a font pretending to beArial. Existing PDF fonts stay untouched.
This is a presentation-face migration, not an engineering/source-value change.
Minimum plotted cap heights, physical scale, spacing, editable text, Ref80 and
all glyph/leader/native gates remain unchanged. Existing outputs/RED bytes and
legacy Arial source declarations must be retained and not silently relabeled.

Asset SHA256:226d4f368fbc0457990ddef2692679badfd2c1a4e89e5ac4d43c10ba7743b2f1.
The existing asset's git blob161c9ac9a14e26dba0b9be14496fae451e5c2e24 exactly
matches google/fonts/ofl/sarabun/Sarabun-Regular.ttf, pinned commit
7d82a06388d70ec34312df7e7cede76ba8bbf7b5. Font names: familySarabun,
Regular, PostScriptSarabun-Regular, Version1.000;ttfautohint(v1.6).
Its existing embedded copyright identifies The Sarabun Project Authors2018;
license metadata says SIL OFL1.1. Upstream license copied verbatim beside asset,
SHA256b26cae1321380296ba8311b632a397d5eac11b47197f9d0aa0b9310f1531ad60.

Primary provenance:
https://github.com/google/fonts/tree/7d82a06388d70ec34312df7e7cede76ba8bbf7b5/ofl/sarabun
https://github.com/cadsondemak/Sarabun

No proprietary Arial copied, no font binary edited, no global Windows install
or registry permission inferred. OFL/copyright travel with every future bundled
copy. Font license notices are asset provenance, co-located with font bytes;
all SCAFFOLD plans/policies remain under src/docs.

## Ordered Repair And Acceptance

F1. Add an immutable typed font-resource profile with byte identity, real face/
version/license/coverage and portable package paths. Actual missing/changed font
or license must fail explicitly. Register the actual asset with existing ezdxf
public font APIs; verify the font used by glyph measurement is those exact bytes,
including existing cached wrong-face cases. No cache monkeypatch or fallback.

F2. Add independent package/font/style readback and explicit preflight. Deliver
the same licensed asset/profile to generator, cloud reader and native boundary.
Unknown/missing/duplicate/mismatched font assets cannot receive generic PASS.
Do not reuse producer text boxes as independent glyph/geometry evidence.

F3. Activate the profile across all affected CAD text/measurement owners as one
coherent change, not only fix the one fixture. Never callSarabun Arial; emitted
STYLE/extended family/native face must agree with the declared profile. Old
outputs are historical evidence, not editable fixtures to overwrite green.

F4. Native session may load only exact bundled bytes for each verified package,
then release exactly its resource. No persistent font/registry/font-map changes.
Prove actual native face, source/plot lineage, glyphs and unchanged real geometry.

F5. RED-first tests: actual resource mutations, cache/fallback environment,
unsupported glyphs and duplicate/bad package assets, actual full source export,
actual native PDF and controlled vector/text corruption. Keep prior physical
scale, once-only inventory, routing and crop pattern tests intact.

F6. Rerun full affected local/1597CAD/5actualAPI, native and exact-SHA CI/cloud/
live; no production deploy until required gates pass. Existing426type errors,
two browser wiring failures, cancelled semantic cases, Ref80/B1-B10 and other
Goal work remain OPEN. A foundation-only PASS is not migration/Goal acceptance.

Implementation begins with F1 only after its actual RED. No current generator,
reader, native font assertion, fixture bytes or workflow acceptance is changed
to make the existing hosted failure disappear. F2-F6 remain required work.

F1 follow-up: existing local measurement stack isezdxf1.4.4/fonttools4.65.0,
hosted1.4.5/4.67.0. The observed Arial substitution is confirmed independently;
version drift is a second reproducibility gap, not a claimed substitute cause.
Pin these two measurement dependencies to the real hosted stack and enforce
that requirement in the opt-in profile before measuring. Test current missing
pins RED, then install only into isolated phase28i-checks tooling, rerun actual
font/glyph/native-related controls. No global Python/font installation changes.

## F2 Package Boundary Before Default Adoption

Source readback confirms actual delivered A/E/P files use both Arial styles
and Standard/txt (A559/E666/P528 text records in retained source ZIP). Therefore
the contract must cover all used editable TEXT/MTEXT/ATTRIB/ATTDEF styles, not
only E201 callouts. F2 owner: new cad_font_readback.py, actual ZIP boundary,
followed by cad_truth_gate.verify_cad_package_truth and producer manifest/assets
in F3. Reader checks delivered bytes against its own pinned identity, exact
profile schema/payload, real font metadata/coverage, duplicate/unsafe member
names, saved active style/face/regular settings and inline font overrides.
No producer metric boxes or producer PASS flag is evidence. Existing DWS is a
native standards binary from the old registry; coherent F3 adoption must update
its actual text/dimension registry through native AutoCAD, not edit binary or
claim old DWS is canonical. Semantic/model/calculation hashes stay untouched.
F2 RED-first unit checks use actual licensed assets and saved editable DXFs;
the retained real legacy ZIP must be explicitly rejected as missing the new
profile, never relabeled. Full source generation/native proof remains F3-F6.
