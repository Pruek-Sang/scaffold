# SCAFFOLD Observability Specification

> **File:** `SCAFFOLD_OBSERVABILITY_SPEC.md`
> **Purpose:** Define logging, metrics, tracing, alerting strategy across all SCAFFOLD services
> **Companion to:** All service specs (each emits per this doc) + `SCAFFOLD_STORAGE_STRATEGY_SPEC.md` (telemetry storage)
> **Audience:** Backend engineers, SRE, on-call engineers
> **Version:** 1.0 (2026-05)

---

## Table of Contents

```
0. How to Read
1. Observability Philosophy (5 principles)
2. The Three Pillars
3. Logging Strategy
4. Metrics Strategy
5. Tracing Strategy
6. Alerting Strategy
7. Dashboards Catalog
8. SLI/SLO Definitions
9. On-Call Rotation
10. Runbook Integration
11. Cost Monitoring
12. Privacy & PII in Telemetry
13. Tools & Stack
14. Service-Specific Telemetry
15. Versioning
```

---

## 0. How to Read

Observability = ability to ask any question about system behavior in production. This spec ensures:

```
- Every service emits standard signals
- Signals are correlated (trace_id, project_id)
- Operators can debug from telemetry alone (no SSH needed)
- Cost of observability stays sustainable
```

Reading paths:
- Service implementer: Sections 3, 4, 5, 14
- SRE / on-call: Sections 6, 7, 9, 10
- Compliance: Section 12

---

## 1. Observability Philosophy

### 1.1 Five Principles

#### Principle 1: Telemetry is product, not afterthought

Telemetry quality matches code quality:
- Reviewed in PR
- Tested in staging
- Maintained over time
- Deprecated cleanly

#### Principle 2: Correlate everything

Every log, metric, and trace carries:
- `trace_id` — request flow across services
- `project_id` — business context
- `user_id` — actor (when applicable)
- `service` — emitter
- `version` — code version
- `environment` — dev/staging/prod

This makes "what happened with project X yesterday" answerable.

#### Principle 3: Errors are signals, not noise

```
Every error logged at ERROR level → alert-able
Every error has:
- Error code (taxonomy)
- User-actionable message
- Internal debug context
- Recovery action taken
```

If we log too many errors that aren't actionable: reduce noise, don't ignore.

#### Principle 4: User-facing signals only

We log technical signals (perf, errors). We do NOT log:
- User content (BIM model details)
- Conversation text (PII)
- Authentication credentials
- Personal info

Aggregate counts are fine: "120 projects active" not "Project ABC by User X".

#### Principle 5: Cost-aware

