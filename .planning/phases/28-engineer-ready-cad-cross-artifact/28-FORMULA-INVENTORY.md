# Phase 28 Formula Ownership Inventory

| Domain value | Intended owner | Current implementation | Baseline issue |
|---|---|---|---|
| circuit connected load/current | electrical calculator/orchestrator | calculator plus `electrical_models.py` fallback | duplicate ownership |
| breaker selection | `calculators/breaker_sizer.py` | called from calculator and drawing model | drawing model calculates |
| wire/ampacity | `calculators/wire_sizer.py` | called from calculator and drawing model | drawing model calculates |
| conduit sizing | `calculators/conduit_sizer.py` | calculator plus model default 20/25 mm | fallback lacks evidence |
| demand factor/load | `calculators/demand_factor.py` and run profile | calculator plus residential fallback in model | duplicate formula path |
| voltage drop | `calculators/voltage_drop.py` | calculator plus model fallback/normalization | duplicate formula path |
| WSFU/DFU and pipe sizing | sanitary calculator/profile | route model normalization/synthesis consumes values | verify no silent recompute |
| drain slope | sanitary calculator/profile | model consumes labels/values with derived fallback | evidence manifest missing |
| areas/quantities | architecture/BOQ calculators | generators still format and some normalize | audit required |
| structural loads/footings | civil calculators | reports consume calc results | independent oracle missing |

Wave 28-1 exit requires formula ID/version, profile ID/hash, inputs, outputs,
units, rounding, source refs and status for every shared artifact value.

