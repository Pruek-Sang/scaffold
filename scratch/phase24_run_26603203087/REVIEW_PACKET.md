# Post-Test Review Packet — 20260528-215232

**Verdict:** NEEDS_EVIDENCE
**Gateway:** https://scaffold-gateway-rc5mtgajza-as.a.run.app

## Coverage Matrix

| Doc Code | Status | Rationale |
|----------|--------|-----------|
| OWNER-SUMMARY | PASS | validate_pdf_format passed (A4), no mojibake |
| STR-CALC | PASS | validate_pdf_format passed (A4), no mojibake |
| PUMP-CALC | PASS | validate_pdf_format passed (A3), no mojibake |
| SLD | PASS | validate_pdf_format passed (A3), no mojibake |
| FLR-PLAN-PDF | PASS | validate_pdf_format passed (A3), no mojibake |
| PIPE-LAYOUT | PASS | validate_pdf_format passed (A3), no mojibake |
| BOQ-ARCH | PASS | validate_xlsx_format passed, no mojibake |
| BOQ-ELEC | PASS | validate_xlsx_format passed, no mojibake |
| BOQ-SAN | PASS | validate_xlsx_format passed, no mojibake |
| BOQ-CONC | PASS | validate_xlsx_format passed, no mojibake |
| BOQ-DW | PASS | validate_xlsx_format passed, no mojibake |
| LOAD-SCHEDULE | PASS | validate_xlsx_format passed, no mojibake |
| FIXTURE-SCHEDULE | PASS | validate_xlsx_format passed, no mojibake |
| REBAR-SCHEDULE | PASS | validate_xlsx_format passed, no mojibake |
| FLR-PLAN-DXF | PASS | validate_dxf_format passed, ezdxf parsed, layer and unit contracts verified, no  |
| AUTOLISP | PASS | AutoLISP opened, parentheses and functions present, no mojibake |
| A6 | NEEDS_EVIDENCE | Export generated but no source data found for A6. Mapping keys checked: ['floor_ |
| A7 | NEEDS_EVIDENCE | Export generated but no source data found for A7. Mapping keys checked: ['roof_m |
| C4 | PASS | Export generated + source data present. Keys: ['footing_depth', 'footing_type',  |
| X3 | PASS | Export generated + source data present. Keys: ['lot_area_sqwah', 'lot_depth', 'l |
| X2 | PASS | Export generated + source data present. Keys: ['validation_status'] |
| owner.zip | PASS | ZIP valid, manifest.json parsed and verified audience docs. File count: 8. |
| engineer.zip | NEEDS_EVIDENCE | Engineer seed account login failed. Owner: backend-team. Unblock: seed engineer  |
| contractor.zip | NEEDS_EVIDENCE | Contractor seed account login failed. Owner: backend-team. Unblock: seed contrac |
| FLR-PLAN-DXF-CAD-QC | PASS | CAD quality oracle PASS. Checks: 18. Floors: 2. dim_source_maps: 2. All HARDENIN |

## Artifact Index
Total: 21

- **OWNER-SUMMARY** (PDF): 31182B, sha256=e0858b5e02ac79b3..., parser=PASS
- **STR-CALC** (PDF): 36044B, sha256=b0ff9d7db8e4eac6..., parser=PASS
- **PUMP-CALC** (PDF): 32698B, sha256=d9f32d8b42e91c26..., parser=PASS
- **SLD** (PDF): 28294B, sha256=d44483d795709bd0..., parser=PASS
- **FLR-PLAN-PDF** (PDF): 22116B, sha256=9b6b5d217b673af5..., parser=PASS
- **PIPE-LAYOUT** (PDF): 22392B, sha256=d0b5cdaa2baece9b..., parser=PASS
- **BOQ-ARCH** (XLSX): 7874B, sha256=b983c51eafb6a11c..., parser=PASS
- **BOQ-ELEC** (XLSX): 7312B, sha256=642cc992fee6ca26..., parser=PASS
- **BOQ-SAN** (XLSX): 7138B, sha256=43a2f2da9a6f196d..., parser=PASS
- **BOQ-CONC** (XLSX): 7879B, sha256=3ba202bdfce82f1b..., parser=PASS
- **BOQ-DW** (XLSX): 7148B, sha256=4908be8c471b46ea..., parser=PASS
- **LOAD-SCHEDULE** (XLSX): 6641B, sha256=2545851ff5ea1b21..., parser=PASS
- **FIXTURE-SCHEDULE** (XLSX): 6384B, sha256=9d9cf22404b81970..., parser=PASS
- **REBAR-SCHEDULE** (XLSX): 6788B, sha256=78ff7c30ff81e1d3..., parser=PASS
- **FLR-PLAN-DXF** (DXF): 23765B, sha256=6a01bf9d16c65a45..., parser=PASS
- **AUTOLISP** (LSP): 8612B, sha256=b0ee952d25b0b067..., parser=PASS
- **C4** (PDF): 20339B, sha256=09ea60af2389d357..., parser=PASS
- **X3** (PDF): 19937B, sha256=251d6ac8a2cac906..., parser=PASS
- **X2** (PDF): 26242B, sha256=eaab35b555d23918..., parser=PASS
- **owner.zip** (ZIP): 94223B, sha256=53910d567e39b46f..., parser=PASS
- **FLR-PLAN-DXF-CAD-QC** (DXF-ZIP): 23761B, sha256=2f9519d3267d9a5d..., parser=PASS

## Negative Controls
Total: 4

- cross_user_zip_download: status=404, expected=401/403/404, passed=True
- invalid_token: status=401, expected=401/403, passed=True
- nonexistent_project: status=404, expected=404/403, passed=True
- cross_account_project_access: status=404, expected=404/403, passed=True