# Phase 28 Reference Matrix

| Output | Runtime source | Composition reference | Required proof |
|---|---|---|---|
| Canvas/Floor Plan | Architecture snapshot + selected layout variant | Obsidian items 5-7; geometry/drawing convention | stable fit, room IDs/areas/dimensions parity |
| RCP F1/F2 | room polygons + persisted/derived lighting model | Obsidian item 1 | ceiling grid, lights, circuits, scale, source status |
| Roof Plan | footprint + roof profile/pitch/overhang source | Obsidian item 2 | ridge/hip/valley, pitch, drainage, dimensions |
| Site Plan | lot geometry/orientation/setbacks + footprint | Obsidian item 3 | boundary, access, utilities, north, dimensions |
| Sections/Elevations | persisted section lines + same architecture snapshot | Obsidian item 4; DXF convention | levels/openings/roof/foundation and transform parity |
| SLD | ElectricalLedger | Phase 27 manual SLD reference | topology, circuit IDs, protection/wire labels |
| Load Schedule | ElectricalLedger | Phase 27 one/three-phase examples | 100% actual rows, formulas/totals/phase balance |
| Pipe Layout | SanitaryLedger + architecture snapshot | Phase 27 pipe references | fixture/route/diameter/slope/stack parity |
| Composite DXF | all discipline ledgers + drawing models | DXF composition spec v2 | one DXF/floor, canonical layers, XDATA, manifest |

Reference images are never accepted as runtime data sources.

