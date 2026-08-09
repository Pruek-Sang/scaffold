# Phase 28 Formula Ownership Inventory

| Domain value | Intended owner | Current implementation | Baseline issue |
|---|---|---|---|
| circuit connected load/current | electrical calculator/orchestrator | calculator-owned `electrical_document.py`; drawing model requires resolved values | local formula oracle PASS; DB/live pending |
| breaker selection | `calculators/breaker_sizer.py` | calculator-owned compatibility projection only | local formula oracle PASS; profile-custom rating support pending |
| wire/ampacity | `calculators/wire_sizer.py` | calculator-owned compatibility projection only | local formula oracle PASS; route/derating live proof pending |
| conduit sizing | `calculators/conduit_sizer.py` | calculator-owned compatibility projection; drawing model requires source value | local formula oracle PASS; compatibility profile evidence pending |
| demand factor/load | `calculators/demand_factor.py` and run profile | calculator-owned manifest; stale unversioned aggregates are audited and recomputed | local formula oracle PASS; live proof pending |
| voltage drop | `calculators/voltage_drop.py` | calculator plus model fallback/normalization | duplicate formula path |
| WSFU/DFU and pipe sizing | sanitary calculator/profile | calculator-owned `sanitary_document.py`; route model requires resolved fixture values and route constraints | local independent oracle PASS; DB/live pending |
| drain slope | sanitary calculator/profile | calculator-owned fixture and soil slope labels; route model consumes exact labels without formula fallback | local independent oracle PASS; DB/live pending |
| legacy sanitary riser compatibility | versioned sanitary compatibility formula | calculator projects missing legacy frozen-profile field and records formula/input/minimum/reason | local anti-tamper oracle PASS; old-project live regression pending |
| areas/quantities | architecture/BOQ calculators | route-derived cable quantity, all-floor room de-duplication and calculator-owned quantity evidence | local formula oracle PASS; DB/live pending |
| structural loads/footings | civil calculator + frozen StandardProfile | `civil.py` owns room dead/live loads, load combinations, preliminary columns/footings and material basis; `structural_document.py` independently recomputes the evidence manifest; `STR-CALC` is display-only | local formula/anti-tamper oracle PASS; reversible DB profile migration and live proof pending |

Wave 28-1 exit requires formula ID/version, profile ID/hash, inputs, outputs,
units, rounding, source refs and status for every shared artifact value.
