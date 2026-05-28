# Phase 24: C5 Exporter Worker Evaluation — Research

> **Historical note (2026-05-28):** This research remains valid as Phase 24A
> exporter-decision background only. It does not define the full current Phase
> 24 scope. The canonical current scope is `24-SPEC.md`: Final Product
> Readiness Gate with 24A Exporter Decision, 24B CAD/Document/BOQ Quality Gate,
> and 24S Minimum Security Baseline.

**Date:** 2026-05-19
**Researcher:** deepseek-coder (research mode)
**Status:** Complete
**BLOCKED until Phase 23 verified.**

---

## 1. Current Export Architecture

### 1.1 Export Pipeline Overview

| Layer | Component | Location |
|-------|-----------|----------|
| API | `POST /api/v1/exports/generate` | `src/backend/app/api/exports.py` |
| Service | `ExportService.generate_all(project_id, ...)` | `src/backend/app/services/export/` |
| Generators | 16 individual generators | `src/backend/app/services/export/generators/` |
| Packages | Owner/Engineer/Contractor pack definitions | `src/backend/app/services/export/packages.py` |

### 1.2 Generator Inventory

| # | Generator Name | Type | Library | Estimated Complexity |
|---|---------------|------|---------|---------------------|
| 1 | floor_plan_pdf | PDF | reportlab | Medium — Konva→PDF conversion |
| 2 | arch_boq_xlsx | XLSX | openpyxl | Medium — query + spreadsheet |
| 3 | door_window_xlsx | XLSX | openpyxl | Low |
| 4 | owner_summary_pdf | PDF | reportlab | Medium |
| 5 | cad_dxf | DXF | ezdxf | High — geometry conversion |
| 6 | load_schedule_xlsx | XLSX | openpyxl | Medium |
| 7 | sld_pdf | PDF | reportlab | High — single-line diagram layout |
| 8 | elec_boq_xlsx | XLSX | openpyxl | Medium |
| 9 | autolisp_lsp | LSP | text | Low — template + substitution |
| 10 | pipe_layout_pdf | PDF | reportlab | High — plumbing layout |
| 11 | fixture_xlsx | XLSX | openpyxl | Low |
| 12 | pump_calc_pdf | PDF | reportlab | Medium |
| 13 | san_boq_xlsx | XLSX | openpyxl | Medium |
| 14 | structural_calc_pdf | PDF | reportlab | Medium |
| 15 | rebar_xlsx | XLSX | openpyxl | Medium |
| 16 | concrete_boq_xlsx | XLSX | openpyxl | Medium |

### 1.3 Package Bundle Composition

| Pack | Docs | Total Files |
|------|------|-------------|
| Owner Pack | floor_plan_pdf, arch_boq_xlsx, elec_boq_xlsx, san_boq_xlsx, concrete_boq_xlsx, owner_summary_pdf | 6 |
| Engineer Pack | ALL 16 generators + validation report + audit trail PDF | 19 |
| Contractor Pack | floor_plan_pdf, cad_dxf, all 5 BOQ XLSX, all schedules, autolisp_lsp | 10 |

### 1.4 Execution Model

- **Currently synchronous in-process**: `generate_all()` runs each generator sequentially (or with limited concurrency).
- **No streaming**: The response is built in memory and returned as a zip file.
- **No timeout override**: Gateway uses default Cloud Run timeout (60s).
- **No retry mechanism**: If export fails mid-generation, partial results may be lost.

---

## 2. Cloud Run Architecture Constraints

### 2.1 Gateway Instance Limits

| Resource | Default | Configurable |
|----------|---------|-------------|
| Request timeout | 60s | Up to 3600s (60 min) |
| Memory per instance | 512Mi (default) | Up to 32Gi |
| CPU per instance | 1 (default) | Up to 8 |
| Max instances | 100 (default) | Configurable |
| Min instances | 0 (default) | Configurable (pay for idle) |

### 2.2 Current Gateway Config

**Need to verify:** Run `gcloud run services describe scaffold-gateway` to check:
- Current `--timeout` setting
- Current `--memory` setting
- Current `--cpu` setting
- Current `--min-instances` and `--max-instances`

### 2.3 Implications

- **If Gateway timeout is 60s**: A full Engineer Pack (19 files) may exceed this limit on complex projects.
- **If Gateway timeout > 60s**: Export may complete but ties up a Gateway instance for minutes, impacting concurrent request capacity.
- **Streaming alternative**: Use `StreamingResponse` to send progress updates + incremental file delivery. This keeps the connection alive but doesn't reduce processing time.
- **Memory concern**: Zipping 19 files in memory may exceed 512Mi for large projects.

---

## 3. Alternative Analysis Framework

### Alternative A: In-Process (Status Quo)

**Pros:**
- No additional infrastructure cost.
- No auth boundary to maintain.
- No additional deploy pipeline.
- Simplest architecture.

**Cons:**
- Ties up Gateway instance during export.
- Risk of Cloud Run timeout for large exports (Engineer Pack).
- No isolation: a memory-intensive export could affect other Gateway requests.
- No retry mechanism.
- No progress indication for user.

**Mitigations (if recommended):**
- Increase `--timeout=300` (5 min)
- Increase `--memory=1Gi`
- Use `StreamingResponse` for progress updates
- Implement retry with `asyncio` timeout
- Add concurrency limit for export requests

### Alternative B: Separate Cloud Run Service

