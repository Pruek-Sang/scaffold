# CP3–CP5/r01 Walkthrough & Handoff — #131 (36-Cell Matrix) & #140 (P1–P7 BOQ Price Trace)

- **Status:** `SUBMITTED · READY FOR REVIEW` (code/tests/audit verified 6/6 GREEN on `b664f3b1`; live Neon cutover & ticket closing `BLOCKED` on Lead/Owner sign-off)
- **CircleCI Workflow:** [db3b5b94-69dd-4669-81d7-36cde8f86dba](https://app.circleci.com/workflow/db3b5b94-69dd-4669-81d7-36cde8f86dba)

## Summary

- Audited all 36 cells (`C038–C046 × 4 fixed-frame runs: MUJI L/R, HIP L/R`) directly from real CircleCI readback JSONs with independent Decimal arithmetic parity (`0.00 THB` subtotal delta across all 4 runs).
- Confirmed from live source code why 28 Phase 28H rows are unpriced in Fast (`scratch/ci/regression.py:243-249` omits `seed_geometry_type_catalog.py` that Gateway runs at `.circleci/config.yml:518`).
- Implemented `boq_price_trace.py` + 4 tests in `test_boq.py` proving DB12 MOC ton→kg traceability (`1,384.25 kg × 22.30 = 30,868.775 THB` material-only), PPR linear vs whole-stick single-policy conversion, negative guards rejecting `ELEC-THW-25` (`2.5` vs `25 mm²`), `PN10` vs `PN20`, `unverified`, missing `vat_basis`, labor/Factor-F double-counting, and cross-book subtraction — with zero Neon DB mutations and zero fake prices.
