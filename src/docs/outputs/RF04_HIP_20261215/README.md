# RF04 · SC-2F-HIP · 15 December 2026

**PRELIMINARY / NOT FOR CONSTRUCTION — ต้องให้วิศวกรตรวจสอบและลงนามก่อนก่อสร้าง**

Source `b6953a83` on Canvas Detail. [Audit data and all priced lines](audit.json) contains the two Run IDs, source Spec IDs, SHA-256 of each FLR-PLAN-DXF archive, original gate results and engineering gaps. [MUJI control case](../RF04_MUJI_20261215/README.md). Construction evidence remains 13/40.

## Brief and area policy

Use the optional SC-2F-HIP 1.0.1 selection and confirm measured preliminary area in Brief. The local paired API tests use 16 × 22 m land, south frontage, two storeys, four bedrooms including one downstairs, three bathrooms, six occupants and two cars. The 5 million THB brief is a budget. The selected reference image alone does not authorize a run.

The 192 m² interior target exceeds the 170.50 m² theoretical ceiling even before walls and stairs. At 10.50 × 11.00 m the measured interior is **121.8289 m²**. The remaining 70.1711 m² is disclosed. No rooms or enclosed balcony have been added to bridge that gap. The checked lower bound is 10.40 × 10.90 m.

| Floor | Gross | Interior | Walls | Thresholds | Parking | Open terrace | Stair | Void |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 115.50 | 61.6757 | 9.2310 | 2.9775 | 31.9225 | 0 | 9.6933 | 0 |
| 2 | 115.50 | 60.1532 | 11.8245 | 1.9065 | 0 | 31.9225 | 1.344975 | 8.348325 |

All areas are in m². The 9.1602 m² slab cut comes from the stair solver in millimetres. Its intersection with the finished shaft gives 8.348325 m² of net void. The residual 1.344975 m² belongs to the upper stair. These add to 9.6933 m². FFL is 0 and 3 m. Local sills were checked against world levels once.

## Plans from the actual Canvas component

| Floor | Parking left | Parking right |
| --- | --- | --- |
| 1 | ![Floor 1 left](hip-plan-left-1.png) | ![Floor 1 right](hip-plan-right-1.png) |
| 2 | ![Floor 2 left](hip-plan-left-2.png) | ![Floor 2 right](hip-plan-right-2.png) |

Chromium rendered CanvasViewport with each run's canvas-data response. All 8 and 11 room labels resolved with 15 treads and both passages. In both reflection directions the 19 pairs of room polygons were compared by symmetric difference, including finished faces. Wall endpoints, opening spans and handing, 18 column locations, 9 footings, 3 landings, 15 tread polygons, slab opening and section lines agree. Site vertices and frontage remain fixed. B-B follows the shaft, A-A crosses the lower plan. R1 is the 25° hip roof. The upper terrace occupies the carport footprint. The separate R2-CARPORT topology belongs to the MUJI case.

## Export checks

| Hand | CAD truth | Semantic presence | Strict sheets passed | Gap codes | Acceptance | Cross-artifact |
| --- | --- | --- | ---: | ---: | --- | --- |
| left | PASS | FAIL | 1/12 | 22 | NEEDS_EVIDENCE | NEEDS_EVIDENCE |
| right | PASS | FAIL | 1/12 | 22 | NEEDS_EVIDENCE | NEEDS_EVIDENCE |

Both ZIPs were checked for CRC, identity, six DXFs, four elevations, A-A, B-B and the roof plan. Source agreement does not establish completeness. The unresolved sheet markers and scorecards are preserved in audit.json. Native and human review remain outstanding.

The 5.50 × 5.50 m parking clearance, 2.40 m vehicle opening and 0.05 m separation below the calculated beam are model-specific. Negative tests reject a deeper intrusive beam and stale takeoff. Two aligned stair windows of 1.80 × 1.50 m and terrace openings above a 1.10 m upstand are preliminary assumptions. Glazing, guards, headroom, load path, rainwater drainage, road width and engineer approvals still require review.

## LP-1 and priced extract

Without a cabinet choice the right-hand panel anchor previously missed its reflection by 0.70 m. Mirroring the candidate ranking for HIP moved X from 2.855 to 3.555 m on the right, matching X 10.945 m on the left at Y 3.24 m. Mounting height remains needs_data. The 850.01 THB electrical discrepancy disappeared on rerun.

All 78 priced rows were compared as multisets by discipline, section, description, quantity, unit, rate and extended amount. The calculated amounts agree to half a satang. Architecture 96,030 THB, openings 104,000 THB, electrical 59,219 THB and sanitary 40,670 THB total **299,919 THB per hand**. This provisional extract excludes a complete structural estimate and unverified 3D route quantities. It cannot be used as a construction bid.

## Reproduction and limits

Use src/backend/tests/api/test_hip_pilot.py against local scaffold_ci. Verify the protected layout tests and the MUJI pair. Recreate each archive with FLR-PLAN-DXF for that Run ID. Fresh IDs and ZIP hashes will differ. Compare geometry and item multiplicities, not UUID equality across runs.

Local suites overlap. The broad diagnostic run passed 414/415 before veraPDF was configured. Its single PDF/A failure passed under veraPDF 1.30.4. After the LP-1 change the panel and HIP subset passed 35/35. Fast results and scoped runs are separate from the Full receipt required by ticket_gate for #130.
