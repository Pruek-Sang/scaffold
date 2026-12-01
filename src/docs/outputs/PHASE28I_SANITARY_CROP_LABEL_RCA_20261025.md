# Phase28I Sanitary Crop Label Ownership RCA

Status:ROOT_CONFIRMED / RED_REQUIRED. Full Goal and bathroom B1-B10 unchanged.
V1 source audit uses actual delivered prior/current ZIPs,not pixels alone.

## Actual Evidence

Prior expanded ZIP40dcd3d4988201664f39ed405da635e11120aa4be384eae1c9e08f1a15a61742
P212 crop[825,9435,7175,17195.9047619048]. Raw model S-TEXT labels are bound
to floor_drain center(2939,18078.1),200x200mm and shower(3443,17638.1),900x900mm.
Both complete fixture footprints are outside the crop. Yet printed label bounds
overlap it and get selected independently. These are SANITARY_FIXTURE markers,
not pipe direction tags or route callouts. Actual kitchen sink paper name/code
also present and correctly owned. Latest ZIP45f9c1... has no raw leaked labels
because its different actual crop/layout avoids the overlap;this does not fix
the algorithm. Audit receipts:p212-prior-source-ownership-bound-20261025.json
and p212-current-source-ownership-bound-20261025.json in scratch.
First diagnostic runs used incorrect schema keys and were execution errors,
not product RED;first unbound diagnostic is not ownership acceptance evidence.

## Root Owner / General Fix Contract

discipline_dxf_package._sanitary_plan_zone_source restricts S-FIXT contours
and SANITARY_FIXTURE_CALLOUT by _complete_sanitary_fixture_ids. It does not
apply that ownership to raw SANITARY_FIXTURE TEXT/MTEXT on S-TEXT. Bounds-only
selection therefore imports a neighboring label without its owner geometry.

MUST bind raw fixture annotations to the same complete-fixture inventory as
their contours. Keep them in the owning crop,not globally deleted. Preserve
crossing pipe/vent/riser geometry and route annotation policy;fixture_id on a
route is not itself grounds to remove a crossing pipe or its legitimate label.
Do not change source/device coordinates,fixture size,scale,text size or hash.
No project-ID/coordinate special casing. Preserve overview and schedule counts.

## RED / Acceptance

Unit real ezdxf geometry with outside,partial and fully owned fixtures;TEXT/
MTEXT,rotated profiles,owned-zone replay and crossing-route controls. Actual
selection must reject orphan fixture labels while retaining source entities
unchanged and showing them in the owning crop. RED before production edit.
Then sanitary crop/truth/leader regression,actual source replay/API/native,
scale/readability and full Goal gates. Historical images remain immutable.

## Local Implementation And Honest Test Classification

Initial6FAIL includes2false source-mutation assertions from encode_base64:
ezdxf serialization updates document header GUIDs. Not2product defects. The
source immutability assertion now compares every actual entity DXF tag/XDATA
using TagCollector,without writing the document header. Corrected real RED:
4FAIL2PASS3.41s for out-of-crop/partial fixture TEXT/MTEXT. In-crop controlsPASS.
Small general selection fix adds raw SANITARY_FIXTURE TEXT/MTEXT to the existing
complete-owner restriction. Route geometry is unaffected,including shared
fixture_id. Owning-crop labels/contours stay present;source entities unchanged.
Combined crop/sanitary leader/CAD truth1026PASS73.92s,exit0,0errors/skips;
scratch/sanitary-crop-label-regression-20261025.log/xml. RuffPASS and diff-check
exit0(with line-ending warning only). Rotated-profile/extended shape coverage
remains to be added,not implied by these6axis-aligned controls.

Full actual old-source replay initially failed before generation because the
API source capture precedes export creation and has export_id unset. This is
replay setup failure,not evidence that product export lost its ID. Replay now
requires original actual package,checks project/spec/run equality and binds
its actual persisted export_id. No fabricated UUID or skipped source guard.
Original source bytes stay unchanged. Fresh replay outcome must be recorded
after its terminal run;current actual API/native44 before this crop fix remain
historical,not relabeled as this revision's native output.

## Exact Original Source Replay Result

Real full DXFGenerator replay completed exit0 with truth PASS/errors[].
Output:scratch/sanitary-crop-label-frozen-bound-replay-20261025/package.zip,
SHA2567d3a7ca0519d02ad276a5d4d388c87b6a6c8b3d33866cd6e29b51598e93c428f.
Original source bytes fdc38cf675b10aac1d5b5f79131079eb85c05036260dd2951fb7121aa091056d
unchanged;actual original export ID bound from same-project/spec/run manifest.
This is frozen real-API-source regeneration,NOT a newly persisted/downloaded
API export or Cloud run. New proof:p212-fixed-source-ownership-bound-20261025.json.
P212 now has only kitchen sink name/code paper callouts;no raw model shower/
floor-drain labels. Independent original/new drawing composition comparison is
exactly equal;all13fixture contour identities remain;route source inventory40.
Neighbor shower/floor drain actual contour instances remain on P201/P211/P702,
not deleted globally. Exact full delivered truth PASS is separate from Ref80.
1151runtime sources/dependencies verified unchanged after regeneration against
sanitary-crop-label-replay-runtime-freeze-20261025.json SHA256
4b8705684fb8bf03b9db780148f07d4e7d96bd233b149a23f9818462960d5f6d.
Native replay currently requires its own terminal receipt/readback before any
native/visual claim;prior44API-native images are pre-fix and stay historical.

## Native Exact Replay Checkpoint

Fresh same fixed ZIP native4primary files44pages(A9/E18/P15/S2),open AUDIT0/0,
save/reopen AUDIT0/0 and plot completed. Root:acceptance-runs/sanitary-crop-
label-frozen-native-20261025. Generic scale/drafting/panel/sanitary schedule
readersPASS44,errors[];RCP21arc legsPASS. Receipts:sanitary-crop-label-native-
generic-20261025.json and sanitary-crop-label-native-rcp-20261025.json.
Exact1151runtime manifest verified unchanged again after native/readback.
Viewed actual P212 PNG:no orphan SHOWER/FLOOR_DRAIN labels. Both actual native
before/after images copied byte-exact into new Obsidian review note;not edited.
This closes the observed V1 root cause for the exact old frozen-source cohort,
not universal crop/rotated-profile/full Ref80/new bathroom acceptance. Source
unchanged fixture13/routes40 proof separate from engineering certification.
No new API/cloud execution after this crop fix;prior API1native44 snapshot is
historical. Extra2legacy floorDXFs not native-plotted. Full regression/remaining
calculator/mapper/finish-grid/bathroom/Ref80/CI/exact-SHA Cloud/live OPEN.
