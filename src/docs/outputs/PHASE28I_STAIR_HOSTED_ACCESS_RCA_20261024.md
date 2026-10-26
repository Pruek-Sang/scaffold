# Phase28I Source-Hosted Stair Access RCA - 2026-10-24

Goal ACTIVE,full original scope. Previous goal turn PROGRESS: joint actual
landing contact and whole DN glyphs repaired;176selected/10actual API/native
41pages locally checked. That did NOT fix the separating wall. Self-review only.

## Context / Data Flow

Current AGENTS,Goal attachment,28I-PLAN/STATE,STair Approach Layout RCA S5-S8,
CAD quality skill,canonical CodeGraph/docs/Graphify/BM25 context retained/read.
Original report A201 explicitly requests an actual access from Living Room,
A202 a public hallway stair arrival. Current actual native still has the wall.

Confirmed owners before code changes:
1. brief_materialization._refresh_preliminary_floor_openings derives only Room
   topology and runs before _persist_stair_sources. No actual landing/shaft
   destination enters the opening derivation/persistence stage.
2. opening_layout.derive_preliminary_openings sees a shaft-facing Room boundary
   as exterior. Its occupied spans initially empty;windows/exterior entry may
   be assigned there. Source stair adjacency must reserve those intervals.
3. geometry_runtime.Opening already permits opening_type='opening' and JSONB
   properties. No DB migration/fake Room required. Architecture snapshot
   serializes/restores properties exactly;use a versioned non-Room destination.
4. Wall gap geometry already consumes opening host/span. However
   dxf_generator.OpeningContributor treats a generic opening as a window and
   draws3long strokes across the aperture. An open passage must not have those
   strokes or an invented leaf/swing/frame.
5. _floor_circulation_evidence/public room graph reads doors only. Stair passage
   is not an exterior door or fabricated Room edge. Prove its own actual source
   host/destination/contact/aperture,not a manipulated graph count.
6. Existing door/window BOQ selection ignores generic openings;do not price a
   new door assembly. Wall/opening quantities must consume actual source spans.

## Source Recipe / Acceptance Contract

H1 Persist real full-height open passages on actual public Room walls in contact
with each actual floor_access landing. Width from stair clear_width_mm;offset
from the actual shared boundary interval. Height from actual host wall,zero
sill,no leaf/swing/frame/catalog invented. This is a preliminary open partition
bay,NOT a structural/headroom/fire approval;retain explicit review gaps.

H2 Versioned properties bind real shaft ID,landing ID,served Floor ID,stair
geometry hash and source profile. Preserve exact project/spec/floor/Room/host
lineage through frozen snapshot/CAD. Protected geometry/openings cannot be
silently replaced;infeasible/precision conflicts require reconfirmation.

H3 Reserve all actual shaft-adjacent wall intervals before placing derived
exterior doors/windows. Do not remove the only real house entry to fake access;
choose a valid exterior interval or fail. No arbitrary Room association.

H4 Render actual wall aperture and short jambs,not3strokes across it. Independent
actual API/source test verifies necessary continuous clear passage and saved
DXF crossing geometry. RED before production edits;no core mocks/suppression.

H5 Re-run related controls,real Run/Generate/Download/truth/Power/RCP and actual
native scale/text/source proofs. CI/Cloud/live and all original full-suite/Ref80
gates remain open until executed;no deploy on known RED baseline.

## Open Beyond This Dependency

No-site layout/protected-source authoring,physical headroom/structure/guard/
slab coordination,full exterior-wall interval classification and original
S7-S8 remain. An opening is not whole-building walkability/LOD350 approval.
Old calculator3FAIL6ERROR/mapper12FAIL retained. Business correctness/human CAD
editing DEFERRED,not PASS. Do not close Goal or alter old proof bytes.

## Actual RED Before Implementation

scratch/stair-hosted-access-red-20261024.log/.xml:2FAIL15.03s,exit1,
0errors/skips. Real Brief/Run/DB source has zero stair-destination openings on
both floors. Saved actual source-input JSONs retained;not a missing database or
mock fixture failure. Root ownership above recorded before production edits.
Actual nonstructural host wall height is2800mm in this source,NOT an invented
3m/2.1m height. Full-height passage follows that actual value. Explicit
is_structural=True must reject;protected source conflicts require reconfirmation.

