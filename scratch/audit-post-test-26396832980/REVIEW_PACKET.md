# Post-Test Review Packet — 20260525-111832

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
| owner.zip | NEEDS_EVIDENCE | ZIP package missing manifest.json. Files: ['owner/01_flr_plan_pdf.pdf', 'owner/0 |
| owner.zip/cover.pdf | NEEDS_EVIDENCE | ZIP package missing cover.pdf. Files: ['owner/01_flr_plan_pdf.pdf', 'owner/02_bo |
| engineer.zip | NEEDS_EVIDENCE | Seed account cannot download engineer package (403). Response: {"detail":{"code" |
| contractor.zip | NEEDS_EVIDENCE | contractor package incomplete (409). Response: {"detail":{"code":"contractor_pac |

## Artifact Index
Total: 18

- **OWNER-SUMMARY** (PDF): 7495B, sha256=9796cace67103c85..., parser=PASS
- **STR-CALC** (PDF): 10544B, sha256=a5c7a270b5859f5f..., parser=PASS
- **PUMP-CALC** (PDF): 7063B, sha256=b548759c5d51a6d7..., parser=PASS
- **SLD** (PDF): 5132B, sha256=3ba74c96e64e67aa..., parser=PASS
- **FLR-PLAN-PDF** (PDF): 3534B, sha256=49050e11cd4c4513..., parser=PASS
- **PIPE-LAYOUT** (PDF): 2892B, sha256=d9521c861d830b98..., parser=PASS
- **BOQ-ARCH** (XLSX): 7625B, sha256=1ac36a7952830be9..., parser=PASS
- **BOQ-ELEC** (XLSX): 7311B, sha256=e958006ce346db95..., parser=PASS
- **BOQ-SAN** (XLSX): 7136B, sha256=c799f79fe082324b..., parser=PASS
- **BOQ-CONC** (XLSX): 7633B, sha256=ece4ea56897eaafe..., parser=PASS
- **BOQ-DW** (XLSX): 7146B, sha256=d2fc4f19f26b1019..., parser=PASS
- **LOAD-SCHEDULE** (XLSX): 6489B, sha256=4dd427cb47d2056c..., parser=PASS
- **FIXTURE-SCHEDULE** (XLSX): 6383B, sha256=94263147d52b5240..., parser=PASS
- **REBAR-SCHEDULE** (XLSX): 6787B, sha256=5f36db5266de4679..., parser=PASS
- **FLR-PLAN-DXF** (DXF): 73303B, sha256=cb05b9c844c0120c..., parser=PASS
- **AUTOLISP** (LSP): 7640B, sha256=6310009c2e74d928..., parser=PASS
- **C4** (PDF): 2505B, sha256=56c412d87255f615..., parser=PASS
- **owner.zip** (ZIP): 34833B, sha256=bfafe08889e84a4d..., parser=PASS

## Negative Controls
Total: 5

- engineer_zip_role_check: status=403, expected=200 (but 403 acceptable for role restriction), passed=True
- cross_user_zip_download: status=404, expected=401/403/404, passed=True
- invalid_token: status=401, expected=401/403, passed=True
- nonexistent_project: status=404, expected=404/403, passed=True
- cross_account_project_access: status=404, expected=404/403, passed=True