**Pros:**
- Isolated resource profile (separate scaling, memory, CPU).
- Export does not affect Gateway responsiveness.
- Can use higher timeout (up to 60 min).
- Independent scaling: zero min instances when idle (cost saving).
- Clean service boundary.

**Cons:**
- Additional infrastructure cost (~$15-20/month for min 1 instance).
- Additional auth boundary (reuse Phase 21 pattern).
- Additional CD deploy block.
- Additional secret management (Phase 22 pattern).
- Cold start latency for infrequent exports.

**Architecture Sketch:**
```
Gateway ──HTTP POST──→ scaffold-exporter (Cloud Run)
                           │
                           ▼
                    Generates documents
                           │
                           ▼
                    Returns zip/stream
```

**Auth Pattern (from Phase 21):**
- `scaffold-exporter-sa` created.
- Gateway invokes exporter via Cloud Run ID token.
- Exporter SA has `secretmanager.secretAccessor` for DB access.

**Cost Estimate:**
- Min 1 instance (always on): ~$15-20/month
- With min 0 (cold start): ~$5-10/month
- Includes Cloud Run costs + Secret Manager access

### Alternative C: Hybrid

**Pros:**
- Small exports stay fast (in-process, no network hop).
- Large exports get isolated resources.
- Best of both worlds for most use cases.

**Cons:**
- Two code paths to maintain.
- Threshold logic adds complexity.
- Still need separate service for large exports.

**Threshold:**
- 1-2 docs: in-process.
- Full package (6+ docs): separate service.
- Configurable via env var.

---

## 4. Benchmark Design

### 4.1 Benchmark Script

**Location:** `scratch/bench_exporter.py`

**Interface:**
```bash
py -3 scratch/bench_exporter.py \
  --project-id <uuid> \
  --iterations 5 \
  --output bench_results.json \
  --db-url <DATABASE_URL>
```

**Measurements per generator:**
- `generator_name`: str
- `format`: str
- `p50_ms`: float
- `p95_ms`: float
- `p99_ms`: float
- `min_ms`: float
- `max_ms`: float
- `output_size_bytes`: int

**Measurements per package:**
- `package_name`: str (owner/engineer/contractor)
- Same latency metrics
- `file_count`: int
- `total_size_bytes`: int

**Execution pattern (implement fully in `scratch/bench_exporter.py`):**
1. Import the 16 individual generator entrypoint functions from `src/backend/app/services/export/generators/`. Each generator module exports an async function (e.g., `generate_floor_plan_pdf(project_id: UUID, db: AsyncSession) -> bytes`).
2. Import the three package functions (`generate_owner_pack`, `generate_engineer_pack`, `generate_contractor_pack`) from `src/backend/app/services/export/packages.py`.
3. For each generator/package, run one warmup call (unmeasured), then N measured calls (default 5).
4. Collect wall-clock time via `time.monotonic()` before/after each measured call, convert to milliseconds.
5. Compute percentiles using the standard approach: sort samples, index at `p * (n - 1)`, interpolate if needed.
6. Write results as JSON array of objects, each with fields: `name` (str), `category` ("generator"|"package"), `p50_ms` (float), `p95_ms` (float), `p99_ms` (float), `min_ms` (float), `max_ms` (float), `output_size_bytes` (int), `sample_count` (int).
7. Print a human-readable summary table sorted by `p95_ms` descending.
8. Exit non-zero if zero results collected (fail-closed — prevents false-positive empty output).

The critical percentile computation Python expression:
```python
import statistics
samples: list[float] = [/* populated from N measured runs */]
sorted_s = sorted(samples)
n = len(sorted_s)
p50 = sorted_s[int(n * 0.50)] if n > 0 else 0.0
p95 = sorted_s[max(0, min(n - 1, int(n * 0.95)))]
p99 = sorted_s[max(0, min(n - 1, int(n * 0.99)))]
```

### 4.2 Test Fixture

Use the Golden Test project (from Phase 17/18) which has all disciplines, rooms, and elements. If that project is not in the live DB, create a minimal fixture project.

### 4.3 Environment

- Run on CI runner (WSL2 Ubuntu) against live Neon.
- Use a dedicated database connection (via NEON_DATABASE_URL or similar).
- Not on local machine (Drive C safety).

---

## 5. Files to be Created (during execution)

| File | Purpose |
|------|---------|
| `scratch/bench_exporter.py` | Benchmark script |
| `scratch/bench_results.json` | Benchmark output (generated) |
| `src/docs/decisions/C5_EXPORTER_EVALUATION.md` | Decision document |

---

## 6. Risks & Edge Cases

| Risk | Impact | Mitigation |
|------|--------|------------|
| No suitable test project in live DB | Benchmark cannot run | Create a seed project via API or direct DB insert |
| Benchmark takes long (16 generators × 5 iterations = 80+ runs) | Timeout | Use `--iterations 3` for initial run, 5 for final |
| Memory exhaustion during zip generation (19 files) | Gateway OOM | Measure memory usage during benchmark (`/usr/bin/time -v`) |
| Separate service cost seems low but adds auth+secret overhead | Underestimated complexity | Include explicit auth boundary cost (Phase 21 pattern) and secret access cost (Phase 22 pattern) |
| User rejects separate service cost | Decision needed on in-process mitigations | In-process alternative must have concrete timeout/memory solutions |

---

*Phase: 24-c5-exporter-worker-async-planned-see-continuation-roadmap*
*Research complete: 2026-05-19*