Telemetry budget < 5% of infrastructure cost:
- Sample high-frequency traces (10-100%)
- Aggregate metrics (don't store raw)
- Retain logs per importance (errors > info > debug)
- Cold tier old data

### 1.2 What This Spec Is NOT

- ❌ Not an APM tool selection guide (DECISION_PENDING)
- ❌ Not a security event monitoring spec (separate)
- ❌ Not a business analytics spec (different audience)
- ❌ Not a tutorial on observability concepts

---

## 2. The Three Pillars

### 2.1 Three Pillars

```
┌──────────────────────────────────────────────────────────┐
│                   OBSERVABILITY                           │
├──────────────┬──────────────────┬─────────────────────────┤
│              │                  │                         │
│    LOGS      │     METRICS      │       TRACES            │
│              │                  │                         │
│  What/Why    │  How much/often  │  Where time was spent   │
│              │                  │                         │
│  Events,     │  Counters,       │  Spans of work,         │
│  errors,     │  gauges,         │  parent-child           │
│  diagnostics │  histograms      │  relationships          │
│              │                  │                         │
└──────────────┴──────────────────┴─────────────────────────┘
        ↓             ↓                      ↓
   Aggregator     Time-series           Trace store
   (Loki, ELK)   (Prometheus,          (Jaeger, Tempo,
                  Datadog)              Honeycomb)
```

### 2.2 When to Use Which

```
Question: "Did this user's request succeed?"
→ Logs

Question: "What % of requests succeed?"
→ Metrics

Question: "Where did this slow request spend time?"
→ Traces

Question: "How many errors per hour, broken down by service?"
→ Metrics

Question: "What was the error message for failed login at 14:32?"
→ Logs

Question: "Was the DB or the AI service the bottleneck?"
→ Traces
```

---

## 3. Logging Strategy

### 3.1 Log Levels

```
TRACE: very detailed, debugging only (production: off)
DEBUG: detailed, development (production: off)
INFO:  notable events (request start/end, state changes)
WARN:  unusual but not erroneous (rate limited, retry succeeded)
ERROR: something failed (alertable)
FATAL: service-stopping; should auto-restart
```

### 3.2 Structured Logging

All logs are JSON (one event per line):

```json
{
  "timestamp": "2026-05-12T14:30:00.123+07:00",
  "level": "info",
  "service": "ai-service",
  "version": "1.0.5",
  "env": "production",
  "trace_id": "uuid",
  "span_id": "uuid",
  "project_id": "uuid",
  "user_id": "uuid (if available)",
  "event": "conversation_completed",
  "message": "Conversation completed successfully",
  "duration_ms": 8400,
  "data": {
    "tokens_input": 5240,
    "tokens_output": 1180,
    "cost_usd": 0.018
  }
}
```

### 3.3 Required Fields

Every log must have:

```
timestamp:  ISO 8601 with timezone
level:      severity
service:    emitter name
version:    code version (for "which build had this bug")
env:        prod/staging/dev
trace_id:   distributed trace ID
event:      structured event name (snake_case)
message:    human-readable summary
```

### 3.4 Standard Event Names

Use a controlled vocabulary:

```
Lifecycle:
- service_started
- service_stopped
- pod_terminated_gracefully

Request:
- http_request_received
- http_request_completed
- grpc_request_received
- ws_connection_opened
- ws_connection_closed

Business events:
- project_created
- project_archived
- model_updated
- document_generated
- engineer_signoff
- conversation_completed
- calculation_executed
- validation_completed
- payment_received  (in scope of pricing spec)

Failures:
- error_occurred
- request_failed
- dependency_unavailable
- circuit_breaker_opened
- rate_limit_exceeded

Operational:
- cache_invalidated
- migration_started
- migration_completed
- backup_succeeded
- backup_failed
```

### 3.5 Log Sampling

```
ERROR / FATAL: 100% (never sampled)
WARN: 100%
INFO: 100% by default
        Configurable per service (e.g., 10% for ultra-high-volume events)
DEBUG / TRACE: 0% in production (enabled via feature flag)

Sampling decision logged:
{
  "sampled": true,
  "sample_rate": 0.1
}
```

### 3.6 Log Retention

```
HOT (queryable, fast):
- ERROR + WARN: 30 days
- INFO: 14 days
- Debug: 1 day (when enabled)

COLD (archived, slow queries):
- All levels: 7 years (audit-related events)
- Other events: 90 days

Archive location: S3 (parquet format, compressed)
```

### 3.7 Log Aggregation

```
Application → stdout (JSON)
            → log collector (Fluent Bit / Vector / etc.)
            → aggregator (Loki / Elasticsearch / managed)
            → query interface (Grafana / Kibana)
            → S3 cold storage (after retention)
```

### 3.8 What NOT to Log

```
NEVER log:
- Passwords (even hashed)
- Authentication tokens
- API keys
- Credit card numbers
- Government IDs
- Email addresses (use user_id instead)
- Phone numbers
- Project content (full BIM data, conversation text)
- Engineer license numbers (use license_id reference)

PII redaction:
- Apply at log emission (in app code)
- Apply again at collector (defense-in-depth)
- Audit periodically
```

### 3.9 Per-Service Log Volume Budget

```
ai-service:           < 50 MB/min
calc-engine:          < 30 MB/min
validation-engine:    < 20 MB/min
doc-generator:        < 30 MB/min
realtime-sync:        < 50 MB/min
bim-service:          < 40 MB/min

Total: ~220 MB/min = ~320 GB/day

Alert if exceeded: indicates leaky logging.
```

---

## 4. Metrics Strategy

### 4.1 Metric Types

```
Counter:   monotonically increasing (requests, errors)
Gauge:     point-in-time value (active connections)
Histogram: distribution (latency, sizes)
Summary:   pre-aggregated quantiles
```

### 4.2 Naming Convention

```
{service}.{component}.{measurement}[_{unit}]

Examples:
ai_service.requests.total
ai_service.requests.duration_ms
ai_service.tokens.input.total
calc_engine.cache.hit_rate
calc_engine.executions.duration_ms
doc_generator.queue.depth
ws.connections.active
ws.messages.per_second

Units (when applicable):
_ms     milliseconds
_sec    seconds
_bytes  bytes
_total  cumulative count (for counters)
_ratio  0-1 ratio
_pct    0-100 percent
```

### 4.3 Standard Labels

Every metric has labels for slicing:

```
Common:
- service:        service name
- env:            production/staging/dev
- version:        code version
- pod:            pod/instance id (cardinality concern; sample)

Request:
- method:         GET/POST/etc.
- route:          /v1/api/...
- status_code:    HTTP status
- success:        true/false

Business:
- tier:           brief/detailed/structured (AI service)
- discipline:     arch/elec/sani/civ
- document_type:  floor_plan/sld/etc.
- model_name:     LLM model

Performance:
- cache_status:   hit/miss
- error_code:     specific error
```

### 4.4 Cardinality Limits

```
Avoid high-cardinality labels:
- user_id: NO (millions of users)
- project_id: NO (millions of projects)
- session_id: NO

Use sparingly:
- pod: ~100 instances OK
- error_code: ~50 OK

Reasoning: TSDBs explode with high cardinality.
```

For per-user / per-project investigation: use logs + traces, not metrics.

### 4.5 Universal Metrics (Every Service)

```
{service}.up                              gauge      (1 = up, 0 = down)
{service}.requests.total                  counter    (label: method, route, status)
{service}.requests.duration_ms            histogram  (label: method, route)
{service}.requests.in_flight              gauge
{service}.errors.total                    counter    (label: error_code)
{service}.dependencies.calls.total        counter    (label: dependency, status)
{service}.dependencies.duration_ms        histogram  (label: dependency)
{service}.memory.bytes                    gauge
{service}.cpu.percent                     gauge
{service}.goroutines / threads            gauge
```

### 4.6 Collection Frequency

```
Real-time critical:    10 seconds  (requests, errors)
Standard:              30 seconds  (most metrics)
Low-frequency:         1 minute    (memory, disk)
Very low-frequency:    5 minutes   (cost, business metrics)
```

### 4.7 Retention

```
High resolution (10s-1m):     14 days
Medium (5m aggregates):       90 days
Low (1h aggregates):          1 year
Yearly (1d aggregates):       forever
```

---

## 5. Tracing Strategy

### 5.1 OpenTelemetry Standard

All services emit OpenTelemetry-compatible traces:

```
- Spans with parent-child relationships
- Standard semantic conventions
- W3C Trace Context propagation
- Vendor-agnostic (Jaeger / Tempo / managed)
```

### 5.2 Trace Initiation

Traces start at the edge:

```
HTTP request arrives at API gateway
   ↓
Gateway generates trace_id, span_id
   ↓
Adds W3C trace context headers:
   traceparent: 00-{trace_id}-{span_id}-01
   tracestate: scaffold=...
   ↓
Forwards request to backend service
   ↓
Backend service continues trace
   ↓
Calls dependencies (DB, Redis, calc engine)
   ↓
Each call is a child span
```

### 5.3 Standard Span Attributes

```
Per span:
- name:          operation name (e.g., "ai_service.handle_message")
- start_time
- duration_ms
- status:        ok / error
- error_message: if status=error

Service attributes:
- service.name
- service.version
- deployment.environment

HTTP attributes (for HTTP spans):
- http.method
- http.url
- http.status_code
- http.user_agent

DB attributes (for DB spans):
- db.system:     postgresql / redis
- db.statement:  REDACTED (or sanitized)
- db.rows_affected

Business attributes:
- project_id
- user_id (when applicable)
- tier
- discipline
```

### 5.4 Trace Sampling

```
Always sampled (100%):
- Errors
- Slow requests (> p95 latency)
- Specific user IDs (debug mode)

Probabilistic sampling (default):
- Production: 10%
- Staging: 100%
- Development: 100%

Reasoning: full sampling expensive at scale.
Sampling decision: head-based (decide at trace start).
```

### 5.5 Trace Context Across Services

```
HTTP → HTTP:
   W3C traceparent header propagated

HTTP → gRPC:
   metadata propagated

HTTP → Queue:
   Queue message includes trace context

HTTP → AI provider:
   trace_id passed in request body (not propagated to LLM, but logged)
```

### 5.6 Critical Path Traces

For specific user journeys, trace end-to-end:

```
"User creates project" trace:
  api_gateway.receive_request
  ├── auth.verify_token
  ├── bim_service.create_project
  │   └── db.insert_project
  └── ai_service.initialize_conversation
      └── ai_provider.completion (annotated, not propagated)

"Generate floor plan" trace:
  api_gateway.receive_request
  ├── auth.verify_token
  ├── doc_generator.enqueue_job
  └── (later, in worker)
      worker.process_job
      ├── bim_service.load_model
      │   ├── db.query (× many)
      ├── calc_engine.batch_execute
      │   ├── calc.execute_formula (× many)
      │   └── audit.write (× many)
      ├── renderer.render_pdf
      │   ├── pandoc.compile
      │   └── tectonic.compile
      └── s3.upload
```

---

## 6. Alerting Strategy

### 6.1 Alert Severity

```
P1 (page on-call):
- Service completely down
- Data loss occurring
- Security incident
- > 50% error rate (5 min)

P2 (page within business hours):
- Degraded performance (p95 > 2× target)
- High error rate (5-50%, 15 min)
- Important dependency down
- Significant cost spike

P3 (Slack alert):
- Approaching SLO breach
- New error type emerging
- Cache hit rate dropping

P4 (Slack info):
- Daily digest
- Performance trends
```

### 6.2 Alert Rules

#### Per-Service Health

```yaml
- alert: ServiceDown
  expr: up{job="ai-service"} == 0
  for: 2m
  severity: P1
  description: "AI Service is down for 2+ minutes"
  runbook: /runbooks/service_down.md

- alert: HighErrorRate
  expr: |
    rate(ai_service_errors_total[5m]) / 
    rate(ai_service_requests_total[5m]) > 0.05
  for: 5m
  severity: P2
  description: "AI Service error rate > 5%"
```

#### Latency

```yaml
- alert: HighLatency_p95
  expr: |
    histogram_quantile(0.95, 
      rate(ai_service_requests_duration_ms_bucket[5m])
    ) > 3000
  for: 10m
  severity: P2
  description: "AI Service p95 latency > 3s"
```

#### Business Metrics

```yaml
- alert: ConversationsPerHourDrop
  expr: |
    rate(ai_service_conversations_completed_total[1h]) <
    rate(ai_service_conversations_completed_total[1h] offset 1d) * 0.5
  severity: P2
  description: "Conversations/hour dropped > 50% vs same time yesterday"

- alert: CostSpike
  expr: |
    increase(ai_service_cost_usd_total[1h]) > 100
  severity: P2
  description: "AI cost > $100/hour"
```

#### Capacity

```yaml
- alert: DiskAlmostFull
  expr: |
    (node_filesystem_size_bytes - node_filesystem_avail_bytes) / 
    node_filesystem_size_bytes > 0.85
  for: 15m
  severity: P2
  description: "Disk > 85% full"

- alert: RedisMemoryHigh
  expr: redis_memory_used_ratio > 0.85
  for: 10m
  severity: P2

- alert: DBConnectionsHigh
  expr: pgbouncer_active_clients / pgbouncer_max_clients > 0.85
  for: 5m
  severity: P2
```

#### Dependencies

```yaml
- alert: AIProviderFailing
  expr: |
    rate(ai_service_dependencies_calls_total{dependency="llm",status="error"}[5m]) /
    rate(ai_service_dependencies_calls_total{dependency="llm"}[5m]) > 0.10
  for: 5m
  severity: P2
  description: "LLM provider error rate > 10%"

- alert: ProviderLatencyHigh
  expr: |
    histogram_quantile(0.95,
      rate(ai_service_dependencies_duration_ms_bucket{dependency="llm"}[5m])
    ) > 10000
  severity: P3
```

### 6.3 Alert Routing

```
P1: PagerDuty / Opsgenie → on-call engineer (24/7)
P2: PagerDuty business hours / Slack #scaffold-ops
P3: Slack #scaffold-ops
P4: Daily Slack digest
```

### 6.4 Alert Fatigue Prevention

```
- Group related alerts (don't fire 10 alerts for same root cause)
- Auto-resolve when condition clears
- Suppress during deployments (max 30 min)
- Maintenance windows for planned work
- Quarterly review: prune alerts no one acts on
```

### 6.5 Alert Ownership

```
Every alert has:
- Owner team (e.g., AI Team owns ai-service alerts)
- Runbook link
- Escalation path
- Last reviewed date

Quarterly review:
- Each alert: still useful? Still tuned?
- Decommission alerts with no action history
```

---

## 7. Dashboards Catalog

### 7.1 Dashboard Hierarchy

```
Executive (5 min view):
- Overall system health
- Active users
- Cost
- Major SLO status

Operational (15 min view, per service):
- Request rate / error rate / latency (RED)
- Saturation (CPU, memory)
- Recent deployments
- Active alerts

Diagnostic (deep dive):
- Per-endpoint latency
- Database query analysis
- Trace exemplars
- Log streams
```

### 7.2 Executive Dashboard

```
Top-level KPIs:
- Active users (24h)
- Projects active (24h)
- Documents generated (24h)
- AI conversations (24h)
- Total cost (24h)

System health:
- Service availability (24h, per service)
- Critical alerts (current)
- p95 latency (per critical user journey)

Business:
- New signups (24h)
- Engineer signoffs (24h)
- Revenue (24h) [when pricing live]
```

### 7.3 Per-Service Dashboards

Each service has a standard dashboard:

```
Service Overview:
- Request rate (req/s)
- Error rate (%)
- Latency (p50, p95, p99)
- Active replicas
- Resource usage

Dependencies:
- DB query rate + latency
- Redis ops + hit rate
- Downstream service calls + latency

Errors:
- Errors by code (last 1h)
- Top 10 error spikes
- Sample error traces

Saturation:
- CPU usage
- Memory usage
- Network I/O
- Queue depth (if applicable)
```

### 7.4 User Journey Dashboards

```
"Brief Mode" journey:
- Conversations per hour
- TTFT (time to first token) p95
- Conversation success rate
- Avg tokens per conversation
- Cost per conversation
- Conversation completion rate

"Document Generation" journey:
- Generations per hour
- Queue wait time
- Generation duration (per doc type)
- Success rate (per doc type)
- File size distribution

"Engineer Signoff" journey:
- Signoffs per day
- Review duration (signoff_time - review_started_time)
- Revocation rate
- Issue resolution rate
```

### 7.5 Cost Dashboards

```
Cost breakdown:
- LLM API costs (by provider, by model)
- Storage costs (by bucket, by tier)
- DB costs (instances, storage, I/O)
- Compute costs (workers, services)
- Network costs (egress, CDN)

Per-user cost:
- Avg cost per active user
- Top 10 highest-cost users (anomaly detection)
- Cost trend (week-over-week)
```

---

## 8. SLI/SLO Definitions

### 8.1 SLI (Service Level Indicators)

Per critical user journey:

#### Brief Mode (AI conversation)

```
SLI: Brief Mode availability
   Numerator: successful brief mode conversations
   Denominator: total brief mode attempts
   Target: 99.0%

SLI: Brief Mode latency
   Measurement: time-to-first-token
   Target: 95% < 2 seconds
```

#### Document Generation

```
SLI: Generation success rate
   Numerator: documents generated successfully
   Denominator: generation attempts
   Target: 99.5%

SLI: Generation latency
   Per doc type (varies; see DOCUMENT_CATALOG §14)
   Floor plans p95: < 5 s
   SLD p95: < 3 s
```

#### Real-Time Sync

```
SLI: WS connection success
   Target: 99.5%

SLI: Edit propagation latency
   Target: p95 < 200 ms
```

#### API (HTTP)

```
SLI: HTTP API availability
   Numerator: 2xx + 3xx responses
   Denominator: all responses (excluding 4xx client errors)
   Target: 99.9%

SLI: HTTP API latency
   Target: p95 < 500 ms
```

### 8.2 SLO (Service Level Objectives)

```
Service               Availability    Latency p95
─────────────────────────────────────────────────
HTTP API              99.9%           < 500 ms
Brief Mode (AI)       99.0%           < 2 s (TTFT)
Document Generation   99.5%           per doc type
Real-Time Sync        99.5%           < 200 ms
```

### 8.3 Error Budget

```
SLO 99.9% = 0.1% error budget
   Per month: 0.1% × 30 days = ~43 minutes downtime allowed

If error budget exhausted:
- Pause non-critical feature work
- Focus on reliability
- Review post-mortems

If error budget healthy:
- Ship features faster
- Take more risk on deployments
```

### 8.4 SLO Reporting

```
Weekly:
- SLO status per service
- Error budget burned
- Top issues affecting SLO

Monthly:
- SLO trend over time
- Compare to targets
- Adjust targets if consistently over/under
```

---

## 9. On-Call Rotation

### 9.1 Rotation Structure

```
Tier 1: Primary on-call
- 1 week shifts
- 24/7 coverage
- Carries pager
- First responder for P1

Tier 2: Secondary on-call
- Same rotation as primary, offset by 1 week
- Backup if primary unreachable
- Reviewer for incident response

Tier 3: Engineering manager
- Escalation if P1 incident > 1 hour
- Major incident coordinator
```

### 9.2 Team Coverage

```
Backend team:        ai-service, calc, validation, doc-gen, bim
Realtime team:       ws-sync, presence
Infrastructure team: DB, Redis, K8s, networking
Security team:       auth, security incidents
```

### 9.3 On-Call Responsibilities

```
Primary:
- Respond to P1 within 5 minutes
- Triage P2 within 1 hour
- Run incident comms
- Document incident in real-time
- Coordinate post-mortem

Secondary:
- Standby if primary unreachable
- Handle parallel incidents

Engineering manager:
- Escalation for blocked P1
- Major incident commander
- Customer communication for big outages
```

### 9.4 On-Call Compensation

```
Per company policy. Recognize the burden.
```

### 9.5 Hand-off

```
Weekly hand-off meeting (Mondays):
- Incidents this week (full list)
- Pending issues to monitor
- Upcoming maintenance windows
- Knowledge transfer
```

---

## 10. Runbook Integration

### 10.1 Runbook Structure

Every alert links to a runbook:

```markdown
# Runbook: AI Service High Error Rate

## Severity: P2

## When this fires
ai_service error rate > 5% for 5 min

## Possible causes
1. LLM provider outage
2. Recent deploy broke something
3. Database slow
4. Auth service down

## Investigation steps
1. Check service dashboard: ai-service overview
2. Check recent deploys (last 1h)
3. Check LLM provider status page
4. Check trace exemplars for errors
5. Check db.query_duration

## Common fixes
- If recent deploy: rollback
- If LLM provider issue: enable backup provider
- If DB slow: check long-running queries

## When to escalate
- Error rate > 25%: escalate to engineering manager
- Customer-impacting > 30 min: trigger major incident

## Post-incident
- Add to weekly review
- Update runbook if new pattern found
```

### 10.2 Runbook Maintenance

```
Quarterly review per runbook:
- Still accurate?
- Steps still work?
- Common fixes still valid?
- Update last_reviewed date

After every P1: update relevant runbook with learnings.
```

### 10.3 Automated Diagnostics

Some runbooks include automation:

```bash
# /runbooks/scripts/diagnose_ai_service.sh
echo "=== Recent errors ==="
kubectl logs -l app=ai-service --tail=100 | grep ERROR

echo "=== Pod status ==="
kubectl get pods -l app=ai-service

echo "=== Recent deploys ==="
kubectl rollout history deployment/ai-service

echo "=== Dependency health ==="
curl -s https://status.{llm_provider}.com/api/status
```

---

## 11. Cost Monitoring

### 11.1 What to Track

```
LLM API costs:
- Per request
- Per user
- Per project
- Per tier (Brief/Detailed/Structured)
- Per model

Infrastructure costs:
- Compute (per service)
- Storage (per bucket, per tier)
- Database (per instance, I/O)
- Network (egress, CDN)
- Observability stack itself

Per-customer costs (when pricing live):
- Customer's actual cost
- Margin vs subscription tier
```

### 11.2 Cost Anomaly Detection

```
Alert if:
- Daily cost > 1.5× 7-day average
- Hourly LLM cost > $100
- Single user's daily cost > $50
- Storage growth > 100 GB/day

Use case: catch runaway loops, abusive users, leaky logging.
```

### 11.3 Cost Attribution

```
Tag every cost with:
- service:         which service caused it
- environment:     prod/staging/dev
- customer_tier:   free/pro/enterprise (if pricing live)
- feature:         brief_mode / doc_gen / etc.
```

Enables: "How much do we spend on Brief Mode for free tier?"

### 11.4 Cost Optimization Workflow

```
Monthly:
- Review top 10 cost line items
- Identify optimization opportunities
- Track savings from optimizations

Examples:
- Reduce LLM cost: optimize prompts, use cheaper model for repair
- Reduce storage: enforce lifecycle policies
- Reduce compute: right-size pods, spot instances
```

---

## 12. Privacy & PII in Telemetry

### 12.1 PII Boundaries

```
ALLOWED in telemetry (logs/metrics/traces):
✓ user_id (UUID)
✓ project_id (UUID)
✓ engineer_id (UUID)
✓ role (engineer/owner/contractor)
✓ tier (brief/detailed/structured)
✓ counts, durations, sizes

NOT ALLOWED in telemetry:
✗ Email addresses
✗ Names
✗ Phone numbers
✗ License numbers (use license_id reference)
✗ Project content (BIM details, conversation text)
✗ Addresses
✗ Payment info
```

### 12.2 Redaction at Source

```python
# Logger wrapper
def log_event(event, **fields):
    redacted_fields = redact_pii(fields)
    structured_logger.info(event, **redacted_fields)

def redact_pii(fields):
    redacted = {}
    for key, value in fields.items():
        if key in ('email', 'phone', 'name'):
            continue  # drop
        if isinstance(value, str):
            value = redact_string(value)
        redacted[key] = value
    return redacted

def redact_string(s):
    s = EMAIL_REGEX.sub('[EMAIL]', s)
    s = PHONE_REGEX.sub('[PHONE]', s)
    s = LICENSE_REGEX.sub('[LICENSE]', s)
    return s
```

### 12.3 Redaction at Collector

Defense-in-depth: log collector also redacts:

```yaml
# Vector / Fluent Bit config
filters:
  - type: redact
    patterns:
      - email
      - phone
      - thai_license
    replacement: "[REDACTED]"
```

### 12.4 Telemetry Data Residency

```
Same residency as application data:
- Thailand (primary)
- Singapore (backup, async replicated)

NOT sent to:
- SaaS observability providers outside region (unless DPA covers)
- Public cloud regions outside SEA
```

### 12.5 Audit of Audit

```
Regular review:
- Sample 100 random log lines per week
- Verify no PII leakage
- If found: fix code, retroactively redact
- Update redaction rules
```

---

## 13. Tools & Stack

### 13.1 Recommended Stack

[DECISION_PENDING — tech stack team decides]

```
Logs:
- Aggregator:   Loki / Elasticsearch / managed (Datadog Logs)
- Collector:    Vector / Fluent Bit
- Query:        Grafana / Kibana

Metrics:
- Storage:      Prometheus + Thanos / Datadog / Mimir
- Collector:    Prometheus / OpenTelemetry Collector
- Query:        Grafana

Traces:
- Storage:      Jaeger / Tempo / Honeycomb / Datadog
- Collector:    OpenTelemetry Collector
- Query:        Grafana / Jaeger UI / Honeycomb

Alerting:
- Rules:        Prometheus Alertmanager / Grafana Alerting
- Paging:       PagerDuty / Opsgenie
- Chat:         Slack

Dashboards:
- Grafana (primary)
```

### 13.2 OpenTelemetry First

Use OpenTelemetry SDKs everywhere:

```
✓ Vendor-agnostic
✓ Future-proof (switch providers without code changes)
✓ Standard semantic conventions
✓ Auto-instrumentation for popular libraries
```

### 13.3 Cost-Optimized Approach

For early stage (Phase 1):

```
- Self-hosted Prometheus + Grafana
- Self-hosted Loki for logs
- Self-hosted Tempo / Jaeger for traces
- PagerDuty (paid, but worth it)
- Slack alerts

Phase 2+: Consider managed (Datadog / New Relic) when team time > vendor cost.
```

---

## 14. Service-Specific Telemetry

### 14.1 AI Service

```
Metrics:
ai_service.requests.total
ai_service.requests.duration_ms             histogram
ai_service.time_to_first_token_ms           histogram
ai_service.tokens.input.total               counter
ai_service.tokens.output.total              counter
ai_service.cost_usd.total                   counter
ai_service.tier_used.total                  counter (label: tier)
ai_service.tool_calls.total                 counter (label: tool)
ai_service.tool_calls.duration_ms           histogram (label: tool)
ai_service.rag.retrievals.total             counter
ai_service.rag.cache_hit_rate               gauge
ai_service.validation.errors.total          counter (label: error_type)
ai_service.repair.success_rate              gauge
ai_service.conversations.active             gauge
ai_service.provider.calls.total             counter (label: provider, status)
ai_service.provider.duration_ms             histogram (label: provider)

Key Logs:
- conversation_started
- conversation_completed
- conversation_failed
- tool_call_executed
- provider_fallback_triggered
- prompt_version_used
- rate_limit_hit

Traces:
- ai_request (root)
  ├── auth_check
  ├── conversation_load
  ├── tier_detect
  ├── prompt_build
  ├── rag_retrieve
  ├── llm_call
  ├── tool_execute
  └── audit_write
```

### 14.2 Calculation Engine

```
Metrics:
calc.executions.total                       counter (label: formula_id, success)
calc.executions.duration_ms                 histogram (label: formula_id)
calc.cache.hits.total                       counter (label: layer)
calc.cache.misses.total                     counter
calc.formulas.loaded                        gauge
calc.errors.total                           counter (label: error_code)
calc.dependencies.depth                     histogram

Key Logs:
- formula_executed
- formula_failed
- formula_loaded
- cache_invalidated
- circular_dependency_detected

Traces:
- calculate (root)
  ├── load_formula
  ├── validate_inputs
  ├── cache_lookup
  ├── execute_dependencies (× recursive)
  ├── execute_expression
  ├── validate_output
  └── audit_write
```

### 14.3 Validation Engine

```
Metrics:
validation.runs.total                       counter (label: mode)
validation.runs.duration_ms                 histogram
validation.rules.executed                   counter
validation.issues.found                     counter (label: severity, discipline)
validation.cache.hit_rate                   gauge
validation.rules.failed                     counter (label: rule_id)

Key Logs:
- validation_started
- validation_completed
- rule_executed
- rule_timeout
- issue_created
- issue_resolved
```

### 14.4 Document Generator

```
Metrics:
doc_gen.jobs.queued                         gauge
doc_gen.jobs.processing                     gauge
doc_gen.jobs.completed.total                counter (label: doc_type)
doc_gen.jobs.failed.total                   counter (label: doc_type, error)
doc_gen.duration_ms                         histogram (label: doc_type)
doc_gen.file_size_bytes                     histogram (label: doc_type, format)
doc_gen.cache.hit_rate                      gauge
doc_gen.queue.wait_time_ms                  histogram

Key Logs:
- generation_queued
- generation_started
- generation_completed
- generation_failed
- template_loaded
- template_hot_reloaded

Traces:
- generate_document (root)
  ├── load_model
  ├── resolve_calculations
  ├── select_template
  ├── render
  │   ├── (pandoc / openpyxl / ezdxf / jinja steps)
  ├── embed_audit_tag
  ├── upload_to_s3
  └── update_db_record
```

### 14.5 Realtime Sync

```
Metrics:
ws.connections.active                       gauge (label: pod)
ws.connections.opened.total                 counter
ws.connections.closed.total                 counter (label: reason)
ws.messages.received.total                  counter (label: type)
ws.messages.sent.total                      counter (label: type)
ws.messages.per_second                      gauge
ws.broadcast.fanout                         histogram
ws.presence.users_per_project               histogram
ws.conflicts.detected.total                 counter
ws.reconnects.total                         counter

Key Logs:
- connection_opened
- connection_closed
- auth_failed
- rate_limit_violated
- conflict_detected
- presence_update
```

### 14.6 Storage

```
Metrics:
db.connections.active                       gauge
db.queries.duration_ms                      histogram (label: query_type)
db.queries.total                            counter (label: query_type, success)
db.replication.lag_ms                       gauge
db.disk.used_bytes                          gauge

redis.memory.used_bytes                     gauge
redis.commands.total                        counter (label: command)
redis.commands.duration_ms                  histogram

s3.uploads.total                            counter (label: bucket)
s3.uploads.duration_ms                      histogram
s3.downloads.total                          counter (label: bucket)
s3.errors.total                             counter (label: error)
```

---

## 15. Versioning

```
v1.0 (2026-05) Initial release
   - 3 pillars defined (logs, metrics, traces)
   - PII redaction strategy
   - Per-service telemetry schemas
   - SLO definitions
   - Alert taxonomy
   - On-call structure
   - Cost monitoring
   - OpenTelemetry first

Pending v1.1:
   - Provider-specific configurations (after stack chosen)
   - Synthetic monitoring
   - Real user monitoring (RUM) for frontend
   - Auto-remediation playbooks
   - ML-based anomaly detection
```

---

End of `SCAFFOLD_OBSERVABILITY_SPEC.md`. Read in conjunction with:
- All service specs (each emits per this doc)
- `SCAFFOLD_STORAGE_STRATEGY_SPEC.md` — where telemetry is stored
- `07_FAILURE_MODES.md` — failure handling that telemetry monitors
- Runbooks (separate doc set)
