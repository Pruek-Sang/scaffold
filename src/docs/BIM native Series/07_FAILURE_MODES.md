# SCAFFOLD CAD Plugin — Failure Modes

> **File:** `07_FAILURE_MODES.md`
> **Part of:** SCAFFOLD CAD Plugin spec set (files 00-07)
> **Purpose:** Catalog every way the CAD plugin can fail and define defensive responses
> **Audience:** Backend engineers implementing DXF/LSP generation, QA engineers writing failure tests, on-call engineers debugging production
> **Version:** 1.0 (2026-05)
> **Companion to:** `00_INDEX.md`, `01_SCOPE_AND_BOUNDARIES.md`, `02_DATA_CONTRACT.md`, `03_DXF_GENERATION_PIPELINE.md`, `04_VERSION_COMPATIBILITY.md`, `05_VALIDATION_AND_TESTS.md`, `06_REFERENCE_OUTPUT_SPEC.md`

---

## Table of Contents

```
0. How to Read This Document
1. Failure Philosophy (5 principles)
2. Failure Taxonomy (6 categories)
3. INPUT FAILURES (8 modes)
4. GENERATION FAILURES (10 modes)
5. OUTPUT FAILURES (6 modes)
6. ROUND-TRIP FAILURES (8 modes)
7. INTEGRATION FAILURES (6 modes)
8. SYSTEM FAILURES (5 modes)
9. Failure Response Matrix (severity × action)
10. Logging & Telemetry
11. User Communication Patterns
12. Recovery Procedures
13. Test Coverage Requirements
14. Runbook Templates
```

---

## 0. How to Read This Document

Every failure mode follows this template:

```
F-CATEGORY-NN: Failure name
├─ Trigger          What causes this failure
├─ Detection        How the system notices
├─ Severity         CRITICAL / HIGH / MEDIUM / LOW
├─ User impact      What the user sees / experiences
├─ Data integrity   Is data lost / corrupt / safe?
├─ Recovery         Auto-recover, manual, or unrecoverable
├─ Response         What the system does
├─ User message     Exact message shown to user
├─ Logging          What's logged for ops
├─ Prevention       How to reduce occurrence
└─ Test             How QA verifies handling
```

**Reading order:**
- First-time readers: Section 1-2 for philosophy + taxonomy
- Implementers: jump to the specific failure mode
- On-call: Section 14 (Runbook Templates)

---

## 1. Failure Philosophy

### 1.1 Five Principles

#### Principle 1: Failures are inevitable, surprises are not

Every external boundary — file uploads, library calls, network operations, file writes — *will* fail. The system must classify, log, and respond predictably. The only unacceptable failure is one the user doesn't understand.

#### Principle 2: Preserve user work above all else

When the CAD plugin fails:
- ✅ User's BIM model in DB is never modified by failure
- ✅ User's draft edits are never lost
- ✅ Engineer's annotations are never silently dropped
- ❌ Generated DXF/LSP file may be incomplete (re-generate is cheap)

The model is sacred. The output is replaceable.

#### Principle 3: Fail closed, not open

```
WRONG: Generation fails → ship partial DXF → user thinks it's complete
RIGHT: Generation fails → no DXF file → user sees error + retry
```

A missing file with a clear error is *better than* a present file with hidden corruption.

#### Principle 4: Errors carry forward to engineer

Engineers must know what failed and why. Hidden retries that succeed look magical — until they don't. SCAFFOLD shows:
- What was attempted
- What failed
- What was retried
- Final outcome

#### Principle 5: User-facing language never blames the user

```
WRONG: "Invalid model state"
RIGHT: "Some properties need engineer review before CAD export. Open the Review tab to see which."

WRONG: "Parse error in DXF"
RIGHT: "We can't read this CAD file. It may be from a newer version. Try saving as DXF R2010."
```

Technical detail goes to logs. User message goes to user.

### 1.2 What This Document Is NOT

