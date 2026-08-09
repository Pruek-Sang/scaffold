# Phase 28 Formula Ownership Inventory

| Domain value | Intended owner | Current implementation | Baseline issue |
|---|---|---|---|
| circuit connected load/current | electrical calculator/orchestrator | calculator-owned `electrical_document.py`; drawing model requires resolved values | local formula oracle PASS; DB/live pending |
| breaker selection | `calculators/breaker_sizer.py` | calculator-owned compatibility projection only | local formula oracle PASS; profile-custom rating support pending |
| wire/ampacity | `calculators/wire_sizer.py` | calculator-owned compatibility projection only | local formula oracle PASS; route/derating live proof pending |
| conduit sizing | `calculators/conduit_sizer.py` | calculator-owned compatibility projection; drawing model requires source value | local formula oracle PASS; compatibility profile evidence pending |
| demand factor/load | `calculators/demand_factor.py` and run profile | calculator-owned manifest; stale unversioned aggregates are audited and recomputed | local formula oracle PASS; live proof pending |
| voltage drop | `calculators/voltage_drop.py` | calculator plus model fallback/normalization | duplicate formula path |
| WSFU/DFU and pipe sizing | sanitary calculator/profile | route model normalization/synthesis consumes values | verify no silent recompute |
| drain slope | sanitary calculator/profile | model consumes labels/values with derived fallback | evidence manifest missing |
| areas/quantities | architecture/BOQ calculators | design-run persistence still duplicates floor rows and uses fixed `15 m` cable estimate | FAIL; next Wave 28-1 slice |
| structural loads/footings | civil calculators | reports consume calc results | independent oracle missing |

Wave 28-1 exit requires formula ID/version, profile ID/hash, inputs, outputs,
units, rounding, source refs and status for every shared artifact value.
