# CP3–CP5/r01 Review Packet — 36-Cell Engineering Audit Matrix (#131 C038–C046) & BOQ Price Trace (#140 P1–P7)

- **Checkpoints:** `CP3`, `CP4`, `CP5` (`r01`)
- **Tickets:** `#131` (`C038–C046 × 4 runs = 36 cells`), `#140` (`P1–P7` BOQ Price Trace)
- **Status:**
  - **Audit Matrix, Code & Tests (`boq_price_trace.py`, 4 new tests):** **`SUBMITTED · READY FOR REVIEW`** (6/6 GREEN on CircleCI [db3b5b94-69dd-4669-81d7-36cde8f86dba](https://app.circleci.com/workflow/db3b5b94-69dd-4669-81d7-36cde8f86dba) at `b664f3b1`)
  - **Live Neon Read-Only Cutover / Price-Book Promotion (`P1`/`P5` on live DB) & Closing `#131`/`#140`:** **`BLOCKED`** *(Requires Lead Reviewer + Owner approval, live Neon access policy, and Full+ROUND receipt)*
- **Branch / Commits:** `main` — `9316260d` + `a3a43258`, verified 6/6 GREEN on `b664f3b107e28b6b381edd1e037277e90c11e954`

---

## 1. Complete 36-Cell Engineering Audit Matrix (`C038–C046 × 4 Fixed-Frame Runs`)

Source runs from CircleCI fast readback (`.tmp/rf05-1217-hosted/81aaef7d-fast/exec-0002/fast/2/rf05-*.json`, unchanged under `b664f3b1`):
- `MUJI-L`: run `6a5b1a7c-392b-4b94-88a5-c8983d98daeb` (`layout_sha256`: `a302582b...`)
- `MUJI-R`: run `38cbb1c0-0f9c-4f86-8ff2-a7e6aecf2d93` (`layout_sha256`: `61b587f3...`)
- `HIP-L`: run `afe1e279-674e-46ad-91d3-020ef0aa4cd2` (`layout_sha256`: `f0256679...`)
- `HIP-R`: run `4e71affb-cce2-49a0-b3a4-73a474bbda70` (`layout_sha256`: `34627342...`)

| Item | Discipline | MUJI-Left | MUJI-Right | HIP-Left | HIP-Right | Audit Finding / Caveat |
|---|---|---|---|---|---|---|
| **C038** | Arch & Structural | `63.21 m²` int / `17.80 m²` cp; `13` beams (`123.192 kN`); `10/10` ftg PASS; Eq err `0.0/0.0 kN` | Identical (`2.3e-13 / 0.0 kN`) | `121.83 m²` int (`61.68+60.15`) / `31.92 m²` cp & terr; `24` beams (`294.132 kN`); `9/9` ftg PASS; Eq err `0.0/5.7e-14` | Identical (`4.5e-13 / 5.7e-14`) | **HIP wall-head `0.48465 kN`** (`0.27405+0.21060`, 0–50 mm gap) honestly held `NEEDS_EVIDENCE` on both hands |
| **C039** | Sanitary & Pump | `pump_w = 291.8 W`; `1` `ELEC-WATER-PUMP` (single-count) | Identical (`291.8 W`, 1 pump) | `pump_w = 332.4 W`; `1` pump; `SOIL-RISER-F01-F02` DN100 `offset_xy=0.0`, `3.6956 m²` clear (`NEEDS_EVIDENCE`) | Identical (`332.4 W`, 1 pump, `offset_xy=0.0`) | Pump load counted once; HIP riser honestly awaits OD/penetration/invert evidence |
| **C040** | Plumbing Routes | `26` rows, `missing_z = 95`, `schematic_missing_z = 0` | Identical (`26` rows, `95` missing Z) | `41` rows, `missing_z = 142`, `schematic_missing_z = 9`; `pilot_wc_axis (2.235, 12.825)`, `dist=0.06m` (`NEEDS_EVIDENCE`) | `41` rows, `missing_z = 141`, `schematic_missing_z = 9`; `pilot_wc_axis (12.265, 12.825)`, `dist=0.06m` | Missing Z preserved as `null` — zero fabricated inverts |
| **C041** | HVAC | `2 × ELEC-AC-UNIT` (`UNPRICED` pending BTU/SKU) | Identical (`2 × ELEC-AC-UNIT`) | `3 × ELEC-AC-UNIT` (`UNPRICED` pending BTU/SKU) | Identical (`3 × ELEC-AC-UNIT`) | No fabricated BTU/SKU rates |
| **C042** | Electrical | `main_a = 80 A` (`64.59 A` demand), `LP-1 (5.54, 4.19)`, `12` circuits, `C-02 = 14.14 m` (`VD 0.047%`) | `main_a = 80 A` (`64.59 A`), `LP-1 (8.96, 4.19)`, `12` circuits, `C-02 = 14.14 m` (`46.66 m` cable / `15.55 m` conduit) | `main_a = 40 A` 3P (`35.55 A`), `LP-1 (10.56, 3.595)`, `21` circuits, `C-02 = 16.72 m` (`VD 0.088%`) | `main_a = 40 A` 3P (`35.55 A`), `LP-1 (3.94, 3.595)`, `21` circuits, `C-02 = 16.72 m` | Mirror symmetry verified exact; MUJI 80A 1P breaker/panelboard rating check retained honestly `UNPRICED` |
| **C043** | Solar & EV | `solar_intent = "ready"`, `0` installed solar/EV BOQ rows | Identical (`ready`, `0` rows) | Identical (`ready`, `0` rows) | Identical (`ready`, `0` rows) | Cleanly separates `ready` from `installed` |
| **C044** | XYZ Coordination | `complete_axes = 0`, `hard_axis_intersections = []`, `panel_plan = 69 tested`, `pending_z_projections` itemized | Identical | `complete_axes = 0`, `hard_axis_intersections = []`, `schematic_risers = 3 N/A`, `trial_xyz` (`VENT-10`/coplanar) `NEEDS_EVIDENCE`, `quantity_eligible=False` | Identical (verified both hands in CP0 `2bb8b429`) | Zero false "clash-free" claims where Z is absent; `trial_xyz` excluded from BOQ |
| **C045** | Quantity Evidence | `86` rows (`26.20 m³` conc, `162.18 m²` form, `2,476.14 kg` rebar: `1,384.25` DB12 / `459.85` RB9 / `347.97` DB16 / `284.07` DB20) | Identical (exact mirror parity) | `116` rows (`66.2938 m³` conc, `382.35 m²` form, `5,722.88 kg` rebar: `3,590.06` DB12 / `975.94` RB9 / `1,051.75` DB16 / `105.13` DB25) | Identical (exact mirror parity) | Zero double-counting (columns stop at soffits, beams use net clear span) |
| **C046** | BOQ Arithmetic | `50` priced = `171,267.05 THB` (indep. sum diff = `0.00 THB`, `0` line diffs), `36` `UNPRICED` | Identical (`171,267.05 THB`, diff `0.00`, `36` unpriced) | `78` priced = `299,056.06 THB` (indep. sum diff = `0.00 THB`, `0` line diffs), `38` `UNPRICED` | Identical (`299,056.06 THB`, diff `0.00`, `38` unpriced) | Book `8ba21528-bc12-552f-b2cb-27df30cd45f3`; total `148` Fast unpriced rows (`36+36+38+38`) |

---

## 2. CP5 (`#140` P1–P7) Root Cause & Governance Implementation

### Root Cause Confirmed from Source Code (`P1` / `P5` — 28 of 148 Fast Unpriced Rows)
- `scratch/ci/regression.py:243-249` (Fast DB bootstrap) executes ONLY `alembic upgrade head` + `seed_standard_profiles.py`.
- `.circleci/config.yml:516-518` (Gateway live audit) executes `seed_standard_profiles.py` + `seed_catalog_price_v2.py` + `seed_geometry_type_catalog.py`.
- `src/database/seeds/geometry_type_catalog_seed_v1.json` IS the exact source of the 3 Phase 28H codes missing in Fast (`CIV-STRUCTURAL-CONCRETE-240-CYLINDER`, `CIV-GRADE-BEAM-FORM-FACE-AND-LABOR`, `ARCH-WALL-HEAD-SLIP-JOINT-50MM`), accounting for **28/148** unpriced Fast rows (`6 + 6 + 8 + 8`).
- Because live price promotion & Fast baseline changes require Lead + Owner sign-off on `source_meta` (VAT basis, province, labor scope), `regression.py` and live Neon DB were **NOT** mutated.

### Auditable Price Traceability Module (`src/backend/app/services/calculators/boq_price_trace.py`)
Verified in `src/backend/tests/calculators/test_boq.py` (4 new tests in `fast-regression`, 340/340 GREEN):
1. **P3–P4 Rebar DB12 Trace:** `CIV-REBAR-SD40-DB12` (`1,384.25 kg` on MUJI-L) ↔ MOC `"0401020203000000"` (`22,300.00 THB/ton` ÷ `1,000` = `22.30 THB/kg` → exact `30,868.775 THB`, rounded `30,868.78 THB`, material-only, explicit `excludes=["labor", "waste_factor", "factor_f", "vat"]`, retains leading zero!).
2. **P2–P4 PPR `0523010100100000` & Negative Spec Guards:**
   - Linear (`6 m × 52.90 = 317.40 THB`) vs whole-stick (`2 sticks × 211.60 = 423.20 THB`) enforced as single policy per total.
   - Rejects `PN10` vs `PN20` (`SPEC_MISMATCH`).
   - Rejects `ELEC-THW-25` (`1×2.5 mm²`) matching MOC `2002020300700000` (`1×25 mm²`) (`SPEC_MISMATCH`).
3. **P4 Provenance & Anti-Double-Count Guards:** Rejects `status="unverified"`, rejects missing/empty `vat_basis`, rejects adding extra labor or Factor F on turnkey/labor-included rates (e.g., Phase 28H `3,029.00 THB/m³` concrete), and preserves unpriced rows as `unit_price_thb = None` (never `0`).
4. **P7 Same-Price-Book Comparison Guard:** `compare_boq_revisions_same_book` isolates quantity deltas under one `price_book_id` and rejects cross-book subtraction (`PRICE_BOOK_MISMATCH`).

## 3. Blocked / Pending External Decisions (Honest Disclosure)

- **Live Neon DB Read-Only Snapshot & Price-Book Approval (`P1`/`P5`):** Blocked pending Owner/Lead authorization to inspect live Neon DB and approve promoting specific MOC/Phase 28H rows into a versioned company price book.
- **Full + ROUND Matrix & Closing `#131` / `#140`:** Blocked pending Lead Reviewer sign-off across CP0–CP5.
