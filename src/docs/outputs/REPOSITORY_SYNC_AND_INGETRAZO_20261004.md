# Repository Sync And IngeTrazo 2D Reference

Date: 2026-10-04
Status: local repository/reference maintenance; Phase 28I remains NEEDS_EVIDENCE.

## Context Receipt

Request: import IngeTrazo 2D reference, synchronize the primary checkout with the
current Phase 28I worktree, and refresh existing code/document graphs.

Read: AGENTS.md, active Phase 28 SPEC/CONTEXT/28I-PLAN, STATE/ROADMAP context,
SECOND_BRAIN_AGENT_OS.md, REPO_INTEGRATION_PLAN.md, LLM Wiki INDEX/CONTEXT_ROUTER,
AGENT_GRAPH_TOOLING.md and AGENT_CONTEXT_RECEIPT_CONTRACT.md. The existing local
CodeGraph and deterministic docs/Graphify generators are the selected tooling.
Upstream README/LICENSE, composer architecture, composition model, DXF writer and
all-file inventory establish the reference scope and unit differences.

## Imported Reference

The pinned upstream commit is `6be29fe437a7cd992d4e079f71720821b25216b9`.
The manifest classifies every one of 1,157 upstream tracked files and hashes each
imported file. The selected set contains 247 files: 31 drafting/2D sources, 46
shared source references, 106 regression references, 47 UI resources, 13 license/
documentation files and four published PDF drawing sets. Other 910 files are
explicitly deferred. Mixed shared files preserve necessary context; 3D model
examples and exporters are deferred. Upstream files remain unmodified.

Policy: `src/docs/policies/THIRD_PARTY_2D_REFERENCE_POLICY.md`, linked from AGENTS.
The reference is excluded from Docker application packaging. It is not an
activated dependency and does not establish SCAFFOLD production or CAD acceptance.

## Checkout Synchronization Contract

Source: `D:\Linux_Work\SCAFFOLD_canvas_detail`, source HEAD `299a94b` plus the
current uncommitted working files, including current panel changes.
Destination: `D:\Linux_Work\SCAFFOLD`, previously `f9d1ed8` on
`codex/phase27-wave0-contract-ledger`.

`scratch/sync_phase28i_checkout.ps1` inventories source files before applying.
The destination receives its own `codex/phase28i-synchronized-*` branch from the
source HEAD. Every included source file is copied where different and verified
with SHA-256. Differing destination files and tracked paths removed by checkout
are preserved under the run's destination-backup directory before replacement.
Destination-only untracked work remains intact. No force reset or mirror delete
is used. The original destination branch remains recoverable in Git.

The inventory explicitly excludes Git metadata, installed dependencies,
regenerable caches, junctions, raw temporary upstream clone and local credentials.
Installed packages and environment credentials remain specific to each checkout.
The base inventory also retained the older `.tmp/phase28i-rca-venv` files; this
temporary environment is not activated or treated as portable. `.tmp`, local
tools and sync backups are now excluded from Git/CodeGraph discovery so that
third-party packages and backup copies cannot dominate the code graph.
All source, tests, docs, untracked project work and included evidence files are
covered; excluded entries are recorded, not silently claimed as copied.

The authoritative completion evidence is each run's `sync-manifest.json` under
`scratch/checkout-sync-*`, including verified_file_count and destination branch.
Local caches are regenerated separately in each checkout after copying.

### Verified Result

- Base manifest: `scratch/checkout-sync-20261004-094025/sync-manifest.json`.
- Applied: true; all 51,585 included source files verified with SHA-256.
- Included bytes: 4,881,697,074; 860 explicit exclusions.
- Destination branch: `codex/phase28i-synchronized-20261004-094025`.
- Original destination branch remains `codex/phase27-wave0-contract-ledger`.
- The manifest's `backup` path identifies saved differing destination files.
- A supplemental manifest records later reference-selection and documentation
  updates without replaying the large base copy. Destination-only files remain.
- Upstream reference tests are excluded by the outer `conftest.py`; upstream
  files and license remain byte-identical. The removed text3d regression is
  verified against the prior manifest before removal, not silently deleted.

Root code graphs and the dedicated upstream graph are rebuilt locally in both
checkouts. Deterministic document graphs and Graphify-compatible seeds use the
existing `scratch/context_graph/` scripts without model/API calls. Local graph
caches are not committed or treated as product acceptance evidence.

### Maintenance Verification

- Rebuilt primary CodeGraph: 948 files, 21,613 nodes, 58,435 edges; up to date.
- Rebuilt source CodeGraph: 936 files, 21,416 nodes, 58,072 edges; up to date.
- Separate upstream index: 183 Python files; `Composicion` resolves to the
  pinned `core/composition.py`, while the root `ScheduleGenerator` resolves to
  SCAFFOLD's current generator. Root graph differences reflect retained extras.
- Docs graph: primary 237 nodes / 2,720 edges; source 233 / 2,687. Both include
  this receipt and the third-party policy. Graphify seeds were regenerated.
- All 247 imported files match the pinned manifest SHA-256; no text3d test is
  imported. Pytest collection at the reference folder collects zero tests.
- Compared 1,590 tracked source files: zero unexpected differences. The three
  independently regenerated docs-graph outputs differ intentionally by checkout.
- `git diff --check` reports no whitespace errors; Git's existing CRLF warnings
  are not content or upstream hash failures.
- Final verification chains the completed full base hash receipt with current
  supplemental hashes, checks every included path still exists in both
  checkouts, and independently verifies reference bytes and both graph seeds.
  `scratch/verify_repository_sync.ps1 -FullRehash` is available for a full
  rehash of both current checkouts; the normal delta audit avoids repeatedly
  reading approximately 10 GB of unchanged evidence. This is maintenance proof,
  not a shortcut for Phase 28I live artifact gates.
- Temporary full upstream clone remains only under the ignored source scratch
  directory because its deletion was blocked by the execution policy. It is
  neither in the imported 2D snapshot nor copied into the primary checkout.

Acceptance for this maintenance is scoped to pin/license/hash verification,
safe working-file synchronization, and usable current navigation indexes.
It does not test imported upstream runtime behavior or change CAD formulas.

## Preserved Product Work And Acceptance Limits

The panel-support change from the previous request remains in the source and is
included in the sync. Electrical-model/schedule tests passed 86 locally, including
seven new phase/readability tamper cases. Controlled 1P/3P XLSX outputs were
printed with LibreOffice for review. The broad generator run still exposed six
CAD failures outside the panel-support change; those remain open. Cloud/live,
native deployed-byte and human acceptance are not claimed by this maintenance.
The pending push/live oracle work remains in the Phase 28I execution backlog.
