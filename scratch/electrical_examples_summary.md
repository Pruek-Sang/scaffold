# ACA_Mozart - Electrical Design Usage Examples Report

**Generated:** 2026-04-30 15:45:36
**Repo:** D:\Linux_Work\ACA_Mozart
**Total raw matches:** 1
**Filtered (real electrical):** 1

---

## Classification Summary

| Classification | Count |
|---|---|
|  | 1 |

## Pattern Summary

| Pattern | Count |
|---|---|
|  | 1 |

## Files with Electrical Design Examples

| # | File | Count | Types |
|---|---|---|---|
| 1 |  | 1 |  |

---
## Detailed Match Results

### tests\chaos\test_resilience.py

**Pattern:** EN: NEC code

**Line:** 79  
**Type:** TEST CASE  
**Matched text:** nec  

```
    69:         rag_url = os.getenv("RAG_URL", "http://localhost:8080")
    70:         
    71:         try:
    72:             resp = requests.post(
    73:                 f"{rag_url}/api/v1/ask",
    74:                 json={"query": "", "language": "th"},
    75:                 timeout=10
    76:             )
    77:             # Should get a response (error or otherwise), not connection error
    78:             assert resp.status_code in [200, 400, 422]
>>> 79:         except requests.exceptions.ConnectionError:
    80:             pytest.skip("RAG not running locally")
    81: 
    82: 
    83: if __name__ == "__main__":
    84:     pytest.main([__file__, "-v"])
    85: 

================================================================================
=== FILES WITH MATCHES (326 files) ===
================================================================================
1. D:\Linux_Work\ACA_Mozart\.github\copilot-instructions.md
   Patterns: EN: electrical design, EN: load calculation, EN: NEC code, EN: Thai electrical standard
2. D:\Linux_Work\ACA_Mozart\.github\workflows\docker-build.yml
   Patterns: EN: NEC code
3. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\.github\workflows\docker-build.yml
   Patterns: EN: NEC code
4. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\.vscode\settings.json
   Patterns: EN: NEC code
5. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\context\__init__.py
   Patterns: EN: NEC code
6. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\context\design_templates.py
   Patterns: EN: NEC code
7. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\context\supabase_client.py
   Patterns: EN: NEC code
8. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\display\assumptions_renderer.py
   Patterns: EN: NEC code
9. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\display\audit_document.py
   Patterns: EN: NEC code
10. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\display\compute.py
   Patterns: EN: circuit breaker, EN: NEC code
11. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\display\explainable_qc.py
   Patterns: EN: NEC code
12. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\display\qc_certificate.py
   Patterns: EN: electrical installation, EN: NEC code, EN: residential electrical
13. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\display\sld_renderer.py
   Patterns: EN: circuit breaker, EN: NEC code
14. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\formatters\audit_formatter.py
   Patterns: EN: NEC code
15. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\formatters\full_report_builder.py
   Patterns: EN: electrical design
16. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\formatters\markdown_formatter.py
   Patterns: EN: electrical design, EN: NEC code
17. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\logic\validation.py
   Patterns: EN: electrical design
18. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\mcp_adapter.py
   Patterns: EN: electrical load, EN: NEC code
19. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\mcp_client.py
   Patterns: EN: NEC code
20. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\middleware\download_guard.py
   Patterns: EN: NEC code
21. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\middleware\rate_limiter.py
   Patterns: EN: NEC code
22. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\models.py
   Patterns: EN: electrical load, EN: Thai electrical standard
23. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\routes.py
   Patterns: EN: electrical design, EN: NEC code
24. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\service.py
   Patterns: EN: electrical design, EN: electrical load, EN: NEC code, EN: Thai electrical standard
25. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\session_store.py
   Patterns: EN: NEC code
26. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\trust_log.py
   Patterns: EN: NEC code
27. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\app\utils\formatting.py
   Patterns: EN: electrical design
28. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\core\database.py
   Patterns: EN: NEC code
29. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\Docker\docker-compose.yml
   Patterns: EN: NEC code
30. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\Docker\docker-compose-local.yml
   Patterns: EN: NEC code
31. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\Docker\README.md
   Patterns: EN: NEC code
32. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\Docker\README_ACA.md
   Patterns: EN: NEC code
33. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\Docker\requirements_ACA.txt
   Patterns: EN: NEC code
34. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\docs\ACA_Implementation_Plan.md
   Patterns: EN: NEC code
35. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\docs\ACA_Mozart Copilot ใบสั่งแก้.md
   Patterns: EN: NEC code
36. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\docs\ACA_Project_Understanding.md
   Patterns: EN: load calculation, EN: NEC code, EN: Thai electrical standard
37. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\docs\openapi.yaml
   Patterns: EN: electrical design
38. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\docs\📃Qc for Codex.txt
   Patterns: EN: NEC code
39. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\docs\📜How to Design ACA_Mozart(new ver.).txt
   Patterns: EN: NEC code
40. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\docs\🔖QC ACA_Mozart .py.md
   Patterns: EN: NEC code
41. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\frontend\dist\assets\html2canvas.esm-DXEQVQnt.js
   Patterns: EN: NEC code
42. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\frontend\dist\assets\index.es-BTt9Akp9.js
   Patterns: EN: NEC code
43. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\frontend\dist\assets\index-D3v7go8u.js
   Patterns: EN: circuit breaker, EN: NEC code
44. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\frontend\dist\assets\purify.es-Bzr520pe.js
   Patterns: EN: NEC code
45. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\frontend\eslint.config.js
   Patterns: EN: NEC code
46. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\frontend\package-lock.json
   Patterns: EN: NEC code
47. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\frontend\playwright.config.ts
   Patterns: EN: NEC code
48. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\frontend\README.md
   Patterns: EN: NEC code
49. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\frontend\src\components\PDFPreviewModal.tsx
   Patterns: EN: circuit breaker, EN: NEC code
50. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\frontend\src\components\QCCertificatePanel.tsx
   Patterns: EN: electrical design
51. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\frontend\src\components\ResultViewer.tsx
   Patterns: EN: circuit breaker, EN: NEC code
52. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\frontend\src\components\SLDPDFPreviewModal.tsx
   Patterns: EN: NEC code
53. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\frontend\src\components\sld-symbols.tsx
   Patterns: EN: circuit breaker, EN: NEC code
54. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\frontend\src\components\SLDViewer.tsx
   Patterns: EN: NEC code
55. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\frontend\src\types\index.ts
   Patterns: EN: circuit breaker, EN: NEC code
56. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\frontend\vite.config.ts
   Patterns: EN: NEC code
57. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\frontend\vitest.config.ts
   Patterns: EN: NEC code
58. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\gate_way_new.py
   Patterns: EN: electrical design, EN: load calculation, EN: Thai electrical standard
59. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251129_080235.json
   Patterns: EN: circuit breaker
60. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251129_080555.json
   Patterns: EN: circuit breaker
61. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251129_081059.json
   Patterns: EN: circuit breaker
62. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_221812.json
   Patterns: EN: circuit breaker, EN: NEC code
63. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_221859.json
   Patterns: EN: circuit breaker
64. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_222614.json
   Patterns: EN: circuit breaker
65. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_223056.json
   Patterns: EN: circuit breaker
66. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_223607.json
   Patterns: EN: circuit breaker, EN: NEC code
67. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_223741.json
   Patterns: EN: circuit breaker, EN: NEC code
68. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_223958.json
   Patterns: EN: circuit breaker, EN: NEC code
69. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_224254.json
   Patterns: EN: circuit breaker, EN: NEC code
70. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_224355.json
   Patterns: EN: circuit breaker, EN: NEC code
71. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_224703.json
   Patterns: EN: circuit breaker, EN: NEC code
72. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_224808.json
   Patterns: EN: circuit breaker, EN: NEC code
73. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_225014.json
   Patterns: EN: circuit breaker, EN: NEC code
74. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_225303.json
   Patterns: EN: circuit breaker, EN: NEC code
75. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_230633.json
   Patterns: EN: circuit breaker
76. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_231809.json
   Patterns: EN: circuit breaker, EN: NEC code
77. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_232220.json
   Patterns: EN: circuit breaker, EN: NEC code
78. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_233015.json
   Patterns: EN: circuit breaker
79. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_234255.json
   Patterns: EN: circuit breaker
80. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_234610.json
   Patterns: EN: circuit breaker
81. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_235148.json
   Patterns: EN: circuit breaker
82. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251201_235909.json
   Patterns: EN: circuit breaker
83. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251202_000651.json
   Patterns: EN: circuit breaker, EN: NEC code
84. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251202_000718.json
   Patterns: EN: circuit breaker
85. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251202_001426.json
   Patterns: EN: circuit breaker
86. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251202_002027.json
   Patterns: EN: circuit breaker
87. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251202_002723.json
   Patterns: EN: circuit breaker
88. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251202_003413.json
   Patterns: EN: circuit breaker
89. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251202_005921.json
   Patterns: EN: circuit breaker
90. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251202_010536.json
   Patterns: EN: circuit breaker
91. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251202_011223.json
   Patterns: EN: circuit breaker
92. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251202_011855.json
   Patterns: EN: circuit breaker
93. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251202_020644.json
   Patterns: EN: circuit breaker
94. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251202_032934.json
   Patterns: EN: circuit breaker
95. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251202_033306.json
   Patterns: EN: circuit breaker
96. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\logs\one_shot_qa\harness_report_20251202_035025.json
   Patterns: EN: circuit breaker
97. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\⚠️ Ka FIX and Injector Fallback.md
   Patterns: EN: NEC code
98. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Analyzing and Documenting UI_UX Issues.md
   Patterns: EN: NEC code
99. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\API_Contract_Frontend.md
   Patterns: EN: electrical design, EN: electrical load
100. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Branch Visibility Clarification.md
   Patterns: EN: electrical design, EN: load calculation, EN: NEC code
101. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\chat-New Chat.txt
   Patterns: EN: electrical design, EN: load calculation, EN: NEC code
102. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Check Before NGIX\Before Test.md
   Patterns: EN: NEC code
103. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\CI Testing, Fixes, Phase 5 Prep.md
   Patterns: EN: circuit breaker, EN: electrical design, EN: load calculation, EN: NEC code
104. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\CI_CD_Debugging_Guide.md
   Patterns: EN: NEC code
105. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Complete QC Certificate Feature.md
   Patterns: EN: electrical design, EN: NEC code
106. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Completing Session Persistence.md
   Patterns: EN: electrical design, EN: NEC code
107. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Confirm VD Plan & วสท..md
   Patterns: EN: NEC code
108. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Debug Deployment and Report.md
   Patterns: EN: electrical design, EN: NEC code
109. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Debug Ka show & UI Plan.md
   Patterns: EN: circuit breaker, EN: load calculation, EN: NEC code
110. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Debug Persistent Audit Default.md
   Patterns: EN: electrical design, EN: load calculation, EN: NEC code
111. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Debugging after ArtifactRegistry.md
   Patterns: EN: electrical design, EN: NEC code
112. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Debugging Cloud Run Deployment.md
   Patterns: EN: electrical design, EN: NEC code
113. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Debugging frontend Cloud Run Deployment.md
   Patterns: EN: NEC code
114. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\ENGINEERING_LOG_2026_01_13_AUDIT_FIXES.md
   Patterns: EN: load calculation, EN: NEC code
115. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Extendtion VD summary.md
   Patterns: EN: electrical design, EN: NEC code
116. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Fix RAG Site Context.md
   Patterns: EN: electrical design, EN: NEC code
117. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Fixing Backend CI Tests.md
   Patterns: EN: NEC code
118. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Fixing Voltage Drop Distances.md
   Patterns: EN: NEC code
119. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\HANDOVER_CRITICAL_FIXES_2026_01_07.md
   Patterns: EN: NEC code
120. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Handover_LoadTable_BOQ.md
   Patterns: EN: NEC code
121. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Integrating Supabase Injectors.md
   Patterns: EN: electrical design, EN: NEC code
122. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Product Readiness & Electrical Standards.md
   Patterns: EN: electrical design, EN: NEC code
123. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Refining Audit Output.md
   Patterns: EN: electrical design, EN: NEC code
124. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Roadmap & Cleanup Plan.md
   Patterns: EN: electrical design, EN: NEC code
125. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Stateful Intelligence Roadmap.md
   Patterns: EN: NEC code
126. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Stateful_Intelligence_Handover_Log.md
   Patterns: EN: NEC code
127. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Stateful_Intelligence_Walkthrough_Session_Dec28.md
   Patterns: EN: NEC code
128. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\TECHNICAL_DEBT.md
   Patterns: EN: NEC code
129. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\UX_UI and Logic Consistency Check.md
   Patterns: EN: NEC code
130. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Verify Audit Mode Integration.md
   Patterns: EN: electrical design, EN: electrical load, EN: load calculation, EN: NEC code
131. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Verify DevSecOps Level 2.md
   Patterns: EN: circuit breaker, EN: NEC code
132. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\Verify Session Persistence.md
   Patterns: EN: electrical design, EN: load calculation, EN: NEC code
133. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\💰 plan_price_scraper.md
   Patterns: EN: electrical design, EN: NEC code
134. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\🛡️ DevSecOps Level 2 Walkthrough.md
   Patterns: EN: NEC code
135. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\QC_ACA\🧠 MEMORY - ความผิดพลาดที่ห้ามทำซ้ำ.md
   Patterns: EN: NEC code
136. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\rag_knowledge\db\# 📦 ข้อมูลอุปกรณ์ไฟฟ้าครบถ้วน — สำหรับ amadeus.md
   Patterns: EN: load calculation, EN: NEC code
137. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\rag_knowledge\knowledge_index.json
   Patterns: EN: electrical design
138. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\reproduce_vd_issue.py
   Patterns: EN: NEC code
139. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\SETUP_LOCAL.md
   Patterns: EN: NEC code
140. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\tests\explore_llm_responses.py
   Patterns: EN: NEC code
141. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\tests\one_shot_qa\ground_truth.py
   Patterns: EN: circuit breaker
142. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\tests\one_shot_qa\layer0_assertions.py
   Patterns: EN: NEC code
143. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\tests\one_shot_qa\layer1_rules.py
   Patterns: EN: circuit breaker
144. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\tests\one_shot_qa\test_cases.py
   Patterns: EN: circuit breaker
145. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\tests\one_shot_qa\test_one_shot_qa.py
   Patterns: EN: NEC code
146. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\tests\test_crud_flow.py
   Patterns: EN: NEC code
147. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\tests\test_e2e_integration.py
   Patterns: EN: NEC code
148. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\tests\test_extreme_case.py
   Patterns: EN: NEC code
149. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\tests\test_golden_stress.py
   Patterns: EN: electrical design, EN: NEC code, EN: Thai electrical standard
150. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\tests\test_local_prompt_syntax.py
   Patterns: EN: NEC code
151. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\tests\test_mcp_adapter.py
   Patterns: EN: NEC code
152. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\tests\test_rag_suite.py
   Patterns: EN: NEC code
153. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\tests\test_real_supabase_integration.py
   Patterns: EN: NEC code
154. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\tests\verify_cloud_rag.py
   Patterns: EN: NEC code
155. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\ACA_Mozart-copilot[RAG]\tests\🧪_test_full_flow.py
   Patterns: EN: NEC code
156. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\DAta\Guideline breaker_selector.py.md
   Patterns: EN: circuit breaker
157. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\DAta\Guideline compliance_checker.py.md
   Patterns: EN: NEC code
158. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\DAta\Guideline conduit_sizer.py — เลือกท่อร้อยสายอัตโนมัติ (ฉบับละเอียดสุดยอด).md
   Patterns: EN: NEC code
159. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\DAta\Guideline layout_optimizer.py — วางผังระบบไฟฟ้าอัจฉริยะ.md
   Patterns: EN: load calculation
160. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\DAta\Guideline load_calculator.py.md
   Patterns: EN: load calculation, EN: NEC code
161. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\DAta\guideline mcp calculator.md
   Patterns: EN: load calculation, EN: NEC code
162. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\DAta\Guideline MCP Core ระบบสมบูรณ์.md
   Patterns: EN: electrical design, EN: load calculation, EN: NEC code
163. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\DAta\Guideline wire_sizer.py.md
   Patterns: EN: load calculation, EN: NEC code
164. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\DAta\Pinecone_RAG_Integration_Plan.md
   Patterns: EN: NEC code
165. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\DAta\Product เก่า.md
   Patterns: EN: NEC code
166. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\DAta\Report ACA-Mozart.md
   Patterns: EN: NEC code
167. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\DAta\ข้อมูลตัวอย่างเอาไว้ดู.md
   Patterns: EN: NEC code
168. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\DAta\🏠 Production Demo.md
   Patterns: EN: NEC code
169. D:\Linux_Work\ACA_Mozart\Copilot-Mozart\pinecone_indexer.py
   Patterns: EN: NEC code
170. D:\Linux_Work\ACA_Mozart\Detail_work.md
   Patterns: EN: electrical design, EN: load calculation, EN: NEC code
171. D:\Linux_Work\ACA_Mozart\Doc\Cloud Deployment Troubleshooting.md
   Patterns: EN: NEC code
172. D:\Linux_Work\ACA_Mozart\Doc\docs_ACA_Implementation_Plan.md
   Patterns: EN: NEC code
173. D:\Linux_Work\ACA_Mozart\Doc\docs_ACA_Mozart Copilot ใบสั่งแก้.md
   Patterns: EN: NEC code
174. D:\Linux_Work\ACA_Mozart\Doc\docs_ACA_Mozart Copilot.md
   Patterns: EN: NEC code
175. D:\Linux_Work\ACA_Mozart\Doc\docs_ACA_Project_Understanding.md
   Patterns: EN: load calculation, EN: NEC code, EN: Thai electrical standard
176. D:\Linux_Work\ACA_Mozart\Doc\docs_How to Design ACA_Mozart(new ver.).md
   Patterns: EN: NEC code
177. D:\Linux_Work\ACA_Mozart\Doc\docs_QC ACA_Mozart .py.md
   Patterns: EN: NEC code
178. D:\Linux_Work\ACA_Mozart\Doc\docs_Qc for Codex.md
   Patterns: EN: NEC code
179. D:\Linux_Work\ACA_Mozart\Doc\docs_📃Qc for Codex.md
   Patterns: EN: NEC code
180. D:\Linux_Work\ACA_Mozart\Doc\docs_📜How to Design ACA_Mozart(new ver.).md
   Patterns: EN: NEC code
181. D:\Linux_Work\ACA_Mozart\Doc\docs_🔖QC ACA_Mozart .py.md
   Patterns: EN: NEC code
182. D:\Linux_Work\ACA_Mozart\Doc\HANDOVER_DOCUMENT.md
   Patterns: EN: NEC code, EN: Thai electrical standard
183. D:\Linux_Work\ACA_Mozart\Doc\Local Docker Deployment Debug.md
   Patterns: EN: NEC code
184. D:\Linux_Work\ACA_Mozart\Doc\MCP_Understanding.md
   Patterns: EN: NEC code
185. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN__ AutoCAD.md
   Patterns: EN: electrical plan, EN: load calculation
186. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN__ Electrician's Spot-Check Method.md
   Patterns: EN: NEC code
187. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN__.md
   Patterns: EN: NEC code
188. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN__🎯 Electrician's Spot-Check Method.md
   Patterns: EN: NEC code
189. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN_5) แผนปรับปรุงไฟล์ .md
   Patterns: EN: NEC code
190. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN_5).md
   Patterns: EN: NEC code
191. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN_AutoLISP ( catalog_rows.csv).md
   Patterns: EN: NEC code
192. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN_AutoLISP.md
   Patterns: EN: electrical installation, EN: NEC code
193. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN_Database (PostgreSQL_Supabase).md
   Patterns: EN: NEC code
194. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN_file.md
   Patterns: EN: load calculation, EN: NEC code
195. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN_HOW TO Design MCP.md
   Patterns: EN: NEC code
196. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN_MCP DESIGN HANDOVER DOCUMENT.md
   Patterns: EN: NEC code
197. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN_MCPtest case.md
   Patterns: EN: NEC code
198. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN_Next-step.md
   Patterns: EN: NEC code
199. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN_README_MCP.md
   Patterns: EN: electrical design, EN: NEC code
200. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN_แนวทางวิธีทำไฟล์คำนวน.md
   Patterns: EN: load calculation, EN: NEC code
201. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN_📄 MCP DESIGN HANDOVER DOCUMENT.md
   Patterns: EN: NEC code
202. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN_📐 แผนดำเนินการจริง_ จากจุดวางปลั๊ก ถึงหน้างานติดตั้ง.md
   Patterns: EN: NEC code
203. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN_📐 ข้อมูลเพิ่มเติม_ AutoCAD สำหรับงานออกแบบบ้านพักอาศัย.md
   Patterns: EN: electrical plan, EN: load calculation
204. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN_📐 คู่มือการวางอุปกรณ์และสร้าง AutoLISP (จาก catalog_rows.csv).md
   Patterns: EN: NEC code
205. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN_📐 คู่มือการวางอุปกรณ์และสร้าง AutoLISP.md
   Patterns: EN: electrical installation, EN: NEC code
206. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN_📱MCPtest case.md
   Patterns: EN: NEC code
207. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN_🗄️ แนะนำการสร้าง Database (PostgreSQL_Supabase) สำ.md
   Patterns: EN: NEC code
208. D:\Linux_Work\ACA_Mozart\Doc\MCP-tool+Auto_lisp_GEN_🗞️HOW TO Design MCP.md
   Patterns: EN: NEC code
209. D:\Linux_Work\ACA_Mozart\Doc\Migrate Frontend to Artifact Registry.md
   Patterns: EN: NEC code
210. D:\Linux_Work\ACA_Mozart\Doc\Pinecone_RAG_Integration_Plan.md
   Patterns: EN: NEC code
211. D:\Linux_Work\ACA_Mozart\Doc\plan.md
   Patterns: EN: electrical design, EN: electrical load, EN: NEC code, EN: Thai electrical standard
212. D:\Linux_Work\ACA_Mozart\Doc\PRODUCTION_OUTPUT.md
   Patterns: EN: electrical design, EN: NEC code
213. D:\Linux_Work\ACA_Mozart\Doc\PROJECT_GOD_CONTEXT.md
   Patterns: EN: electrical design, EN: electrical installation, EN: electrical plan, EN: load calculation, EN: NEC code, EN: Thai electrical standard
214. D:\Linux_Work\ACA_Mozart\Doc\PROJECT_UNIVERSAL_CONTEXT.md
   Patterns: EN: electrical design, EN: electrical installation, EN: electrical plan, EN: load calculation, EN: NEC code, EN: Thai electrical standard
215. D:\Linux_Work\ACA_Mozart\Doc\Refine Extension Plan.md
   Patterns: EN: electrical design, EN: NEC code
216. D:\Linux_Work\ACA_Mozart\Doc\RESEARCH_agent_functions.md
   Patterns: EN: NEC code
217. D:\Linux_Work\ACA_Mozart\Doc\RESEARCH_cylinder.md
   Patterns: EN: NEC code
218. D:\Linux_Work\ACA_Mozart\Doc\RESEARCH_finished.md
   Patterns: EN: NEC code
219. D:\Linux_Work\ACA_Mozart\Doc\RESEARCH_log.md
   Patterns: EN: NEC code
220. D:\Linux_Work\ACA_Mozart\Doc\RESEARCH_README.md
   Patterns: EN: NEC code
221. D:\Linux_Work\ACA_Mozart\Doc\RESEARCH_task.md
   Patterns: EN: NEC code
222. D:\Linux_Work\ACA_Mozart\Doc\RESEARCH_test_prompts.md
   Patterns: EN: NEC code
223. D:\Linux_Work\ACA_Mozart\Doc\Verify RAG-MCP End-to-End.md
   Patterns: EN: electrical design, EN: NEC code
224. D:\Linux_Work\ACA_Mozart\Doc\Walkthrough_ACA.md
   Patterns: EN: Thai electrical standard
225. D:\Linux_Work\ACA_Mozart\Doc\🐳 How to Docker Nginx.md
   Patterns: EN: NEC code
226. D:\Linux_Work\ACA_Mozart\Doc\📃Qc for Codex.txt
   Patterns: EN: NEC code
227. D:\Linux_Work\ACA_Mozart\Doc\📋_ACA_Mozart_สรุปสถานะและแผนงาน.md
   Patterns: EN: NEC code, EN: Thai electrical standard
228. D:\Linux_Work\ACA_Mozart\Doc\📜How to Design ACA_Mozart(new ver.).txt
   Patterns: EN: NEC code
229. D:\Linux_Work\ACA_Mozart\Doc\🔌 Extension RAG.md
   Patterns: EN: NEC code
230. D:\Linux_Work\ACA_Mozart\Doc\🔖QC ACA_Mozart .py.md
   Patterns: EN: NEC code
231. D:\Linux_Work\ACA_Mozart\mcp_core_v2\.vscode\settings.json
   Patterns: EN: NEC code
232. D:\Linux_Work\ACA_Mozart\mcp_core_v2\api.py
   Patterns: EN: electrical design, EN: NEC code
233. D:\Linux_Work\ACA_Mozart\mcp_core_v2\cad\__init__.py
   Patterns: EN: NEC code
234. D:\Linux_Work\ACA_Mozart\mcp_core_v2\cad\autolisp_writer.py
   Patterns: EN: electrical design
235. D:\Linux_Work\ACA_Mozart\mcp_core_v2\cad\drawing\details_generator.py
   Patterns: EN: electrical installation, EN: NEC code
236. D:\Linux_Work\ACA_Mozart\mcp_core_v2\cad\drawing\lighting_plan_generator.py
   Patterns: EN: NEC code
237. D:\Linux_Work\ACA_Mozart\mcp_core_v2\cad\drawing\panel_schedule_generator.py
   Patterns: EN: NEC code
238. D:\Linux_Work\ACA_Mozart\mcp_core_v2\cad\drawing\power_plan_generator.py
   Patterns: EN: NEC code
239. D:\Linux_Work\ACA_Mozart\mcp_core_v2\cad\drawing\sld_generator.py
   Patterns: EN: NEC code
240. D:\Linux_Work\ACA_Mozart\mcp_core_v2\cad\placement\device_placer.py
   Patterns: EN: NEC code
241. D:\Linux_Work\ACA_Mozart\mcp_core_v2\cad\routing\wire_router.py
   Patterns: EN: NEC code
242. D:\Linux_Work\ACA_Mozart\mcp_core_v2\cad\standards\standard_loader.py
   Patterns: EN: NEC code
243. D:\Linux_Work\ACA_Mozart\mcp_core_v2\config.py
   Patterns: EN: NEC code
244. D:\Linux_Work\ACA_Mozart\mcp_core_v2\context\derating_injector.py
   Patterns: EN: electrical load, EN: NEC code
245. D:\Linux_Work\ACA_Mozart\mcp_core_v2\context\ng_link_injector.py
   Patterns: EN: NEC code
246. D:\Linux_Work\ACA_Mozart\mcp_core_v2\context\solar_cell_injector.py
   Patterns: EN: NEC code
247. D:\Linux_Work\ACA_Mozart\mcp_core_v2\context\three_phase_injector.py
   Patterns: EN: NEC code
248. D:\Linux_Work\ACA_Mozart\mcp_core_v2\core\autolisp_generator.py
   Patterns: EN: electrical design, EN: electrical load, EN: NEC code
249. D:\Linux_Work\ACA_Mozart\mcp_core_v2\core\breaker_selector.py
   Patterns: EN: circuit breaker, EN: NEC code
250. D:\Linux_Work\ACA_Mozart\mcp_core_v2\core\circuit_grouper.py
   Patterns: EN: electrical design, EN: NEC code, EN: residential electrical
251. D:\Linux_Work\ACA_Mozart\mcp_core_v2\core\compliance_checker.py
   Patterns: EN: electrical design, EN: load calculation, EN: NEC code
252. D:\Linux_Work\ACA_Mozart\mcp_core_v2\core\conduit_sizer.py
   Patterns: EN: NEC code
253. D:\Linux_Work\ACA_Mozart\mcp_core_v2\core\load_calculator.py
   Patterns: EN: electrical design, EN: electrical load, EN: load calculation, EN: NEC code
254. D:\Linux_Work\ACA_Mozart\mcp_core_v2\core\pandapower_adapter.py
   Patterns: EN: NEC code
255. D:\Linux_Work\ACA_Mozart\mcp_core_v2\core\price_scraper.py
   Patterns: EN: circuit breaker
256. D:\Linux_Work\ACA_Mozart\mcp_core_v2\core\result_builder.py
   Patterns: EN: electrical design, EN: electrical installation, EN: load calculation, EN: NEC code, EN: Thai electrical standard
257. D:\Linux_Work\ACA_Mozart\mcp_core_v2\core\room_defaults.py
   Patterns: EN: NEC code
258. D:\Linux_Work\ACA_Mozart\mcp_core_v2\core\sld_generator.py
   Patterns: EN: NEC code
259. D:\Linux_Work\ACA_Mozart\mcp_core_v2\core\template_resolver.py
   Patterns: EN: electrical design, EN: NEC code
260. D:\Linux_Work\ACA_Mozart\mcp_core_v2\core\wire_sizer.py
   Patterns: EN: NEC code
261. D:\Linux_Work\ACA_Mozart\mcp_core_v2\dal\catalog_dal.py
   Patterns: EN: NEC code
262. D:\Linux_Work\ACA_Mozart\mcp_core_v2\dal\file_catalog_dal.py
   Patterns: EN: NEC code
263. D:\Linux_Work\ACA_Mozart\mcp_core_v2\docs\ACA_Project_Understanding.md
   Patterns: EN: load calculation, EN: NEC code, EN: Thai electrical standard
264. D:\Linux_Work\ACA_Mozart\mcp_core_v2\docs\AUTOLISP_PLACEMENT_DESIGN.md
   Patterns: EN: electrical installation, EN: NEC code
265. D:\Linux_Work\ACA_Mozart\mcp_core_v2\docs\AUTOLISP_PLACEMENT_FROM_CSV.md
   Patterns: EN: NEC code
266. D:\Linux_Work\ACA_Mozart\mcp_core_v2\docs\COMPLETE_DOCUMENTATION.md
   Patterns: EN: circuit breaker, EN: electrical design, EN: load calculation, EN: NEC code
267. D:\Linux_Work\ACA_Mozart\mcp_core_v2\docs\implementation_plan.md
   Patterns: EN: NEC code
268. D:\Linux_Work\ACA_Mozart\mcp_core_v2\docs\IMPLEMENTATION_SUMMARY.md
   Patterns: EN: circuit breaker, EN: electrical design, EN: load calculation, EN: NEC code
269. D:\Linux_Work\ACA_Mozart\mcp_core_v2\docs\MCP-Architecture-Understanding.md
   Patterns: EN: load calculation, EN: NEC code
270. D:\Linux_Work\ACA_Mozart\mcp_core_v2\docs\progress\.final_commit_check.md
   Patterns: EN: NEC code
271. D:\Linux_Work\ACA_Mozart\mcp_core_v2\docs\progress\.final_verification.md
   Patterns: EN: NEC code
272. D:\Linux_Work\ACA_Mozart\mcp_core_v2\docs\progress\.mvp_complete.md
   Patterns: EN: load calculation, EN: NEC code
273. D:\Linux_Work\ACA_Mozart\mcp_core_v2\docs\progress\.phase_a_complete.md
   Patterns: EN: NEC code
274. D:\Linux_Work\ACA_Mozart\mcp_core_v2\docs\progress\.phase_a_progress.md
   Patterns: EN: NEC code
275. D:\Linux_Work\ACA_Mozart\mcp_core_v2\docs\progress\.phases_a_b_complete.md
   Patterns: EN: NEC code
276. D:\Linux_Work\ACA_Mozart\mcp_core_v2\docs\progress\.plan_verification.md
   Patterns: EN: NEC code
277. D:\Linux_Work\ACA_Mozart\mcp_core_v2\docs\progress\COMPLETE_DOCUMENTATION_backup.md
   Patterns: EN: circuit breaker, EN: electrical design, EN: load calculation, EN: NEC code
278. D:\Linux_Work\ACA_Mozart\mcp_core_v2\docs\QC-Report.md
   Patterns: EN: load calculation, EN: NEC code
279. D:\Linux_Work\ACA_Mozart\mcp_core_v2\docs\README_MCP_OLD.md
   Patterns: EN: electrical design, EN: NEC code
280. D:\Linux_Work\ACA_Mozart\mcp_core_v2\docs\Resource-Inventory.md
   Patterns: EN: electrical installation, EN: NEC code, EN: Thai electrical standard
281. D:\Linux_Work\ACA_Mozart\mcp_core_v2\integration.py
   Patterns: EN: NEC code
282. D:\Linux_Work\ACA_Mozart\mcp_core_v2\models\baseline.py
   Patterns: EN: circuit breaker, EN: electrical design, EN: NEC code
283. D:\Linux_Work\ACA_Mozart\mcp_core_v2\models\catalog_models.py
   Patterns: EN: circuit breaker
284. D:\Linux_Work\ACA_Mozart\mcp_core_v2\models\contracts.py
   Patterns: EN: electrical load, EN: NEC code
285. D:\Linux_Work\ACA_Mozart\mcp_core_v2\pipeline.py
   Patterns: EN: circuit breaker, EN: electrical design, EN: electrical load, EN: load calculation, EN: NEC code
286. D:\Linux_Work\ACA_Mozart\mcp_core_v2\README.md
   Patterns: EN: circuit breaker, EN: electrical design, EN: electrical load, EN: load calculation, EN: NEC code
287. D:\Linux_Work\ACA_Mozart\mcp_core_v2\requirements.txt
   Patterns: EN: NEC code
288. D:\Linux_Work\ACA_Mozart\mcp_core_v2\Test_MCP\test_complete_integration.py
   Patterns: EN: NEC code
289. D:\Linux_Work\ACA_Mozart\mcp_core_v2\Test_MCP\test_phase_a_complete.py
   Patterns: EN: NEC code
290. D:\Linux_Work\ACA_Mozart\mcp_core_v2\Test_MCP\test_phase_c_complete.py
   Patterns: EN: electrical plan
291. D:\Linux_Work\ACA_Mozart\mcp_core_v2\Test_MCP\test_phase_d_complete.py
   Patterns: EN: NEC code
292. D:\Linux_Work\ACA_Mozart\mcp_core_v2\Test_MCP\test_phase1.py
   Patterns: EN: load calculation
293. D:\Linux_Work\ACA_Mozart\mcp_core_v2\Test_MCP\test_phase1_complete.py
   Patterns: EN: NEC code
294. D:\Linux_Work\ACA_Mozart\mcp_core_v2\tests\e2e_one_shot\golden_generator.py
   Patterns: EN: NEC code
295. D:\Linux_Work\ACA_Mozart\mcp_core_v2\tests\e2e_one_shot\layer0_infra.py
   Patterns: EN: NEC code
296. D:\Linux_Work\ACA_Mozart\mcp_core_v2\tests\e2e_one_shot\layer2_mcp_calc.py
   Patterns: EN: NEC code
297. D:\Linux_Work\ACA_Mozart\mcp_core_v2\tests\e2e_one_shot\README.md
   Patterns: EN: NEC code
298. D:\Linux_Work\ACA_Mozart\mcp_core_v2\tests\test_pipeline.py
   Patterns: EN: electrical load, EN: load calculation, EN: NEC code
299. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\_🎯 Electrician's Spot-Check Method.md
   Patterns: EN: NEC code
300. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\5) แผนปรับปรุงไฟล์ .md
   Patterns: EN: NEC code
301. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\HOW TO Design MCP.md
   Patterns: EN: NEC code
302. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\MCP DESIGN HANDOVER DOCUMENT.md
   Patterns: EN: electrical design, EN: NEC code
303. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\Next-step.md
   Patterns: EN: NEC code
304. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\README_MCP.md
   Patterns: EN: electrical design, EN: NEC code
305. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\RESEARCH\agent_functions.py
   Patterns: EN: NEC code
306. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\RESEARCH\cylinder.json
   Patterns: EN: NEC code
307. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\RESEARCH\finished.json
   Patterns: EN: NEC code
308. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\RESEARCH\log.json
   Patterns: EN: NEC code
309. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\RESEARCH\README.md
   Patterns: EN: NEC code
310. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\RESEARCH\task.json
   Patterns: EN: NEC code
311. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\RESEARCH\test_prompts.json
   Patterns: EN: NEC code
312. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\แนวทางวิธีทำไฟล์คำนวน.txt
   Patterns: EN: load calculation, EN: NEC code
313. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\📄 MCP DESIGN HANDOVER DOCUMENT.md
   Patterns: EN: NEC code
314. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\📐 แผนดำเนินการจริง_ จากจุดวางปลั๊ก ถึงหน้างานติดตั้ง.md
   Patterns: EN: NEC code
315. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\📐 ข้อมูลเพิ่มเติม_ AutoCAD สำหรับงานออกแบบบ้านพักอาศัย.md
   Patterns: EN: electrical plan, EN: load calculation
316. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\📐 คู่มือการวางอุปกรณ์และสร้าง AutoLISP (จาก catalog_rows.csv).md
   Patterns: EN: NEC code
317. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\📐 คู่มือการวางอุปกรณ์และสร้าง AutoLISP.md
   Patterns: EN: electrical installation, EN: NEC code
318. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\📱MCPtest case.md
   Patterns: EN: NEC code
319. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\🗄️ แนะนำการสร้าง Database (PostgreSQL_Supabase) สำ.md
   Patterns: EN: NEC code
320. D:\Linux_Work\ACA_Mozart\MCP-tool+Auto lisp GEN\🗞️HOW TO Design MCP.txt
   Patterns: EN: NEC code
321. D:\Linux_Work\ACA_Mozart\scripts\demo\generate_production_demo.py
   Patterns: EN: NEC code
322. D:\Linux_Work\ACA_Mozart\scripts\demo\generate_production_demo_real.py
   Patterns: EN: NEC code
323. D:\Linux_Work\ACA_Mozart\tests\chaos\test_resilience.py
   Patterns: EN: NEC code
324. D:\Linux_Work\ACA_Mozart\tests\test_e2e_data_flow.py
   Patterns: EN: NEC code
325. D:\Linux_Work\ACA_Mozart\tests\test_smoke_production.py
   Patterns: EN: NEC code
326. D:\Linux_Work\ACA_Mozart\tests\test_supabase_schema.py
   Patterns: EN: NEC code

=== SEARCH COMPLETE: 2807 matches in 326 files (12.9s) ===

```

---
## Search Metadata

- Raw match count: 1
- Filtered match count: 1