- ❌ Not a list of all conceivable errors (only ones we've actually seen or modeled)
- ❌ Not a substitute for unit tests (those live with the code)
- ❌ Not a debugger guide (see internal runbook)
- ❌ Not a status page (failures here are during plugin operation, not infrastructure)

---

## 2. Failure Taxonomy

The CAD plugin has 6 categories of failure:

| Category | Code | What fails | Section |
|---|---|---|---|
| **Input** | F-IN-NN | What user gives us | 3 |
| **Generation** | F-GEN-NN | DXF/LSP creation | 4 |
| **Output** | F-OUT-NN | Writing to storage | 5 |
| **Round-trip** | F-RT-NN | Engineer DXF upload back | 6 |
| **Integration** | F-INT-NN | External libraries, services | 7 |
| **System** | F-SYS-NN | Runtime environment | 8 |

### 2.1 Severity Levels

| Level | Definition | Response time | Example |
|---|---|---|---|
| **CRITICAL** | Data loss risk OR user blocked | Immediate (< 1min) | Round-trip drops engineer's locked properties |
| **HIGH** | Feature unavailable, no data risk | Same-day (< 4h) | DXF generation fails for entire project |
| **MEDIUM** | Degraded but functional | Next business day | DXF generation fails for one drawing |
| **LOW** | Minor inconvenience | Next sprint | Slow rendering on large project |

### 2.2 Recovery Levels

| Level | Meaning |
|---|---|
| **AUTO** | System fixes itself, user sees minor delay |
| **RETRY** | User clicks retry, succeeds |
| **MANUAL** | User performs corrective action (re-upload, fix model) |
| **ESCALATE** | Requires engineer/admin intervention |
| **UNRECOVERABLE** | Data loss; restore from backup |

---

## 3. INPUT FAILURES

Failures originating from user input or model state.

### F-IN-01: Model incomplete for CAD export

**Trigger:** User triggers CAD generation when model has unfilled required properties (e.g., wall thickness is `unknown`, room is `unbounded`).

**Detection:** Pre-generation validation pass.

**Severity:** MEDIUM

**User impact:** Generation halts before file produced.

**Data integrity:** Safe — no file written.

**Recovery:** MANUAL — user fixes properties.

**Response:**
```
1. Run pre-validation check
2. Collect all "missing required" properties
3. Halt generation
4. Return structured error with object_ids and property paths
5. Frontend renders inline error list with "Jump to fix" links
```

**User message:**
```
⚠ Cannot generate CAD: 3 properties need values

• Wall W3 — thickness is unknown          [Fix →]
• Beam B5 — load_bearing pending review   [Fix →]
• Room "BR2" — ceiling_height missing     [Fix →]

Fix these and try again. Some may require engineer review.
```

**Logging:**
```json
{
  "event": "cad_generation_blocked",
  "reason": "validation_failed",
  "project_id": "proj-2026-001",
  "run_id": "009",
  "missing_count": 3,
  "missing": [
    {"object_id": "wall-uuid", "property": "thickness", "status": "unknown"},
    ...
  ]
}
```

**Prevention:** Frontend disables "Generate CAD" button until validation pass shows zero blockers. Server still validates as defense-in-depth.

**Test:** `test_generation_blocked_when_required_property_missing()` — create model with one `unknown` property, attempt generation, assert 422 with correct payload.

---

### F-IN-02: Model contains zero objects

**Trigger:** User triggers generation on empty model (e.g., brand new project, all objects deleted).

**Detection:** Object count check.

**Severity:** LOW

**User impact:** No file generated.

**Data integrity:** Safe.

**Recovery:** MANUAL — user adds objects.

**Response:** Return early with friendly message.

**User message:**
```
No objects to draw yet.
Add walls, rooms, or fixtures in Canvas first.
```

**Logging:** Single info log, no alert.

**Prevention:** Frontend hides "Generate" button when object_count == 0.

**Test:** Empty project → generation returns 204 no-content with hint.

---

### F-IN-03: Unsupported object type in model

**Trigger:** Model contains object whose `kind` is not implemented in CAD generator (e.g., `kind: "fountain"` when generator only handles 12 kinds).

**Detection:** Generator's dispatch table lookup fails.

**Severity:** MEDIUM

**User impact:** That object skipped in output; rest succeeds.

**Data integrity:** Safe — model intact, partial output produced with notice.

**Recovery:** AUTO — skip + log; engineer can review what was skipped.

**Response:**
```
1. Skip the object
2. Log skip with object_id and kind
3. Append entry to "Generation Notes" section of output
4. Continue with remaining objects
```

**User message (in generation report):**
```
ℹ Generation complete with 1 note:

• 1 object skipped (unsupported type: "fountain")
  This object exists in your model but isn't yet supported
  in CAD export. The model is unaffected.
```

**Logging:**
```json
{
  "event": "cad_generation_skipped_object",
  "object_id": "fountain-uuid",
  "kind": "fountain",
  "reason": "unsupported_type"
}
```

**Prevention:** Maintain compatibility matrix in code; raise alert when model has objects not in matrix. Add types incrementally.

**Test:** `test_unsupported_kind_skipped_with_note()` — inject fake `kind`, assert object skipped, notes include reason.

---

### F-IN-04: Object has invalid geometry

**Trigger:** Wall with start == end, room with non-closed polygon, beam with zero length.

**Detection:** Geometry validator before rendering.

**Severity:** MEDIUM

**User impact:** That object skipped; rest succeeds.

**Data integrity:** Safe.

**Recovery:** MANUAL — user fixes geometry in Canvas.

**Response:**
```
1. Skip invalid object
2. Add to validation issues with severity=warning
3. Continue
```

**User message:**
```
⚠ Some objects had invalid geometry and were skipped:

• Wall W7 — start and end points are the same        [Fix →]
• Room "Closet" — polygon doesn't close              [Fix →]
```

**Logging:** Log per object with geometry summary (no coordinates that could be PII).

**Prevention:** Canvas validates geometry on edit; this is a defense-in-depth check.

**Test:** Inject wall with start == end, assert skipped + reported.

---

### F-IN-05: Model spec_version mismatch

**Trigger:** User starts generation; mid-generation, another user modifies model and bumps spec_version.

**Detection:** Generator captures spec_version at start; checks again before write.

**Severity:** MEDIUM

**User impact:** Generation aborted; user told to retry.

**Data integrity:** Safe.

**Recovery:** RETRY — automatic retry against latest version, or user retries manually.

**Response:**
```
1. Detect version drift
2. Abort current generation
3. Discard partial files
4. Notify user; offer auto-retry
```

**User message:**
```
The model changed during generation. We'll retry.
[Retry]                                        [Cancel]
```

**Logging:** Standard event; if frequent, alert (suggests UX issue).

**Prevention:** Optimistic concurrency control — capture version, fail fast on drift.

**Test:** Mid-generation, mutate model, assert generator aborts and reports drift.

---

### F-IN-06: Project too large for single-shot generation

**Trigger:** Project has > 5,000 objects or estimated DXF size > 50 MB.

**Detection:** Pre-generation size estimator.

**Severity:** HIGH

**User impact:** Generation may take > 60s; UX needs progress feedback.

**Data integrity:** Safe.

**Recovery:** AUTO — switch to chunked generation.

**Response:**
```
1. Detect large project
2. Switch to background worker pipeline
3. Stream progress events via WebSocket
4. Notify user generation moved to background
```

**User message:**
```
Big project — generating in the background.
You'll see results in the Documents tab in 1-3 minutes.
We'll notify you when done.

Progress: [████████░░░░] 65% · ETA 45s
```

**Logging:** Track generation duration; alert if 95th percentile creeps above 60s.

**Prevention:** Profile generators; optimize hot paths.

**Test:** Mock model with 5,000 objects, assert worker pipeline used.

---

### F-IN-07: Concurrent generation requests for same project

**Trigger:** User clicks "Generate" twice rapidly, or multiple users trigger at once.

**Detection:** Lock check on `project_id + run_id`.

**Severity:** LOW

**User impact:** Second request waits or attaches to first.

**Data integrity:** Safe.

**Recovery:** AUTO — second request joins first's job.

**Response:**
```
1. Acquire lock on (project_id, run_id)
2. If already locked: return job_id of in-flight job
3. Stream same progress to all subscribers
```

**User message:**
```
Already generating — joining in progress.
[Spinner with shared progress]
```

**Logging:** Log lock contention; not alarming unless very frequent.

**Prevention:** Frontend disables button while in-flight.

**Test:** Fire two concurrent requests, assert one job, both clients get same result.

---

### F-IN-08: User cancels mid-generation

**Trigger:** User closes browser, clicks cancel, or navigates away.

**Detection:** WebSocket disconnect or explicit cancel API call.

**Severity:** LOW

**User impact:** Generation stops; no file produced.

**Data integrity:** Safe — partial files discarded.

**Recovery:** N/A — intentional.

**Response:**
```
1. Worker receives cancel signal
2. Cleanup partial output
3. Release lock
4. Log cancellation
```

**User message:** None on cancel; if user returns: "Last generation was cancelled. [Retry]"

**Logging:** Track cancellation rate; high rate may indicate UX issue.

**Prevention:** Show progress + ETA so users don't cancel out of impatience.

**Test:** Start job, cancel before completion, assert clean shutdown.

---

## 4. GENERATION FAILURES

Failures during DXF/LSP creation itself.

### F-GEN-01: ezdxf library raises exception

**Trigger:** Internal ezdxf bug, malformed entity, memory exhaustion in library.

**Detection:** Exception caught in generation wrapper.

**Severity:** HIGH

**User impact:** No file produced.

**Data integrity:** Safe — exception caught before write.

**Recovery:** RETRY with reduced complexity; if still fails, ESCALATE.

**Response:**
```
1. Catch exception
2. Capture stack trace + ezdxf version + model snapshot ID
3. Retry once with simplified attributes (no XDATA)
4. If still fails: skip the problematic object, continue
5. Final document includes "Generation Notes" with explanation
```

**User message (if partial success):**
```
ℹ Some elements couldn't be drawn:

• Wall W4 — internal drawing error
• Door D2 — internal drawing error

Other elements completed. Engineer can manually add the
missing items. Engineering team has been notified.
```

**Logging:**
```json
{
  "event": "ezdxf_exception",
  "severity": "HIGH",
  "library_version": "1.4.3",
  "object_id": "wall-uuid",
  "object_kind": "wall",
  "exception_type": "DXFStructureError",
  "exception_message": "...",
  "stack_trace": "..."
}
```

Triggers Sentry alert if frequency > 1/hour.

**Prevention:** Pin ezdxf version; test major model variations in CI; sandbox library calls.

**Test:** Mock ezdxf to throw, assert graceful handling + correct logs.

---

### F-GEN-02: Out-of-memory during generation

**Trigger:** Project too large for available worker memory.

**Detection:** OOM killer, or self-monitoring (psutil) before crash.

**Severity:** HIGH

**User impact:** Generation aborts.

**Data integrity:** Safe — partial files discarded.

**Recovery:** RETRY with chunked generation; if still fails, ESCALATE.

**Response:**
```
1. Self-monitor memory; abort if > 80% of worker limit
2. Switch to chunked generator (one floor at a time)
3. Merge chunks into final file
4. If chunked also OOMs: report to user with size info
```

**User message (rare case):**
```
This project is unusually large. We've split generation into
smaller pieces but still need help.

[Reduce model size] [Contact support]
```

**Logging:**
```json
{
  "event": "generation_oom",
  "memory_peak_mb": 8200,
  "limit_mb": 8192,
  "object_count": 8500,
  "estimated_dxf_size_mb": 75
}
```

**Prevention:** Memory budget per worker; cap object count per generator run.

**Test:** Generate model designed to be large, monitor memory; ensure chunking kicks in.

---

### F-GEN-03: Block library missing or corrupt

**Trigger:** Required block (e.g., D1 door block) not in catalog or block file unreadable.

**Detection:** Block loader fails.

**Severity:** MEDIUM

**User impact:** Objects using that block rendered with placeholder.

**Data integrity:** Safe.

**Recovery:** AUTO with notice; engineer can substitute later.

**Response:**
```
1. Attempt to load block
2. On fail: use fallback block (generic rectangle with text label)
3. Add to generation notes
```

**User message:**
```
ℹ 1 block library substituted:

• "D1" door block missing — drawn as labeled rectangle
  Engineer can replace with custom block in AutoCAD.
```

**Logging:** Log block_id + missing reason; alert if standard library missing.

**Prevention:** Ship standard library with each release; verify integrity on startup; CDN fallback.

**Test:** Delete block from library, assert fallback used + notice generated.

---

### F-GEN-04: Coordinate overflow / underflow

**Trigger:** Object coordinates outside DXF supported range (e.g., 10^15 mm from origin).

**Detection:** Coordinate range check before write.

**Severity:** MEDIUM

**User impact:** Affected object skipped or relocated to origin with warning.

**Data integrity:** Safe.

**Recovery:** AUTO with warning; or MANUAL if user wants original coordinates.

**Response:**
```
1. Detect out-of-range coordinates
2. Choose response per policy:
   a. Skip object (default)
   b. Translate model to origin (if user opted in)
3. Add to generation notes
```

**User message:**
```
⚠ Coordinate range issue:

• 1 object at extreme coordinates was skipped.
  This usually means a typo. Check coordinate values
  for Wall W3 in Canvas.
  [Inspect →]
```

**Logging:** Standard; track frequency.

**Prevention:** Canvas validates coordinate ranges on edit.

**Test:** Inject wall at (10^15, 0), assert skipped + warning.

---

### F-GEN-05: Layer assignment conflict

**Trigger:** Object's discipline doesn't match layer naming convention (e.g., electrical fixture trying to be on architecture layer).

**Detection:** Layer assigner validates kind ↔ layer mapping.

**Severity:** LOW

**User impact:** Object placed on correct layer with warning logged.

**Data integrity:** Safe.

**Recovery:** AUTO.

**Response:** Override to correct layer per type mapping table. Log mismatch.

**User message:** Not shown — internal correction.

**Logging:** Standard.

**Prevention:** Strict typing in object model.

**Test:** Inject mismatched assignment, assert correction logged.

---

### F-GEN-06: XDATA size exceeds DXF limit

**Trigger:** Object accumulates XDATA > 2046 bytes (DXF limit per appid).

**Detection:** XDATA writer validates length.

**Severity:** MEDIUM

**User impact:** XDATA truncated; round-trip may degrade.

**Data integrity:** Risk — round-trip identifier may be lost.

**Recovery:** AUTO with strict policy; ESCALATE if size budget consistently exceeded.

**Response:**
```
1. Detect oversized XDATA
2. Truncate per priority (preserve object_id, kind, spec_version)
3. Drop optional fields (editable list, audit metadata)
4. Add to generation notes
5. Round-trip parser handles truncated XDATA gracefully
```

**User message:** None unless explicit query; engineer sees note in audit pack.

**Logging:** Alert if frequency > 1% of objects.

**Prevention:** Keep XDATA schema minimal; version XDATA format.

**Test:** Inject object with oversized metadata, assert prioritized fields preserved.

---

### F-GEN-07: Render time exceeds budget

**Trigger:** Single object takes > 5s to render (typically pathological geometry).

**Detection:** Per-object timer.

**Severity:** MEDIUM

**User impact:** Generation slow; may approach timeout.

**Data integrity:** Safe.

**Recovery:** AUTO — kill that object's rendering, skip with note.

**Response:**
```
1. Timeout after 5s for single object
2. Mark object skipped
3. Continue with rest
4. Add to generation notes
```

**User message:**
```
ℹ 1 element took too long to draw and was skipped:

• Wall W2 — simplify geometry and try again.
```

**Logging:** Alert with object snapshot to debug.

**Prevention:** Profile generation; optimize hot paths.

**Test:** Inject pathological object, assert timeout + skip.

---

### F-GEN-08: Encoding error (Thai characters)

**Trigger:** Object name/label contains Unicode that DXF version doesn't support.

**Detection:** Encoding validation pre-write.

**Severity:** MEDIUM

**User impact:** Affected text replaced with romanized version or `?`.

**Data integrity:** Visual loss; not data loss (original in model).

**Recovery:** AUTO with substitution.

**Response:**
```
1. Default to DXF R2010+ (supports UTF-8 with care)
2. For older formats: substitute via UnicodeDammit / fallback
3. Add note about substitution
```

**User message:**
```
ℹ Thai characters substituted in CAD file:

Some Thai labels were romanized for compatibility.
Open in AutoCAD R2010+ to see original characters.
```

**Logging:** Track encoding fallbacks; usually rare for R2010+.

**Prevention:** Default to R2010+ which supports UTF-8.

**Test:** Generate with Thai labels in old DXF format, assert fallback applied.

---

### F-GEN-09: Polygon self-intersection

**Trigger:** Room polygon or wall path crosses itself.

**Detection:** Geometry validator.

**Severity:** MEDIUM

**User impact:** Affected polygon may render incorrectly or be skipped.

**Data integrity:** Safe in DB.

**Recovery:** AUTO — attempt to fix; if can't, skip.

**Response:**
```
1. Detect self-intersection (Shapely)
2. Attempt automatic fix (buffer 0, etc.)
3. If fix changes area > 5%: skip with warning
4. If fix preserves shape: use fixed version with note
```

**User message:**
```
⚠ 1 room polygon had a self-intersection.
We attempted to fix it. Verify in Canvas:
• Room "Master BR" — [Inspect →]
```

**Logging:** Standard.

**Prevention:** Canvas should prevent self-intersecting drawing.

**Test:** Inject self-intersecting polygon, assert fix attempted + reported.

---

### F-GEN-10: Generator panic / unhandled exception

**Trigger:** Uncaught exception in generator code (a bug).

**Detection:** Top-level exception handler.

**Severity:** HIGH

**User impact:** Generation fails entirely.

**Data integrity:** Safe — caught before write.

**Recovery:** ESCALATE — log full context, retry once, then alert team.

**Response:**
```
1. Catch unhandled exception
2. Capture full context: model snapshot ID, run_id, traceback
3. Send to Sentry with high priority
4. Return generic error to user
5. Allow user to retry (next attempt may succeed if transient)
```

**User message:**
```
Something unexpected happened during CAD generation.

Engineering team has been notified. You can try again,
or contact support if it persists.
[Retry] [Contact support]

Reference: ERR-2026-05-12-1430
```

**Logging:**
```json
{
  "event": "generator_panic",
  "severity": "HIGH",
  "alert": true,
  "error_id": "ERR-2026-05-12-1430",
  "traceback": "...",
  "context": {...}
}
```

**Prevention:** Strict typing; unit tests; chaos testing.

**Test:** Inject random exception in generator, assert top-level handler triggers + Sentry call.

---

## 5. OUTPUT FAILURES

Failures during writing the generated file to storage.

### F-OUT-01: Storage backend (S3/GCS) unavailable

**Trigger:** Network failure to object store.

**Detection:** S3 SDK exception.

**Severity:** HIGH

**User impact:** Generation succeeded but file not delivered.

**Data integrity:** Safe — DXF in worker memory; can re-upload.

**Recovery:** RETRY with exponential backoff.

**Response:**
```
1. Catch storage exception
2. Retry: 3 attempts with backoff (1s, 3s, 9s)
3. If all fail: queue for later upload + alert ops
4. User sees "uploading..." state until success or final fail
```

**User message (final fail, rare):**
```
We're having trouble uploading your file.
Ops team has been notified. Your file is saved temporarily;
we'll deliver it as soon as the issue resolves.
[Refresh in 5 min]
```

**Logging:** Alert ops on second retry failure.

**Prevention:** Monitor storage health; have CDN fallback.

**Test:** Mock S3 to fail intermittently, assert retries + final delivery.

---

### F-OUT-02: File write permission denied

**Trigger:** Misconfigured bucket policy.

**Detection:** S3 SDK exception (403).

**Severity:** CRITICAL — likely affects all generations.

**User impact:** No files delivered.

**Data integrity:** Safe — file in worker memory.

**Recovery:** ESCALATE immediately.

**Response:**
```
1. Catch 403
2. Alert ops with high priority
3. Pause CAD generation feature
4. Show maintenance banner to users
```

**User message:**
```
CAD export is temporarily unavailable.
We're fixing it now. Estimated resolution: 30 min.
Your project data is unaffected.
```

**Logging:** Page on-call.

**Prevention:** Bucket policy IaC review; pre-flight check.

**Test:** Revoke perms in staging, assert detection + alerting.

---

### F-OUT-03: Quota exceeded (S3 storage)

**Trigger:** Project bucket near quota.

**Detection:** S3 exception or pre-flight check.

**Severity:** HIGH

**User impact:** Generation fails until cleanup.

**Data integrity:** Safe.

**Recovery:** AUTO cleanup of old generations or ESCALATE.

**Response:**
```
1. Check quota before write
2. If approaching limit: cleanup old generations (keep last 3 per project)
3. If still over: alert ops, fail current generation
```

**User message:**
```
Project storage is at limit. We're cleaning up old versions.
Try again in 1 minute.
[Retry]
```

**Logging:** Alert at 80% quota.

**Prevention:** Quota monitoring; auto-cleanup policy.

**Test:** Set low quota in staging, assert cleanup triggers.

---

### F-OUT-04: File checksum mismatch

**Trigger:** File written to storage doesn't match expected checksum (network corruption).

**Detection:** Post-write verification.

**Severity:** MEDIUM

**User impact:** Re-write attempted; usually transparent.

**Data integrity:** Safe.

**Recovery:** RETRY.

**Response:**
```
1. Compute SHA-256 of generated file
2. Upload to S3
3. Read back; verify checksum
4. If mismatch: delete + re-upload (3 attempts)
5. If still fails: F-OUT-02 escalation
```

**User message:** Not shown unless retry exhausted.

**Logging:** Standard; alert if rate > 0.1%.

**Prevention:** Storage SDK should handle this; we add belt+suspenders.

**Test:** Mock corruption, assert detection + retry.

---

### F-OUT-05: Generated file size exceeds limit

**Trigger:** DXF generated > 100 MB.

**Detection:** Size check before upload.

**Severity:** MEDIUM

**User impact:** Generation completes but file unwieldy.

**Data integrity:** Safe.

**Recovery:** AUTO — compress and warn user.

**Response:**
```
1. Detect size > 50 MB
2. Compress with zstd
3. Upload compressed
4. Warn user about size
5. If size > 100 MB even compressed: split per discipline
```

**User message:**
```
ℹ Generated file is large (62 MB).
Consider exporting per-discipline DXF files for easier handling.
[Per-discipline split] [Download anyway]
```

**Logging:** Track size distribution.

**Prevention:** Default to per-discipline splits for large projects.

**Test:** Generate large model, assert size warning + offer split.

---

### F-OUT-06: Download URL signing failure

**Trigger:** S3 presigned URL service unavailable.

**Detection:** Signer exception.

**Severity:** HIGH

**User impact:** File uploaded but user can't download.

**Data integrity:** Safe.

**Recovery:** RETRY.

**Response:**
```
1. Catch signer exception
2. Retry 3 times
3. If still fails: queue + alert ops
```

**User message:**
```
File is ready but download link is briefly unavailable.
[Retry download]
```

**Logging:** Alert ops.

**Prevention:** Multi-region signer setup.

**Test:** Mock signer fail, assert retry + user message.

---

## 6. ROUND-TRIP FAILURES

Failures when engineer re-uploads modified DXF.

### F-RT-01: Uploaded DXF unreadable

**Trigger:** Engineer uploads corrupted file or wrong format.

**Detection:** ezdxf load fails.

**Severity:** MEDIUM

**User impact:** Upload rejected.

**Data integrity:** Safe — model unchanged.

**Recovery:** MANUAL — engineer re-uploads.

**Response:**
```
1. Catch load exception
2. Reject upload
3. Provide diagnostic hints
```

**User message:**
```
We can't read this CAD file.

Possible causes:
• File saved in unsupported DXF version (try R2010+)
• File corrupted during transfer
• Not actually a DXF file (check extension)

[Upload again] [What's a valid format?]
```

**Logging:** Standard.

**Prevention:** Frontend file-type check before upload.

**Test:** Upload corrupted file, assert clear error message.

---

### F-RT-02: XDATA missing on all entities

**Trigger:** Engineer purged XDATA in AutoCAD, or file from non-SCAFFOLD source.

**Detection:** Parser finds no SCAFFOLD appid.

**Severity:** HIGH

**User impact:** Round-trip cannot match objects.

**Data integrity:** Safe — model unchanged.

**Recovery:** MANUAL — engineer makes choice.

**Response:**
```
1. Detect zero SCAFFOLD XDATA
2. Offer engineer 2 paths:
   a. "Import as new objects" — bring in via classification heuristics
   b. "Cancel" — don't import
```

**User message:**
```
This file has no SCAFFOLD identifiers.

Options:
• Import as new objects (we'll classify by shape)
• Cancel and re-download fresh DXF

[Import as new] [Cancel] [What does this mean?]
```

**Logging:** Standard.

**Prevention:** Educate engineers about preserving XDATA.

**Test:** Strip XDATA, attempt round-trip, assert offer.

---

### F-RT-03: spec_version mismatch on upload

**Trigger:** Engineer downloaded DXF from spec v2, but project is now v3.

**Detection:** XDATA spec_version vs current spec_version.

**Severity:** MEDIUM

**User impact:** Conflict resolution UI shown.

**Data integrity:** Safe.

**Recovery:** MANUAL — engineer chooses merge strategy.

**Response:**
```
1. Detect version mismatch
2. Show diff: changes in v3 that engineer's edits would overwrite
3. Engineer chooses:
   a. Merge — auto-merge non-conflicting changes
   b. Override — engineer's changes win
   c. Cancel — refresh DXF first
```

**User message:**
```
Project has changed since you downloaded.

Spec v3 has 4 changes since v2:
• Wall W1 thickness: 100mm → 120mm
• Door D2 swing direction: reversed
• ...

How should we handle your edits?
[Merge changes] [Engineer's changes win] [Cancel]
```

**Logging:** Track conflict frequency.

**Prevention:** Show "fresh DXF available" indicator when engineer is editing.

**Test:** Bump version mid-edit, simulate upload, assert conflict UI.

---

### F-RT-04: Engineer-modified an engineer-only property without locking

**Trigger:** Engineer adds geometry; system can't tell if it's a structural element or annotation.

**Detection:** Object classifier produces ambiguous result.

**Severity:** MEDIUM

**User impact:** Engineer prompted to classify.

**Data integrity:** Safe.

**Recovery:** MANUAL — engineer classifies.

**Response:**
```
1. Classify new entities by shape + layer
2. Confidence ≥ 0.85: import as predicted type
3. Confidence < 0.85: queue for engineer classification
```

**User message:**
```
2 new objects need classification:

• Object on layer S-BEAM (DXF entity 442)
  Is this a [Beam] [Annotation] [Other]?

• Object on layer A-ANNO (DXF entity 519)
  Is this a [Wall] [Annotation] [Other]?

[Classify all] [Skip]
```

**Logging:** Track classification accuracy.

**Prevention:** Better classifier; tighter layer conventions.

**Test:** Add ambiguous entity, assert prompt.

---

### F-RT-05: Engineer deleted object (intentionally or accidentally)

**Trigger:** Object_id from previous version not in uploaded DXF.

**Detection:** Diff of object sets.

**Severity:** MEDIUM

**User impact:** Confirmation prompt before applying.

**Data integrity:** Safe.

**Recovery:** MANUAL — engineer confirms.

**Response:**
```
1. Detect deleted objects
2. Show summary before applying
3. Engineer confirms or cancels
```

**User message:**
```
Detected deletions:

• 1 beam removed (B3)
• 2 walls removed (W7, W8)
• 1 door removed (D5)

Apply these deletions to the model?
This will remove these objects permanently (recoverable via audit).
[Apply] [Cancel]
```

**Logging:** Audit entry for each deletion.

**Prevention:** Soft delete; recoverable for 30 days.

**Test:** Delete objects, upload, assert confirmation.

---

### F-RT-06: New objects without classification confidence

**Trigger:** Engineer drew lines that AI cannot classify.

**Detection:** Classifier returns "unknown" with low confidence.

**Severity:** LOW

**User impact:** Objects imported as `engineer_drawn` category; manual classification later.

**Data integrity:** Safe.

**Recovery:** MANUAL.

**Response:**
```
1. Import as kind="engineer_drawn"
2. Flag for engineer to classify later
3. These objects don't trigger calculations until classified
```

**User message:**
```
ℹ 3 new objects imported as "engineer_drawn"
   Classify them later in the Review tab to enable
   calculations and document generation.
   [Classify now] [Later]
```

**Logging:** Standard.

**Prevention:** Educate engineers about XDATA preservation.

**Test:** Add un-classifiable objects, assert engineer_drawn import.

---

### F-RT-07: Object_id collision (duplicate UUIDs)

**Trigger:** Engineer copied an entity, XDATA copied along with it.

**Detection:** Multiple entities with same object_id in upload.

**Severity:** MEDIUM

**User impact:** System chooses one, generates new UUID for duplicate.

**Data integrity:** Safe.

**Recovery:** AUTO with notice.

**Response:**
```
1. Detect duplicate object_ids
2. Keep first (oldest position in file)
3. Reassign UUIDs to duplicates
4. Add to round-trip notes
```

**User message:**
```
ℹ Detected 2 duplicate object identifiers.
We've kept the originals and renamed the copies.
Review in Canvas to verify the copies are intended.
```

**Logging:** Standard.

**Prevention:** Educate engineers; deduplication tool in plugin.

**Test:** Duplicate entity, assert deduplication.

---

### F-RT-08: Round-trip resulted in invalid model

**Trigger:** Engineer's edits create model that fails validation (e.g., disconnected walls, oversized rooms).

**Detection:** Post-merge validation pass.

**Severity:** HIGH

**User impact:** Changes rejected or applied with warnings.

**Data integrity:** Safe — pre-merge model preserved.

**Recovery:** MANUAL — engineer fixes.

**Response:**
```
1. Apply changes to staging model
2. Run validation
3. If critical issues: reject merge, show issues
4. If warnings only: allow merge with banner
```

**User message:**
```
⚠ Your edits result in a model with issues:

CRITICAL (blocks merge):
• Wall W4 is disconnected from any room
• Beam B7 exceeds 20m span (max 15m for residential)

Fix these and re-upload, or cancel this merge.
[Fix in CAD] [Cancel merge]
```

**Logging:** Track validation pass rate post round-trip.

**Prevention:** Pre-validate in plugin if possible.

**Test:** Engineer creates invalid model, upload, assert rejection.

---

## 7. INTEGRATION FAILURES

Failures with external libraries and services.

### F-INT-01: ezdxf version incompatibility

**Trigger:** ezdxf upgraded; existing test fails.

**Detection:** CI catches; or runtime if untested path.

**Severity:** HIGH (if reaches production)

**User impact:** Generation breaks.

**Data integrity:** Safe.

**Recovery:** ROLLBACK to previous version.

**Response:**
```
1. CI pins ezdxf version
2. Upgrade requires test suite pass
3. If issue in prod: instant rollback via deployment config
```

**User message:**
```
Brief disruption to CAD export.
Restoring previous version. [auto-resolves]
```

**Logging:** Alert ops.

**Prevention:** Vendor lock; regression tests.

**Test:** N/A — process is the test.

---

### F-INT-02: Block library file missing

**Trigger:** Block library DWG file not in deployed artifacts.

**Detection:** First generation attempt fails.

**Severity:** HIGH

**User impact:** All generations affected until fixed.

**Data integrity:** Safe.

**Recovery:** ESCALATE deploy fix.

**Response:** Generation falls back to placeholder blocks (per F-GEN-03).

**User message:** Per F-GEN-03.

**Logging:** Alert ops; CI should have caught this.

**Prevention:** CI verifies block library presence in image.

**Test:** Build image without block library, assert deployment fails.

---

### F-INT-03: Backend API timeout

**Trigger:** Generator calls model API; API hangs.

**Detection:** Per-request timeout (30s).

**Severity:** HIGH

**User impact:** Generation aborts.

**Data integrity:** Safe.

**Recovery:** RETRY.

**Response:**
```
1. Set strict timeout per API call (30s)
2. Retry once after 1s
3. If second timeout: escalate to user
```

**User message:**
```
Connection issue while generating.
[Retry]
```

**Logging:** Alert if timeout rate > 1%.

**Prevention:** API performance budget; circuit breakers.

**Test:** Mock slow API, assert timeout + retry.

---

### F-INT-04: Database connection lost mid-generation

**Trigger:** DB pool exhausted or network blip.

**Detection:** DB driver exception.

**Severity:** HIGH

**User impact:** Generation aborts.

**Data integrity:** Safe — partial output discarded.

**Recovery:** RETRY.

**Response:**
```
1. Catch DB exception
2. Retry up to 3 times with backoff
3. Final failure: report to user
```

**User message:**
```
Brief database hiccup. Retrying...
[Spinner; usually resolves in seconds]
```

**Logging:** Standard; alert on rate.

**Prevention:** Connection pool sized correctly; retry middleware.

**Test:** Drop DB connection, assert retry succeeds.

---

### F-INT-05: AutoLISP template engine failure

**Trigger:** Jinja2 template syntax error or missing variable.

**Detection:** Template render exception.

**Severity:** MEDIUM

**User impact:** LSP file not generated; DXF unaffected.

**Data integrity:** Safe.

**Recovery:** ESCALATE — likely code bug.

**Response:**
```
1. Catch template exception
2. Skip LSP generation
3. Add note to generation report
4. DXF still delivered
```

**User message:**
```
ℹ AutoLISP file unavailable this run.
DXF file is fine. Engineering team notified.
```

**Logging:** Alert.

**Prevention:** Template unit tests; CI coverage.

**Test:** Break template, assert graceful fallback.

---

### F-INT-06: Cache backend unavailable

**Trigger:** Redis down.

**Detection:** Cache client exception.

**Severity:** MEDIUM (degraded perf)

**User impact:** Slower generation; doesn't fail.

**Data integrity:** Safe.

**Recovery:** AUTO — bypass cache.

**Response:**
```
1. Catch cache exception
2. Compute uncached
3. Don't try to set cache
4. Continue normally (slower)
```

**User message:** None.

**Logging:** Alert if extended outage.

**Prevention:** Cache as optimization, not hard dependency.

**Test:** Stop Redis, assert generation still works (just slower).

---

## 8. SYSTEM FAILURES

Runtime environment failures.

### F-SYS-01: Worker pod / container crash

**Trigger:** OOM, network partition, deployment issue.

**Detection:** Job orchestrator (K8s, etc.) notices.

**Severity:** HIGH

**User impact:** In-flight generation lost; auto-restart.

**Data integrity:** Safe — partial work discarded.

**Recovery:** AUTO — orchestrator restarts; job retried.

**Response:**
```
1. Job state stored in DB (not in worker memory)
2. On worker death: orchestrator restarts pod
3. New worker picks up job from queue
4. If retried 3 times: escalate
```

**User message:**
```
Worker issue; retrying automatically. ~30 seconds.
```

**Logging:** Alert on crash; track crash rate.

**Prevention:** Memory budget; resource limits; health checks.

**Test:** Kill worker mid-job, assert recovery.

---

### F-SYS-02: Disk full on worker

**Trigger:** Temporary files accumulated; ephemeral storage exhausted.

**Detection:** I/O error.

**Severity:** HIGH

**User impact:** Generation fails on that worker.

**Data integrity:** Safe.

**Recovery:** AUTO — cleanup + retry on different worker.

**Response:**
```
1. Catch I/O error
2. Cleanup tmp files
3. Mark worker unhealthy
4. Orchestrator routes new jobs elsewhere
5. Retry job on different worker
```

**User message:** Per F-SYS-01.

**Logging:** Alert.

**Prevention:** TMPDIR cleanup; disk monitoring.

**Test:** Fill disk in staging, assert recovery.

---

### F-SYS-03: Time skew (clock drift)

**Trigger:** Worker clock significantly different from server.

**Detection:** Time check on JWT or audit timestamp.

**Severity:** MEDIUM

**User impact:** Audit timestamps may be off; rare to cause failure.

**Data integrity:** Audit trail may have anomalies.

**Recovery:** AUTO — NTP sync forced.

**Response:**
```
1. Detect drift > 60s
2. Force NTP sync
3. Mark worker unhealthy if can't sync
4. Audit entries flagged for review
```

**User message:** None.

**Logging:** Alert on persistent drift.

**Prevention:** NTP daemon; monitoring.

**Test:** N/A operationally.

---

### F-SYS-04: Region failover

**Trigger:** Primary region unavailable.

**Detection:** Health checks.

**Severity:** CRITICAL

**User impact:** Failover to secondary region (5-10 min).

**Data integrity:** Safe — replicated.

**Recovery:** AUTO failover; ESCALATE if not.

**Response:**
```
1. Traffic shifts to secondary region
2. In-flight jobs retried in secondary
3. User sees brief outage
```

**User message:**
```
We're failing over to a backup region. ~5 minutes.
Your data is safe.
```

**Logging:** Alert ops + comms team.

**Prevention:** Multi-region deployment; tested failover.

**Test:** Quarterly failover drill.

---

### F-SYS-05: Dependency upgrade breaks production

**Trigger:** Auto-merged dependabot PR or manual upgrade.

**Detection:** Production errors after deploy.

**Severity:** HIGH

**User impact:** Generations failing.

**Data integrity:** Safe.

**Recovery:** ROLLBACK.

**Response:**
```
1. Auto-rollback on >5% error rate spike
2. Alert team
3. Hotfix path: revert, deploy, then investigate
```

**User message:**
```
Brief disruption. Restoring previous version.
[auto-resolves in 2-3 min]
```

**Logging:** Alert + post-mortem.

**Prevention:** Canary deployments; SLO-based rollback.

**Test:** Practice rollback procedure quarterly.

---

## 9. Failure Response Matrix

Cross-reference: severity × recovery type → action.

```
              | AUTO        | RETRY       | MANUAL       | ESCALATE
─────────────┼────────────┼────────────┼─────────────┼──────────────
CRITICAL     │ Alert ops   │ Alert + try │ Alert + UI   │ Page on-call
             │ Track       │ Track       │ Track        │
─────────────┼────────────┼────────────┼─────────────┼──────────────
HIGH         │ Log + track │ Try; alert  │ User msg +   │ Alert team
             │ on rate     │ if exhausted│ inline help  │
─────────────┼────────────┼────────────┼─────────────┼──────────────
MEDIUM       │ Log + track │ Try silent  │ User msg     │ Backlog
             │             │             │              │ ticket
─────────────┼────────────┼────────────┼─────────────┼──────────────
LOW          │ Trace log   │ Silent retry│ User msg     │ —
             │             │             │ optional     │
```

---

## 10. Logging & Telemetry

### 10.1 Required Log Fields

Every failure log includes:

```json
{
  "timestamp": "ISO-8601",
  "level": "error|warn|info",
  "event": "failure_code",
  "severity": "CRITICAL|HIGH|MEDIUM|LOW",
  "recovery": "AUTO|RETRY|MANUAL|ESCALATE",
  "alert": true|false,
  "error_id": "ERR-YYYY-MM-DD-HHMM",
  "project_id": "...",
  "run_id": "...",
  "spec_version": 3,
  "audit_tag": "SCAFFOLD-RUN:...",
  "user_id": "...",
  "worker_id": "...",
  "trace_id": "...",
  "details": { ... }
}
```

### 10.2 Metrics to Track

```
Generation success rate    (target > 99%)
Generation p50/p95 latency (p95 < 60s)
Skip rate                  (objects skipped / total)
Round-trip success rate    (target > 95%)
Retry rate                 (target < 5%)
Block library hit rate     (target > 99%)
Memory peak per generation (alert > 4 GB)
Error frequency by code    (alert on spikes)
```

### 10.3 Alerts

```
Page on-call:
- CRITICAL severity failure
- > 10% generation failure rate (rolling 5 min)
- Region failover initiated

Slack alert:
- HIGH severity failure
- > 1% generation failure rate
- New failure code appearing in logs

Daily digest:
- MEDIUM severity failure summary
- Skip rate trends
- Performance trends
```

---

## 11. User Communication Patterns

### 11.1 Message Tone

```
DO:
✓ Plain language, no jargon
✓ Tell them what happened, why, what to do
✓ Acknowledge their effort
✓ Provide next action

DON'T:
✗ Blame the user
✗ Show stack traces
✗ Use error codes alone (always have human text)
✗ Apologize excessively
```

### 11.2 Message Templates

#### Template 11.2.1: Inline Error (Validation)

```
⚠ {COUNT} {THING}{plural?} need{singular?s} {ACTION}:

• {ITEM_1}                                            [Fix →]
• {ITEM_2}                                            [Fix →]

{Optional helpful context}
```

#### Template 11.2.2: Transient Failure (Retry)

```
{Brief description of what happened, no fault assigned}

[Retry]                                          [Cancel]
```

#### Template 11.2.3: Permanent Failure (Manual)

```
We can't {ACTION} because {REASON in plain words}.

To proceed:
• {STEP 1}
• {STEP 2}

[Action button] [Get help]
```

#### Template 11.2.4: System Failure (Escalated)

```
Something unexpected happened.

Engineering team has been notified. You can:
• Try again — sometimes this resolves
• Continue with other work — your data is safe
• Contact support and reference {ERROR_ID}

[Try again] [Contact support]

Reference: {ERROR_ID}
```

### 11.3 What to Show vs Hide

```
SHOW user:
- What happened (in plain language)
- What they can do
- How long resolution takes (if known)
- Error reference ID (for support)

HIDE from user (but log internally):
- Stack traces
- Internal error codes
- Library versions
- Worker identifiers
- Internal IPs / URLs
```

---

## 12. Recovery Procedures

### 12.1 Self-Service Recovery (User)

For failures with `Recovery: RETRY` or `Recovery: MANUAL`:

```
1. User sees error message with action button
2. User clicks "Retry" or follows instructions
3. System logs the recovery attempt
4. If recovery succeeds: silent (don't celebrate)
5. If recovery fails: escalate to ESCALATE path
```

### 12.2 Assisted Recovery (Support)

For failures requiring support touch:

```
1. User sees error with reference ID
2. Contacts support (email/chat)
3. Support looks up reference ID in log aggregator
4. Sees full context including stack trace
5. Triages: bug fix? data fix? workaround?
6. Provides resolution to user
```

### 12.3 Engineering Recovery (Critical)

For CRITICAL failures:

```
1. Page on-call engineer
2. On-call follows runbook (Section 14)
3. Triage: rollback / hotfix / data restore
4. Communicate with affected users
5. Post-mortem after resolution
```

### 12.4 Data Recovery

For data integrity issues:

```
1. Identify scope (which projects, runs affected)
2. Identify root cause
3. Determine recovery strategy:
   - Replay from audit log (preferred)
   - Restore from backup (if data lost)
   - Manual reconstruction (last resort)
4. Validate recovery (compare to backup)
5. Communicate to affected users
6. Post-mortem
```

---

## 13. Test Coverage Requirements

### 13.1 Failure Mode Test Matrix

Every failure mode in this document must have:
- ✅ At least one automated test reproducing it
- ✅ Assertion on response (error code + payload)
- ✅ Assertion on log output (key fields present)
- ✅ Assertion on user message

### 13.2 Coverage Targets

```
INPUT failures:       100% (all 8 modes tested)
GENERATION failures:  100% (all 10 modes tested)
OUTPUT failures:      90% (most via mocks)
ROUND-TRIP failures:  100% (all 8 modes tested)
INTEGRATION failures: 80% (some via runtime tests)
SYSTEM failures:      Drills (quarterly)
```

### 13.3 Chaos Testing

Quarterly chaos tests:
- Kill workers mid-generation
- Block S3 access
- Inject DB latency
- Simulate region failover
- Inject library exceptions

---

## 14. Runbook Templates

### 14.1 Generation Failure Spike

**Trigger:** Generation failure rate > 5% in 5 min.

**Steps:**
1. Check error breakdown by failure code
2. Identify top contributing failure
3. Check recent deploys (rollback candidate?)
4. Check infrastructure (ezdxf upgrade, storage health)
5. If known cause: apply fix or rollback
6. If unknown: investigate logs for patterns
7. Communicate status to users via banner
8. Post-mortem after resolution

### 14.2 Storage Outage

**Trigger:** F-OUT-01 or F-OUT-02 alert.

**Steps:**
1. Verify storage provider status page
2. If provider issue: enable maintenance banner
3. If our config: revert IaC; redeploy
4. Verify generation works on test project
5. Communicate resolution

### 14.3 Round-Trip Data Loss

**Trigger:** F-RT-08 escalation or user report.

**Steps:**
1. Identify affected project + run_id
2. Pull audit log entries
3. Determine what was lost: which objects, properties
4. Replay from audit log into staging
5. Verify reconstruction matches engineer's intent
6. Apply to production (with engineer approval)
7. Post-mortem on root cause

### 14.4 Critical Library Vulnerability

**Trigger:** CVE published affecting ezdxf or AutoLISP rendering.

**Steps:**
1. Assess: does CVE affect our usage path?
2. If yes: pause generation feature
3. Apply patched library version
4. Run full regression test suite
5. Deploy with canary
6. Resume feature; communicate to users

---

## 15. Versioning

```
v1.0 (2026-05) Initial release
   - 43 failure modes across 6 categories
   - Severity matrix + response patterns
   - User communication templates
   - Logging schema
   - Runbook templates

Pending v1.1:
   - 3D viewport failure modes (Phase 2)
   - IFC import failure modes (Phase 2)
   - Multi-engineer concurrent edit failures
   - Plugin update / migration failure modes
```

---

End of `07_FAILURE_MODES.md`. Read in conjunction with:
- `00_INDEX.md` — overview of all 7 CAD spec files
- `01_SCOPE_AND_BOUNDARIES.md` — what's in/out of scope
- `02_DATA_CONTRACT.md` — XDATA schema (referenced in F-GEN-06, F-RT-02)
- `03_DXF_GENERATION_PIPELINE.md` — generator architecture
- `04_VERSION_COMPATIBILITY.md` — DXF version matrix
- `05_VALIDATION_AND_TESTS.md` — test conventions
- `06_REFERENCE_OUTPUT_SPEC.md` — output format spec
- `SCAFFOLD_BIM_NATIVE_DOCUMENT_CATALOG.md` — document generation context