Pure actual captured source5PASS0.88s before runtime hook;the preceding5FAIL
were missing new helper API,not5geometry defects. Exterior reservation contract
RED1FAIL5PASS1.10s preceded optional occupied-span transport and valid-entry
selection.37source/opening controls PASS0.99s. No core mocks/replaced solvers.

Actual runtime source hook2FAIL13.25s reaches the independent aperture crossing
assertion:real persisted source ID/shaft/hash/width/full2800mm host height and
landing boundary all pass,but3A-DOOR strokes block each aperture. This is genuine
downstream render RED,not a connectivity error or test import failure. Generic
OpeningContributor must emit short actual jambs only. Test strengthened to read
the saved DXF back before crossing checks;old failed receipts retained.

Actual saved/reopened DXF passage2PASS11.96s after jamb-only generic-opening
repair. Frozen destination guard then tested against a separate actual newly
generated snapshot,not reconstructed old output:8FAIL1PASS1.23s. Existing loader
accepted foreign shaft/landing/floor/hash/profile and inconsistent width/height/
sill. Add source validator at snapshot build AND restore;compare real actual
host/public Room/floor/shaft geometry rather than trusting versioned tags.
Legacy snapshots without this optional recipe keep existing gap semantics.
Actual new snapshot fixture12685bytes SHA256
f7fc7cb39fad28fbbbbb8154131738b0b7a6582fd4ebb672ca19d060f59faf81.

## Current Local Evidence - Not Release Acceptance

Actual snapshot controls42PASS3.11s,including8corrupt-source negatives and the
existing snapshot suite. Final actual API cohort12PASS375.78s,exit0,0errors/skips:
scratch/stair-hosted-access-full-export-20261024.log/.xml. Includes3complete
Run/Generate/Download power exports,2source-hosted passage/saved-DXF checks,
4public-room constraints,2actual stair approaches and1frozen MEP stair component.
No new core mocks,skips,xfail,project-ID branches or increased search budget.
The broader legacy service suite also contains old mocked adapter tests;its
counts are NOT claimed as12real API scenarios or zero-mock acceptance.

Current two-floor actual downloaded ZIP686312bytes SHA256
9e95bec154ccb6741a23e5165869c02d579eafb5a61bca682458f2b49f36eb18.
Native scratch/acceptance-runs/stair-hosted-access-native-20261024:
4actual files,A9/E17/P13/S2=41pages,open/save/reopen AUDIT0/0 and plot exit0.
Generic receipt scratch/stair-hosted-access-native-generic-20261024.json PASS,
drafting/physical scale/sanitary schedule/panel errors[]. Shared RCP receipt
scratch/stair-hosted-access-native-rcp-20261024.json PASS18actual source arc legs.
12font sidecars confirm successful exact resource release and unchanged
font/Registry hashes. No current-user Registry installation repeated.

Actual A201/A202 images inspected:Living Room/Hallway now have the source-owned
wall aperture. The1000mm wide passage uses actual2800mm host height in this
captured project. This is NOT a whole-space route/furniture/door-sweep/headroom/
fire/structure/LOD350 approval. The saved-DXF check independently verifies full
source boundary contact but only one perpendicular LINE centre-crossing for
ink clearance,not every entity over the entire aperture/free-space polygon.
The optional snapshot guard validates8tested metadata/dimension corruptions;
subtype-with-missing-metadata tampering is not yet separately proved.

New41exact native PNGs with short contract titles:
vault Artifacts/2026-10-24 Hosted Stair Access - Native CAD Snapshot.md.
Every copied image SHA binds to native receipt and exact source ZIP/identities.
Older images/comments remain unchanged;this is a fresh LOCAL snapshot only.
Independent read-only exact-owned audit18local project IDs across4cohorts:
projects/design_runs/project_specs/floors/rooms all0. Log:
scratch/stair-hosted-access-owned-cleanup-20261024.log. Not remote DB cleanup
or an audit of all unrelated/transaction-scoped service tests.

Frozen1132named source/test/dependency inputs were verified unchanged after
API/native/broad executions,before final AGENTS/status edits:
c652703554ac8d87d8892d6751fe6928890e7d7f4a49f6fa9550d467b63ef3ad.
Inventory:scratch/stair-hosted-access-runtime-freeze-20261024.json. This is
named-input evidence,not complete dirty-tree/exact-SHA Cloud verification.

## Broader RED - Exact Classification And Next Acceptance

