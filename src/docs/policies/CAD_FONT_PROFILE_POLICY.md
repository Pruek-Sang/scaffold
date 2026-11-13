# CAD Font Profile Policy

Status: local canonical CAD adoption implemented; native/hosted release proof OPEN.

The Phase28I font root cause and ordered F1-F6 acceptance contract are in
`src/docs/outputs/PHASE28I_CANONICAL_CAD_FONT_RCA_20261027.md`.
Do not call F1 success a repair of the existing full-package hosted FAIL.

## Canonical Resource

- Profile: `scaffold.cad_font_profile/1`, `sarabun-regular-1.000`.
- Existing unmodified asset: `src/backend/app/assets/fonts/Sarabun-Regular.ttf`.
- SHA256: `226d4f368fbc0457990ddef2692679badfd2c1a4e89e5ac4d43c10ba7743b2f1`.
- Family/style/PostScript: Sarabun / Regular / Sarabun-Regular.
- Font version: `Version 1.000; ttfautohint (v1.6)`.
- Exact measurement stack: ezdxf1.4.5 and fonttools4.67.0, matching the real
  hosted diagnostic. This requirement is not an assertion other versions caused
  the already confirmed Arial-to-DejaVu substitution.
- License: SIL OFL1.1, copyright2018 The Sarabun Project Authors.
- Exact upstream source: google/fonts commit
  `7d82a06388d70ec34312df7e7cede76ba8bbf7b5`, `ofl/sarabun/`.
- Adjacent `OFL-Sarabun.txt` is verbatim upstream asset provenance and must
  travel with any font copy. Its SHA256 is
  `b26cae1321380296ba8311b632a397d5eac11b47197f9d0aa0b9310f1531ad60`.
- Git must preserve font/license bytes via `.gitattributes -text`.

Primary license/source:
https://github.com/google/fonts/tree/7d82a06388d70ec34312df7e7cede76ba8bbf7b5/ofl/sarabun

## Fail-Closed Identity

`cad_font_profile.py` checks actual resource/license bytes, internal font names,
version and character coverage. It registers the shipped file with the actual
ezdxf font manager and verifies the glyph renderer's underlying font bytes,
including a wrong face already cached under the same filename. Wrong or stale
bindings produce precise errors, not cache monkeypatching or silent fallback.
Invalid/nonfinite cap heights fail explicitly; no implicit text squeezing.

Portable payloads contain identity, required versions, SHA and relative package
members only, never absolute host paths. Contract/2 exports now deliver actual
font/profile/license bytes and a hash-linked manifest declaration. Delivery is
checked from saved ZIP/DXF bytes, not helper success. Missing/changed resources are checked again rather
than hidden by a cached path/profile.

## Activation Boundary

Latest local F4 checkpoint (2026-10-28): the shipped DWS has now been replaced
by an actual AutoCAD-generated canonical standards binary after clean delivery
RED and native registry/usage proof. Read the latest F4 section of the canonical
font RCA for exact hashes, actual old-output negative controls and scope. Native
TrueType family/flags may persist with empty group3; neither filename nor family
alone proves resolution. Independent usage proof compares embedded glyph outlines
and physical row positions/heights. This local change does not close current-SHA
hosted/CI/API/Cloud/live or authorize deployment; older checkpoints below are
historical, not current DWS status.

Unreleased local generation now binds Standard and all role styles to Sarabun
before drawing/measurement. Styles say REGULAR/Sarabun, not Arial. Contract/2
requires exact assets; legacy contract/1 archives remain byte-identical historical
evidence and cannot be relabeled by adding a profile. Independent truth and
rendered boundaries require real resource/style binding before bbox reads.
No global font install. Native session/DWS registry/current face proof and
exact-SHA hosted/full CI/Cloud/live are OPEN; no production deploy authorized
by this local checkpoint. Legacy native assertions are retained until F4 has
actual new-face evidence, not broadened to accept arbitrary fonts.

Before release, independently inspect real package assets/declarations
and active saved styles. Font identity must reach all affected CAD text/metric
owners, including shared presentation consumers; do not blindly replace all
Arial strings in business documents. Workbook/PDF display regressions remain
blocked even where business engineering/pricing correctness is deferred.

Native must use the same verified asset in a bounded resource session and prove
actual face/glyph geometry/cleanup, not merely a family name or successful load.
Retain old outputs/RED bytes. Legacy Arial files are not relabeled canonical and
unknown/missing font evidence is never treated as PASS.

All original cap heights, spacing, exact scale, values, readable editable text,
Ref80, once-only inventories, full local/hosted/native/live and no-regression
requirements remain in force. Any new page expansion/reflow changes presentation
only, never the model's device coordinates or calculations.
