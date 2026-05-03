# 🎹 ACA_Mozart — AI Agent Knowledge Cache

> **อ่านไฟล์นี้ = เข้าใจ ACA_Mozart ทั้งโปรเจกต์ใน 5 นาที**  
> สำหรับ AI / Developer ที่มารับช่วงต่อ

---

## 📌 What is ACA Mozart?

**AI-Powered Electrical Design System** — พิมพ์ภาษาไทย ได้แบบไฟฟ้าทั้งหลัง

```
User Input: "ออกแบบบ้าน 2 ชั้น 3 ห้องนอน"
               ↓
         Mozart RAG (Gemini + FAISS)
               ↓
         MCP Core v2 (Electrical Engine)
               ↓
    Output: Load Schedule, Breaker/Wire, BOQ, SLD, AutoCAD LISP
```

---

## 🏗️ System Architecture

| Component | Path | Role |
|-----------|------|------|
| **Gateway** | `gate_way_new.py` | FastAPI routing, auth, intent routing |
| **Mozart RAG** | `Copilot-Mozart/ACA_Mozart-copilot[RAG]/app/service.py` | NLP brain — extract loads, generate MCP spec, QA answers |
| **MCP Core v2** | `mcp_core_v2/` | Electrical calculation engine |
| **Frontend** | `Copilot-Mozart/.../frontend_UI_UX/` | React + TypeScript chat UI |

### Data Flow

```
User → Gateway → RAG (extract) → MCP Spec JSON
                  ↓
            Gateway → MCP Core (calculate) → Design Result
                  ↓
            Gateway → User (formatted output)
```

---

## 📂 Critical Files Map

### Core Logic (ห้ามแก้โดยไม่เข้าใจระบบ)

| File | Purpose | Lines |
|------|---------|-------|
| `app/service.py` | Main RAG Service — `RagService` class | ~4,000 |
| `app/models.py` | Pydantic data models | ~200 |
| `app/parsers/hybrid_parser.py` | NLP parser orchestrator | ~150 |
| `core/privacy.py` | Grounding Judge (gemini-2.5-pro) | ~200 |
| `core/database.py` | FAISS / ChromaDB | ~100 |
| `gate_way_new.py` | API Gateway | ~700 |

### MCP Core (Electrical Engine)

| File | Purpose |
|------|---------|
| `mcp_core_v2/pipeline.py` | Main pipeline orchestrator |
| `mcp_core_v2/core/load_calculator.py` | Electrical load calculation |
| `mcp_core_v2/core/circuit_grouper.py` | Circuit grouping + dedicated circuits |
| `mcp_core_v2/core/breaker_selector.py` | Breaker sizing |
| `mcp_core_v2/core/wire_sizer.py` | Wire sizing |
| `mcp_core_v2/core/autolisp_generator.py` | AutoCAD LISP script generator |
| `mcp_core_v2/context/derating_injector.py` | Temperature derating injector |
| `mcp_core_v2/context/ka_rating_injector.py` | Short-circuit kA injector |
| `mcp_core_v2/context/ng_link_injector.py` | N-G link rules injector |

---

## 🧠 Knowledge Base Structure

```
rag_knowledge/
├── standard/
│   ├── Thai_Standard.md          # วสท. 2564 — ampacity tables, grounding, VD
│   ├── 00_KEY_TABLES.md          # Key standard tables
│   ├── BREAKER_80_PERCENT_RULE.md
│   └── Residential LV Electrical Design.md
├── example/
│   ├── example_req_inputspec_house_1floor_basic.md    # 1-floor house spec
│   ├── example_req_inputspec_house_2floor_kitchen_heavy.md  # 2-floor heavy kitchen
│   └── example_req_inputspec_incomplete_data.md       # Error handling case
├── mcp/
│   ├── 1)MCP_CAPABILITIES_AND_LIMITS.md
│   ├── 2) MCP_INPUT_QUALITY_RULES.md
│   ├── 3) MCP_SPEC_INTERPRETATION_GUIDE.md
│   ├── 4) MCP_ERROR_PLAYBOOK.md
│   └── 5) MCP_RUN_EXAMPLES.md    # Full MCP run examples
└── db/
    ├── DEVICE_CODES.md
    ├── PROJECT_CONFIG.md
    ├── ROOM_TEMPLATES.md
    └── catalog_rows.csv
```