First broad command omitted isolated DATABASE_URL:281PASS15setupERROR85.61s,
exit1. ConnectionRefused is configuration/setup evidence,not a stair RED or
Neon incident. Log:scratch/stair-hosted-access-wide-controls-20261024.log/.xml.
Correct isolated127.0.0.1:55439 rerun:291PASS5FAIL24.51s,exit1,0errors/skips.
Log/full trace:scratch/stair-hosted-access-wide-db-confirm-20261024.log/.xml.
All5remain enabled,unfixed and blocking zero-regression;not presumed preexisting.

|Test in tests/services/test_brief_materialization.py|Observed owner/root evidence|Required next proof|
|---|---|---|
|test_owned_opening_selection_survives_database_and_frozen_run:709|Partial snapshot test passes real openings but no actual ancillary stair rows;guard rejects missing referenced shaft|Query/pass actual same-project/spec shafts,retain corrupt/missing-destination negatives and exact catalog/aperture immutability;do not weaken validator|
|test_creates_rooms:862|Old assertion requires EVERY opening source_rule starts brief_room_topology;new real stair passage has its separate versioned rule|Separate exact ordinary assembly and actual passage contracts;verify all entries/host/destination/dimensions,not a broad accepted-source set. This failure is NOT a room-area assertion|
|test_room_program_changes_with_brief_counts_without_stale_rows:892|Changed fixture requests4bedrooms/2baths/2cars on existing50sq.wah inferred envelope;all finite profiles hard-bound infeasible|Prove actual envelope/6m parking constraint;use a legitimately sufficient declared lot for positive row-reconciliation,keep a separate exact infeasible-site negative. Do not silently enlarge real user land|
|test_does_not_overwrite_confirmed_rooms:1465|Confirmed Room followed by DIFFERENT spec version/program triggers protected-source reconfirmation,original profile infeasible|RCA actual protected geometry/old selected profile/stair pose vs new requested program;prove protected bytes unchanged and feasible accepted update OR exact explicit reconfirmation. Also add same-spec replay separately;do not mislabel existing failure same-spec|
|test_numeric_coercion_and_validation:1618|No-site sketch still independently packs rooms/stair,then new real passage guard finds no public host contact|Coordinate the actual no-site preliminary sketch via shared source solve without inventing site/regulatory truth or shrinking dimensions;retain numeric parsing/invalid-string behavior|

Sequence:close demonstrably stale source adapters after RED classification;
then S6 no-site/protected-source RCA +actual negative/positive workflows;rerun
the whole affected service cohort and3full real exports on the repaired inputs.
Keep all original S7 calculators3FAIL6ERROR and mapper12FAIL visible until their
current reruns/RCA actually resolve them. Do not inflate solver/routing budgets.

## Self-Review Disposition

LOCAL_COMPONENT_PROGRESS only. S5 source-hosted passage/source guard/native
checkpoint established;not all physical access acceptance closed. S6/S7/S8,
full per-sheet Ref80,all-source value/scale/lineage,exact-SHA CI/Cloud/live and
original Goal remain OPEN. Human CAD edit/business correctness DEFERRED,not PASS.
No push/deploy/Actions upload/remote DB/product RAG mutation. Self-review only.

## Final Evidence Preservation

Fresh independent generic reader terminal confirmation exit0,PASS41,all
drafting/scale/schedule/panel errors[],same existing native files and ZIP:
scratch/stair-hosted-access-native-generic-terminal-confirm-20261024.json.
Selected Ruff exit0;scoped git diff --check exit0. Post-doc1132named input freeze
b1c7566bce03bb860e733b4343a9b51abe55f26b94f4822aef2b6f36398b576b differs
from tested inventory ONLY AGENTS.md status text;all listed runtime/tests/
dependencies unchanged. Manifest:scratch/stair-hosted-access-post-doc-freeze-20261024.json.

Vault report old249681bytes preserved exactly as prefix;new253407bytes SHA256
b0a8e9e2a1195e75a35931e9fa8b5e31b7746a9eb684f5d7c3a1179922817db2.
Latest Snapshot entire previous body preserved exactly after the new pointer.
Fresh backups:scratch/vault-report-pre-hosted-stair-20261024.md and
scratch/vault-latest-pre-hosted-stair-20261024.md. Do not overwrite these with
future report state. Canonical agent CodeGraph/docs/Graphify/BM25 refresh follows
final document edits;not production RAG or Cloud proof. Goal stays ACTIVE.
