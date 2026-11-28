# Phase 28I Batch B preliminary roof connection design, 26 November 2026

The original CAD gates remain open. The Batch B frame in the archived drawing-set model supplies member identities, cuts, sections, coordinates and signed actions. A separate detail DXF shows the alternative in the same global millimetre coordinates. It is a component design study for the declared analytical fixture. Fabrication and construction acceptance remain open.

## Geometry and calculated results

Direct flat fillet welds between existing cut faces could be evaluated at 20 of the 50 purlin ends. Sixteen groups meet the weld criterion under G and UP. Four exceed it, with a peak utilization of 1.454. At the other 30 ends this method could not place a group capable of resisting all moment directions. The direct-weld package preserves this result when reopened and recomputed. It carries the original roof warnings.

The alternative introduces a closed faceted steel node at each junction. Each incoming RHS meets a separate flat receiving plate, provisionally 12 mm S355J2+N. The proposed RHS is Celsius S355NH, 200 × 100 × 6.3 mm. Receiving faces clear the maximum weld toe by 10 mm in the trial geometry. The cutback calculation keeps each patch behind all adjacent receiving planes. Welds follow the four flat portions of the RHS, with no credit for its rounded corners. The trial selects an effective throat between 3 and 4.4 mm subject to the leg fitting the RHS wall. Effective length and weld resistance follow the simplified method in section 8.3.3. [SCI P362](https://steelconstruction.info/upload/Wiki-Files/6/6a/SCI_P362.pdf) · [Tata Steel Celsius section geometry](https://www.tatasteeluk.com/sites/default/files/pimcore_doc/tata-steel-uk-celsius-overview-brochure-en.pdf)

| Members meeting at one node | Nodes | RHS ends | Peak weld utilization under trial factored gravity |
|---|---:|---:|---:|
| Purlin, rafter | 4 | 8 | 0.367 |
| Purlin, two rafters | 6 | 18 | 0.550 |
| Two purlins, rafter | 8 | 24 | 0.658 |
| Two purlins, two rafters | 12 | 48 | 0.987 |
| Eave beam, two rafters, tie | 4 | 16 | 0.520 |
| Two eave beams, two rafters, tie | 4 | 20 | 0.653 |
| Two eave beams, two rafters, tie over a column head | 4 | 20 | **1.283** |

All 154 alternative weld groups meet the component screen for the fixture's G and UP actions. The maximum utilization over those cases in the independently sized G/UP trial is 0.987. The additional gravity trial treats self-weight, covering and fixed equipment as adverse permanent actions with factor 1.35 and roof live load as the single leading variable action with factor 1.5. It uses the original frame's restraints. It does not establish site wind, the complete load envelope or the modified assembly's stiffness. [SCI P362, section 2.3 and Table 2.1](https://steelconstruction.info/upload/Wiki-Files/6/6a/SCI_P362.pdf)

Two eave ends fail under this additional case even with 4.4 mm throats. At N0023 the member is `19e9b8de-48da-5a58-ab4b-716082555aa2`. At N0025 it is `02008b9c-c9fc-5645-bac8-3c7ee2f744c6`. An alternative prepared complete-penetration joint gives a preliminary elastic axial-plus-bending normal stress bound of 160.57 MPa in each adjoining RHS. Qualifying that alternative requires checking the receiving plate and its through-thickness stresses, combined shear, groove and root access, weld properties and inspection. It has no whole-joint rating. [SCI P362, section 8.3.4.1](https://steelconstruction.info/upload/Wiki-Files/6/6a/SCI_P362.pdf)

## Four column heads

The initial convex node interfered with each concrete head by 58.88 mm. A revised 220 × 220 mm pocket around each 200 × 200 mm head keeps every incoming receiving patch outside the pocket. The enclosing geometry covers all four corners of the trial 150 × 150 mm seat at the original bearing elevation. The shortest RHS body between revised cut faces is 396.78 mm. The detail DXF includes the pocket and embedded plate outlines. Pocket wall seams, erection access, reinforcement and seat stiffness still need verification.

The trial uses a centred Peikko WS 150×150-285 with four anchors on a 90 mm square. The table gives independently minimized necessary tensile demands. The equilibrium model allows unlimited concrete compression anywhere within the plate, which is favourable. Shear and torsion were also screened with no friction credit. The values below do not establish a design resistance. [Peikko WELDA manual, tables 5 and 8 and section 2](https://www.peikko.com/products/product/welda-anchor-plate/)

| Column centre X, Y (mm) | G total tension ≥ (kN) | UP total tension ≥ (kN) | Trial factored gravity total tension ≥ (kN) | Trial peak tension in one stud ≥ (kN) |
|---|---:|---:|---:|---:|
| 500, 1500 | 71.60 | 19.94 | 101.58 | 40.63 |
| 500, 4500 | 71.60 | 19.94 | 101.58 | 40.63 |
| 4500, 1500 | 154.49 | 31.17 | 218.08 | 87.23 |
| 4500, 4500 | 154.49 | 31.17 | 218.08 | 87.23 |

The 18 February 2026 assessment identifies W6 anchors for WELDA Strong. Table 5 gives 111 kN characteristic tensile resistance for the 16 mm W6 stud and a default steel partial factor of 1.4. The trial design resistance is 79.29 kN per stud. At both heads with X = 4500 mm, even the most favourable equilibrium distribution needs a stud force of at least 87.23 kN. Reject this candidate for that load path and combination. The two heads at X = 500 mm still require checks for the full connection. Further options include a collar transmitting moment into the column below the seat or an explicitly redesigned restraint with the frame reanalysed. Either changes the load path and requires a separate model and reinforcement check. [DIBt ETA-16/0430, Annex A3 and Annex C1](https://www.dibt.de/pdf_storage/2026/ETA-16%210430%288.06.01-20%2126%29e.pdf)

The 55 mm nominal anchor edge distance leaves 5 mm over the listed minimum. Supplier Table 8 assumes a single action and edges sufficiently distant for edge failure to be excluded. Its 163 kN centred tensile entry represents a different loading condition. A combined steel, concrete, reinforcement, plate and seat calculation on the four-edged head is needed. The manufacturer's manual also gives manufacturing tolerances for the anchors. [Peikko WELDA manual, pages 6, 10, 13–14, 18 and 22–23](https://www.peikko.com/products/product/welda-anchor-plate/)

## Reproduction and acceptance

Evidence directory: `scratch/acceptance-runs/phase28i-fitted-joints-20261126/` on the canonical worktree.

| Artifact | What was verified |
|---|---|
| `batch-b-connection-trial-cad.zip`, `batch-b-connection-trial-floor-plan.pdf`, `connection-design-trials.json` | Fresh standard CAD and PDF export of the original geometry with 20 direct-weld groups. Frame, welds and four heads recomputed from the archive. Paired/unpaired local CAD FAIL. PDF PASS/NEEDS_EVIDENCE respectively. |
| `connection-hub-trial.json`, `connection-hub-recessed.json` | First and revised receiving-face geometry and the original two load combinations. |
| `batch-b-preliminary-joint-details.dxf`, `connection-hub-str.json` | Revised 3D detail layout and all three cases. Reopening the DXF verified 1,341 identified lines. Face centres, member axes and weld coordinates from DXF and actions recomputed from the source CAD reproduced all 462 weld checks. |
| `connection-design-original-a6.xml` | The two unchanged original assertions fail on four elevations and ROOF-PLAN. Both A6 replay cases pass. Local, pre-release evidence. |

The scratch entry points are `phase28i_batch_b_connection_design.py` (original ZIP, report, `--export-dir`) and `phase28i_batch_b_hub_trial.py` (direct-weld ZIP, report, `--recessed-heads --factored-gravity --detail-dxf <path>`). Retain the original source for replay.

Closing the gate requires a verified transfer from every connected RHS wall through the receiving plates, seams and seat to the column. Check plate bending and buckling, local RHS failure, manufacturing tolerances, corner and seam access, clashes beyond each node, anchor interaction at the actual edges and the column reinforcement. Reanalyse the changed loads, rigid offsets, actual restraint stiffness and service displacements. Freeze the resulting source in New Run and repeat CAD, A6/A7 and the paired/unpaired gates on the same state. Removing one verified end or support, or increasing the applied load beyond capacity, must restore the roof warning.
