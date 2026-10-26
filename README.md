# =============================================================================
# README.md — SCAFFOLD: World-Class Project Scaffold
# =============================================================================

> **"Ordo ab Chao"** — Order from Chaos.  
> A production-grade monorepo scaffold following FAANG-level engineering standards.

---

Current repository maintenance receipt:
[Primary sync and IngeTrazo 2D reference](src/docs/outputs/REPOSITORY_SYNC_AND_INGETRAZO_20261004.md).
The [third-party reference policy](src/docs/policies/THIRD_PARTY_2D_REFERENCE_POLICY.md)
defines the pinned source, GPL attribution and metre/mm boundary. This reference
snapshot is not a production dependency or Phase 28I acceptance proof.

## 🏗️ Architecture Overview

```
SCAFFOLD/
│
├── src/                          # 📦 Source Code (Monorepo)
│   ├── frontend/                 # 🎨 Client Application (React/TS)
│   ├── backend/                  # ⚙️  API Server (FastAPI/Python)
│   ├── ai/                       # 🧠 AI / RAG / Agentic / NLP
│   ├── database/                 # 🗄️  Schema, Migrations, Seeds
│   ├── deploy/                   # 🚀  Docker, K8s, Terraform, CI/CD
│   ├── shared/                   # 📦 Common types, utils, constants
│   └── docs/                     # 📚 Specs, ADRs, knowledge, policies
│
├── .github/workflows/            # 🔄 CI/CD Pipelines
├── Docker/                       # 🐳 Docker build configs
├── docker-compose.yml            # 🐳 Local Dev Orchestration
├── .pre-commit-config.yaml       # 🪝 Git hooks (ruff, mypy, prettier, eslint)
└── .gitignore                    # 🛡️ Security-first ignore rules
```

---

## 📂 Source Structure (`src/`)

### 🎨 `src/frontend/` — Client Application
```
frontend/
├── src/
│   ├── components/          # Reusable UI components (Atomic Design)
│   ├── pages/               # Route-level page components
│   ├── hooks/               # Custom React/Vue hooks
│   ├── services/            # API client, WebSocket, Auth
│   ├── styles/              # Global styles, design tokens, themes
│   ├── utils/               # Pure utility functions
│   ├── types/               # TypeScript type definitions
│   └── assets/              # Static assets (images, fonts, icons)
├── public/                  # Unprocessed static files
├── tests/                   # Unit + Integration + E2E tests
├── package.json
└── tsconfig.json
```

### ⚙️ `src/backend/` — API Server
```
backend/
├── app/
│   ├── api/                 # Route handlers (FastAPI/Express/Go)
│   ├── core/                # Config, security, dependency injection
│   ├── models/              # Domain models / ORM entities
│   ├── services/            # Business logic layer
│   ├── repositories/        # Data access layer (DAL)
│   ├── schemas/             # Pydantic/Zod request/response DTOs
│   ├── middleware/           # Auth, logging, rate limiting, CORS
│   └── utils/               # Shared utilities
├── tests/                   # pytest / Jest test suite
├── main.py                  # Entry point
├── requirements.txt         # Python dependencies
└── Dockerfile
```

### 🗄️ `src/database/` — Data Layer
```
database/
├── migrations/              # Alembic / Flyway versioned migrations
│   └── versions/            # Sequential migration files
├── seeds/                   # Seed data for dev/test environments
├── schemas/                 # DDL schema definitions (SQL)
├── scripts/                 # DB management scripts
└── docs/                    # ERD, data dictionary
```

### 🚀 `src/deploy/` — Infrastructure & DevOps
```
deploy/
├── docker/                  # Multi-stage Dockerfiles (symlinked from Docker/)
├── kubernetes/              # K8s manifests (Deployment, Service, Ingress)
├── configs/                 # Environment-specific configs (.env.*)
├── scripts/                 # Deploy/bootstrap scripts
├── terraform/               # Infrastructure as Code (IaC)
└── test/                    # Deploy-gate integration tests
```

