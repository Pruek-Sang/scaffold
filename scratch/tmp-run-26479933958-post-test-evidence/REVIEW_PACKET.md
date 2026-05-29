# Post-Test Review Packet — 20260526-231936

**Verdict:** NEEDS_EVIDENCE
**Gateway:** https://scaffold-gateway-rc5mtgajza-as.a.run.app

## Coverage Matrix

| Doc Code | Status | Rationale |
|----------|--------|-----------|
| mapping.floor_count | NEEDS_EVIDENCE | LLM did not extract floor_count from canonical brief. Owner: AI-team. Unblock: i |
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
| X3 | NEEDS_EVIDENCE | Export generated but no source data found for X3. Mapping keys checked: ['lot_ar |
| X2 | PASS | Export generated + source data present. Keys: ['validation_status'] |
| owner.zip | NEEDS_EVIDENCE | ZIP package missing manifest.json. Files: ['owner/01_flr_plan_pdf.pdf', 'owner/0 |
| owner.zip/cover.pdf | NEEDS_EVIDENCE | ZIP package missing cover.pdf. Files: ['owner/01_flr_plan_pdf.pdf', 'owner/02_bo |
| engineer.zip | NEEDS_EVIDENCE | Seed account cannot download engineer package (403). Response: {"detail":{"code" |
| contractor.zip | NEEDS_EVIDENCE | contractor package incomplete (409). Response: {"detail":{"code":"contractor_pac |

## Artifact Index
Total: 19

- **OWNER-SUMMARY** (PDF): 31004B, sha256=4dd5f69267fa1591..., parser=PASS
- **STR-CALC** (PDF): 35762B, sha256=7ad8e952c8c57579..., parser=PASS
- **PUMP-CALC** (PDF): 32694B, sha256=3c0184242b085880..., parser=PASS
- **SLD** (PDF): 28294B, sha256=5fd2a9abb8b2da7c..., parser=PASS
- **FLR-PLAN-PDF** (PDF): 20150B, sha256=65f466fa4cb438b3..., parser=PASS
- **PIPE-LAYOUT** (PDF): 22390B, sha256=83e12f862d6c06db..., parser=PASS
- **BOQ-ARCH** (XLSX): 7627B, sha256=7637697273309a94..., parser=PASS
- **BOQ-ELEC** (XLSX): 7311B, sha256=9b52eab651fee96a..., parser=PASS
- **BOQ-SAN** (XLSX): 7136B, sha256=b233bb4932291463..., parser=PASS
- **BOQ-CONC** (XLSX): 7633B, sha256=a1a628f541108642..., parser=PASS
- **BOQ-DW** (XLSX): 7147B, sha256=04b6734dbd8003ac..., parser=PASS
- **LOAD-SCHEDULE** (XLSX): 6639B, sha256=b0d01462ac0b9715..., parser=PASS
- **FIXTURE-SCHEDULE** (XLSX): 6383B, sha256=0f8f68cacfdd7f24..., parser=PASS
- **REBAR-SCHEDULE** (XLSX): 6787B, sha256=b859de9524fa808e..., parser=PASS
- **FLR-PLAN-DXF** (DXF): 67122B, sha256=876b5d3bf4cee05c..., parser=PASS
- **AUTOLISP** (LSP): 8124B, sha256=40d3151fccb6081b..., parser=PASS
- **C4** (PDF): 20338B, sha256=fcb165b295fdbfc3..., parser=PASS
- **X2** (PDF): 26202B, sha256=ebecf64f7eb98d43..., parser=PASS
- **owner.zip** (ZIP): 72332B, sha256=6363cd2e91e4f9c3..., parser=PASS

## Negative Controls
Total: 5

- engineer_zip_role_check: status=403, expected=200 (but 403 acceptable for role restriction), passed=True
- cross_user_zip_download: status=404, expected=401/403/404, passed=True
- invalid_token: status=401, expected=401/403, passed=True
- nonexistent_project: status=404, expected=404/403, passed=True
- cross_account_project_access: status=404, expected=404/403, passed=True