---

## ⚙️ Key Technical Decisions

| Decision | Rationale |
|----------|-----------|
| **Gemini 2.5 Flash** for extraction/QA | Fast + cheap ($0.03/M input tokens) |
| **Gemini 2.5 Pro** for judging | Accuracy over cost — but this IS the billing source |
| **FAISS** for vector search | On-premise, no API cost |
| **Room ID by position** (R1-R6) | No name-based dedup — rooms with same type are separate |
| **Circuit ID auto-generated** (DED-01, DED-02) | No room-name collision in circuits |
| **Immutable Tags** for Docker | `${{ github.sha }}` instead of `:latest` — prevents caching |
| **Cloud Run `min-instances=0`** | Scale to zero — cold starts but saves cost |

---

## 🐛 Known Issues / Gotchas

| Issue | Location | Status |
|-------|----------|--------|
| Adapter drops `floor` field | `golden_generator.py:181` — `floor: None` | ⚠️ Unfixed |
| `room_id` lost in adapter | Converted to room name string — if 2 rooms same name = may confuse display | ⚠️ Edge case |
| Bill 2-3 THB/day | `gemini-2.5-pro` judge on every answer | 🔴 Expensive |
| `.env.production` committed to git | Frontend env file tracked | ⚠️ Security |
| Mermaid diagram broken on GitHub | `--1.` syntax invalid | ✅ Fixed in new README |
| Corrupt path in git index | `rag_knowledge/.../*.md` with `**` in filename | ⚠️ `core.protectNTFS=false` |

---

## 📊 Billing Analysis

| Source | Model | Cost/day |
|--------|-------|----------|
| Intent Detection | gemini-2.5-flash-lite | ~฿0.01 |
| Load Extraction | gemini-2.5-flash-lite | ~฿0.05 |
| QA Answer | gemini-2.5-flash-lite | ~฿0.10 |
| **Grounding Judge** | **gemini-2.5-pro** | **~฿2-3** ← main cost |
| **TOTAL** | | **~฿2-3/day** |

Fix: Change `MODEL_NAME_JUDGE` in `app/config.py:41` from `gemini-2.5-pro` → `gemini-2.5-flash-lite`

---

## 🚀 Deployments

| Service | Platform | URL |
|---------|----------|-----|
| Gateway | Google Cloud Run | `asia-southeast1` |
| Mozart RAG | Google Cloud Run | `asia-southeast1` |
| Docker Images | Artifact Registry | `asia-southeast1-docker.pkg.dev` |
| CI/CD | GitHub Actions | `.github/workflows/docker-build.yml` |

---

## 📜 Standards Used

- **วสท. 2001-56** — Thai Electrical Installation Standard
- **NEC 2023** — US National Electrical Code
- **IEC 60364** — International Low-Voltage Standard

---

## 🔑 Key Environment Variables

| Variable | Required | Purpose |
|----------|----------|---------|
| `GOOGLE_API_KEY` | ✅ Yes | Gemini API key |
| `SUPABASE_URL` | ✅ Yes | Supabase database |
| `SUPABASE_SERVICE_ROLE_KEY` | ✅ Yes | Supabase admin key |
| `USE_GEMINI_EMBEDDING` | No (default false) | Gemini embeddings for ChromaDB |

---

*Cache generated: 2026-04-30 — by Cipher (AI Assistant)*
*For questions: read the full docs in `D:\Linux_Work\ACA_Mozart\Doc\`*