### 🧠 `src/ai/` — AI / RAG / Agentic Layer
```
ai/
├── rag/                     # Retrieval-Augmented Generation pipelines
├── mcp/                     # Model Context Protocol implementations
├── parsers/                 # LLM output parsers and structured extraction
├── knowledge/               # Knowledge base management
└── pipelines/               # Multi-step AI pipelines (COT, agentic flows)
```

### 📦 `src/shared/` — Shared Types & Utilities
```
shared/
├── types/                   # Cross-layer type definitions
├── utils/                   # Pure utility functions (no I/O)
└── constants/               # Shared constants and enums
```

---

## 🚀 Quick Start

```bash
# 1. Clone & enter
git clone <repo-url> && cd SCAFFOLD

# 2. Start all services (Docker)
make dev

# 3. Or run individually
make dev-backend    # Backend on :8080
make dev-frontend   # Frontend on :3000

# 4. Run tests
make test

# 5. Deploy to production
make deploy
```

---

## 🛠️ Technology Stack

| Layer | Technology | Rationale |
|-------|-----------|-----------|
| **Frontend** | React 19 + TypeScript + Vite | Industry standard, type safety |
| **Backend** | Python 3.12 + FastAPI | High performance, async, auto-docs |
| **AI / RAG** | Python + FAISS / Chroma | Embedding search, RAG pipelines |
| **Database** | PostgreSQL 16 | ACID compliance, JSON support |
| **Shared** | Python + TypeScript types | Cross-layer contracts |
| **Cache** | Redis 7 | Session store, rate limiting |
| **Vector DB** | ChromaDB / Qdrant | RAG/AI embeddings |
| **Container** | Docker + docker-compose | Reproducible environments |
| **Orchestration** | Kubernetes | Production scaling |
| **CI/CD** | GitHub Actions | Native integration |
| **IaC** | Terraform | Cloud-agnostic infrastructure |
| **Monitoring** | Prometheus + Grafana | Observability |

---

## 📐 Design Principles

1. **Separation of Concerns** — Frontend ≠ Backend ≠ Database ≠ Infrastructure
2. **12-Factor App** — Config via environment variables, stateless processes
3. **Infrastructure as Code** — Everything reproducible, nothing manual
4. **Security by Default** — Secrets excluded, least privilege, OWASP top-10
5. **Observability First** — Structured logging, metrics, tracing from day 1
6. **Test-Driven** — Unit → Integration → E2E pyramid

---

## 🔄 CI/CD Gating Model

SCAFFOLD uses a two-workflow CI-before-CD model:

| Workflow | Trigger | Gate |
|----------|---------|------|
| `ci-required.yml` | PR to `main`/`develop`, push to `main` | **Required check** — blocks PR merge |
| `ci-cd.yml` | `workflow_run` after CI passes on `main`, push to `develop` | `ci-gate` job queries CI status; deploy only if CI passed |

**Enforcement:**
1. **PR branch** (main): CI must pass before merge. `ci-required.yml` runs on PR — the `ci-pass` job is set as a required check in branch protection rules.
2. **Main branch** (production CD): `ci-cd.yml` is triggered via `workflow_run` on "CI Required" completion with `types: [completed]`. The `ci-gate` job verifies `workflow_run.conclusion == "success"` before proceeding.
3. **Develop branch** (staging CD): Push triggers CD directly (CI ran on the PR that merged to develop).

This ensures **no deployment reaches production without passing the full CI suite first.**

## 🔒 Security

- `.env` files excluded from Git (`.gitignore`)
- Secrets managed via environment variables or vault (never in code)
- API keys rotated via CI/CD secrets
- Database credentials isolated per environment
- Container images scanned for vulnerabilities (Trivy/Snyk)

---

## 📊 Observability

```
Application Logs → stdout/stderr → Docker → Fluentd → Elasticsearch → Kibana
Metrics          → Prometheus endpoint → Prometheus → Grafana dashboards
Traces           → OpenTelemetry → Jaeger / Grafana Tempo
```

---

## 🔗 Related Repositories

| Repository | Purpose |
|-----------|---------|
| `ACA_Mozart` | AI Electrical Design Engine (MCP Core + RAG) |
| `Sigma-Alpha` | QC & Testing Framework |
| `vanna_project` | Text-to-SQL Natural Language Interface |

---

## 📜 License

Proprietary — All rights reserved.
