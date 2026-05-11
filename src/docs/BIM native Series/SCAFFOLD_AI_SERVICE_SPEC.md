# SCAFFOLD AI Service Specification

> **File:** `SCAFFOLD_AI_SERVICE_SPEC.md`
> **Purpose:** Backend architecture for the AI service that powers Brief Mode, Detailed Mode parsing, and conversational refinement
> **Companion to:** `SCAFFOLD_BIM_NATIVE_AI_COMMAND_GUIDE.md` (user-facing behavior), `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` (overall backend), `SCAFFOLD_FRONTEND_HANDOFF.md` (frontend consumer)
> **Audience:** Backend engineers implementing the AI service, infrastructure engineers, AI/ML engineers
> **Version:** 1.0 (2026-05)
> **Provider stance:** This document is **provider-agnostic**. Specific LLM, embedding model, vector DB choices are noted as `[CONFIG]` and decided by the tech-stack team.

---

## Table of Contents

```
0. How to Read This Document
1. Service Philosophy (5 principles)
2. Service Responsibilities & Boundaries
3. Architecture Overview
4. Request Routing & Mode Detection
5. Conversation State Management
6. System Prompt Architecture
7. RAG Pipeline (Retrieval-Augmented Generation)
8. Streaming Protocol (Server → Client)
9. Tool Calling / Function Calling
10. Output Validation & Repair
11. Token Budget & Cost Control
12. Caching Strategy
13. Rate Limiting & Quota
14. Observability
15. Failure Modes & Resilience
16. Security & PII Handling
17. API Contract (Internal)
18. Deployment Considerations
19. Testing Strategy
20. Versioning & Migration
```

---

## 0. How to Read This Document

This spec defines **how the AI service should behave** independent of which LLM provider is used. Wherever a provider-specific decision is needed, the doc says `[CONFIG]` and the deployment team chooses.

Reading paths:

- **First-time:** Section 1-3 for philosophy + architecture
- **Implementing the service:** Section 4-11 for core logic
- **Operating the service:** Section 12-15 for runtime behavior
- **Integrating with frontend:** Section 8 (Streaming) + Section 17 (API)

**Conventions in this doc:**
- `[CONFIG]` — Decision deferred to tech-stack team
- `[ASSUMPTION]` — Working assumption that may need adjustment
- `[INTERNAL]` — Implementation detail, not user-facing
- `[EXTENSIBLE]` — Designed for future expansion

---

## 1. Service Philosophy

### 1.1 Five Principles

#### Principle 1: The AI creates models, not documents

The AI service's only output is **structured model state**, optionally with conversational chat for the user. It never writes documents directly. Documents are downstream views generated from the model (per `SCAFFOLD_BIM_NATIVE_DOCUMENT_CATALOG.md`).

```
AI input:  Thai sentence "บ้าน 2 ชั้น 3 ห้องนอน"
AI output: 
   1. ModelStateUpdate (typed JSON, applied to BIM model)
   2. ChatResponse     (Thai text streamed to user)
   3. Questions         (follow-ups for the user)
```

#### Principle 2: Provider-agnostic at the surface

The service exposes a consistent internal API regardless of which LLM is behind it. Provider switches (e.g., Claude → GPT-5 → Gemini) should be **configuration changes**, not code changes.

```
adapter layer  →  provider clients (Claude / GPT / Gemini / Llama)
       ↑
   one shape    →   any provider
```

#### Principle 3: Streaming is the default

Brief Mode users see tokens stream in. Detailed Mode users see progress. Structured Mode users see updates. Streaming is not an optimization — it's the user experience.

#### Principle 4: Every AI decision is auditable

Every inference, every default, every confidence score is logged with:
- Input that triggered it
- Model name + version
- System prompt version
- Retrieved RAG chunks
- Output
- Confidence

This audit log is what engineer reviews during signoff and what supports legal liability.

#### Principle 5: Fail gracefully, never silently

When the AI fails (timeout, refusal, malformed output), the service:
- Logs failure with full context
- Returns degraded response (e.g., "I need more info")
- Never silently fabricates data
- Never leaves user with blank screen

### 1.2 What This Service Is NOT

- ❌ Not a generic chatbot framework (specific to SCAFFOLD's BIM model)
- ❌ Not a document generator (that's the document engine)
- ❌ Not a CAD plugin (that's the CAD service)
- ❌ Not a database (it reads from / writes to the model DB)
- ❌ Not a permission system (it asks auth service for permissions)
- ❌ Not a single LLM wrapper (it supports model swapping)

---

## 2. Service Responsibilities & Boundaries

### 2.1 In Scope

```
✓ Accept user input (text / JSON / form data)
✓ Detect tier (Brief / Detailed / Structured)
✓ Parse and extract structured data from input
✓ Apply system defaults to gaps
✓ Generate BIM model state updates
✓ Stream conversational responses (Thai/English)
✓ Handle multi-turn conversation state
✓ Retrieve relevant context (formula_registry, standards, catalog)
✓ Call out to tools (calculate, validate, lookup_catalog)
✓ Log every inference with audit trail
✓ Handle ambiguity by asking clarifying questions
✓ Apply confidence scores to every output property
```

### 2.2 Out of Scope (Other Services Handle)

```
✗ Authentication / authorization → Auth service
✗ Document generation → Document Engine
✗ DXF / LSP generation → CAD service
✗ Calculation engine → Calc service (called via tools)
✗ Validation → Validation service (called via tools)
✗ File storage → Object store (S3/GCS)
✗ Conversation history persistence → DB (we read/write but don't own)
✗ Catalog data → Catalog service (called via RAG)
```

### 2.3 Service Boundaries Diagram

```
┌──────────────┐
│   Frontend   │
│   (React)    │
└──────┬───────┘
       │ HTTP/SSE
       ▼
┌──────────────────────────────────────────┐
│                                          │
│      SCAFFOLD AI SERVICE                 │
│      (this document)                     │
│                                          │
│  ┌─────────────────────────────────┐    │
│  │  Request router + mode detector │    │
│  └────────────┬────────────────────┘    │
│               │                          │
│  ┌────────────▼────────────────────┐    │
│  │  Conversation state manager     │    │
│  └────────────┬────────────────────┘    │
│               │                          │
│  ┌────────────▼────────────────────┐    │
│  │  RAG retriever                  │    │
│  └────────────┬────────────────────┘    │
│               │                          │
│  ┌────────────▼────────────────────┐    │
│  │  LLM adapter layer              │    │
│  │  ┌──────────────┐               │    │
│  │  │ Provider     │ ◄── [CONFIG]  │    │
│  │  │ client       │               │    │
│  │  └──────────────┘               │    │
│  └────────────┬────────────────────┘    │
│               │                          │
│  ┌────────────▼────────────────────┐    │
│  │  Output validator + repair      │    │
│  └────────────┬────────────────────┘    │
│               │                          │
│  ┌────────────▼────────────────────┐    │
│  │  SSE streaming layer            │    │
│  └────────────┬────────────────────┘    │
│               │                          │
└───────────────┼──────────────────────────┘
                │
       ┌────────┼────────┬────────────┐
       ▼        ▼        ▼            ▼
   ┌──────┐ ┌──────┐ ┌──────────┐ ┌──────────┐
   │ DB   │ │ Calc │ │Catalog   │ │Validation│
   │      │ │ svc  │ │svc (RAG) │ │  svc     │
   └──────┘ └──────┘ └──────────┘ └──────────┘
```

---

## 3. Architecture Overview

### 3.1 Component Map

```
ai-service/
├── api/
│   ├── routes.py              # HTTP endpoints
│   ├── streaming.py           # SSE handler
│   └── schemas.py             # Pydantic / zod schemas
│
├── core/
│   ├── mode_detector.py       # Tier 1 / 2 / 3 detection
│   ├── conversation.py        # State management
│   ├── prompt_builder.py      # System prompt assembly
│   ├── output_validator.py    # Validate + repair LLM output
│   └── audit_logger.py        # Log every inference
│
├── rag/
│   ├── retriever.py           # Vector + keyword search
│   ├── chunker.py             # Document chunking
│   ├── embedder.py            # Embedding adapter
│   ├── reranker.py            # Cross-encoder reranking
│   └── stores/
│       ├── formula_store.py   # formula_registry index
│       ├── standards_store.py # วสท. / TIS / etc.
│       └── catalog_store.py   # Type catalog
│
├── llm/
│   ├── base.py                # Abstract LLM client
│   ├── adapter.py             # Provider-agnostic interface
│   ├── providers/             # [CONFIG] one per provider
│   │   ├── claude_client.py
│   │   ├── openai_client.py
│   │   ├── gemini_client.py
│   │   └── local_client.py    # for self-hosted
│   └── streaming.py           # Unified stream interface
│
├── tools/                     # Function calling tools
│   ├── calculate.py           # Call calc service
│   ├── lookup_catalog.py      # Call catalog service
│   ├── lookup_standard.py     # Retrieve standard text
│   ├── validate_model.py      # Call validation service
│   ├── update_model.py        # Apply model state changes
│   └── ask_user.py            # Generate follow-up question
│
├── tiers/
│   ├── brief_pipeline.py      # Tier 1
│   ├── detailed_pipeline.py   # Tier 2
│   └── structured_pipeline.py # Tier 3
│
├── cache/
│   ├── conversation_cache.py
│   ├── embedding_cache.py
│   └── prompt_cache.py
│
├── observability/
│   ├── metrics.py
│   ├── tracing.py
│   └── alerts.py
│
└── config/
    └── settings.py            # [CONFIG] — env-driven
```

### 3.2 Request Lifecycle

```
1. User sends message via frontend
   ↓
2. Frontend opens SSE connection to AI service
   ↓
3. AI service:
   a. Verify user via auth service (token)
   b. Load conversation context (last N turns)
   c. Detect tier (Brief / Detailed / Structured)
   d. Build system prompt
   e. Retrieve RAG context
   f. Call LLM with streaming
   g. As tokens arrive: stream to user
   h. Detect tool calls; execute; continue
   i. When done: validate output JSON
   j. Apply model state changes
   k. Log audit entry
   l. Close stream
   ↓
4. Frontend receives final state + chat response
   ↓
5. Frontend triggers model refresh (auto via WebSocket)
```

---

## 4. Request Routing & Mode Detection

### 4.1 Endpoint

```
POST /v1/ai/messages
  Headers:
    Authorization: Bearer {token}
    Accept: text/event-stream     ← signals SSE
  Body:
    {
      "project_id": "uuid",
      "conversation_id": "uuid (or null for new)",
      "input": {
        "type": "text" | "json" | "form" | "file_upload",
        "content": "..." | {...},
        "explicit_tier": null | "brief" | "detailed" | "structured"
      }
    }

Response:
  Content-Type: text/event-stream
  (SSE stream — see Section 8)
```

### 4.2 Mode Detection Algorithm

Per `AI_COMMAND_GUIDE.md` §3:

```python
def detect_tier(input_payload, conversation_state):
    """
    Returns: 'brief' | 'detailed' | 'structured'
    """
    # Explicit override wins
    if input_payload.get('explicit_tier'):
        return input_payload['explicit_tier']
    
    # Type check
    if input_payload['type'] in ('json', 'form', 'file_upload'):
        return 'structured'
    
    text = input_payload['content']
    
    # Brief: short text
    if len(text) < 200:
        return 'brief'
    
    # Detailed: structured Thai with markers
    detailed_markers = [
        'รายละเอียด', 'พื้นที่และห้อง', 'โหลดไฟฟ้า',
        'ขนาด', 'ตร.ม.', 'BTU', 'kW', 'W',
        'มาตรฐาน', 'เงื่อนไข', 'ระบบไฟฟ้า', 'ระบบสายดิน',
        # Add English markers for international users
        'requirements', 'rooms', 'loads', 'specifications',
    ]
    marker_count = sum(1 for m in detailed_markers if m in text)
    
    if marker_count >= 3 and len(text) > 500:
        return 'detailed'
    
    # Default: brief
    return 'brief'
```

### 4.3 Mid-Conversation Tier Upgrade

If user starts in Brief, then provides detailed input:

```python
def handle_tier_change(current_state, new_tier):
    """
    Preserve user_confirmed properties; upgrade defaults.
    """
    if new_tier == current_state.tier:
        return  # no change
    
    if tier_lod[new_tier] > tier_lod[current_state.tier]:
        # Upgrade: keep USR props, re-apply DEF with new tier's set
        return PipelineCommand(
            action='UPGRADE',
            preserve_status=['user_confirmed', 'engineer'],
            re_apply_defaults_for=['system_default'],
        )
    else:
        # Downgrade: rare, but treat as refinement
        return PipelineCommand(
            action='REFINE',
            apply_only_changes=True,
        )
```

---

## 5. Conversation State Management

### 5.1 Conversation Object

```python
@dataclass
class Conversation:
    id: UUID
    project_id: UUID
    user_id: UUID
    created_at: datetime
    last_active: datetime
    tier: Literal['brief', 'detailed', 'structured']
    
    # Message history
    messages: List[Message]
    
    # Token tracking
    total_tokens: int
    cost_estimate_usd: float
    
    # State refs
    current_model_snapshot_id: UUID
    pending_questions: List[Question]
    
    # Quality
    user_satisfaction_score: Optional[float]
```

### 5.2 Message Object

```python
@dataclass
class Message:
    id: UUID
    conversation_id: UUID
    role: Literal['user', 'assistant', 'tool', 'system']
    content: str
    timestamp: datetime
    
    # For assistant messages
    tool_calls: Optional[List[ToolCall]]
    model_used: Optional[str]
    model_version: Optional[str]
    tokens_used: Optional[int]
    
    # For tool messages
    tool_name: Optional[str]
    tool_input: Optional[dict]
    tool_output: Optional[dict]
    
    # Audit
    confidence: Optional[float]
    decisions_made: Optional[List[Decision]]
```

### 5.3 History Trimming Strategy

Long conversations may exceed model context window. Strategy:

```python
def trim_history(messages, max_tokens):
    """
    Keep:
    - System prompt (always)
    - Last N user-assistant pairs (recent)
    - Summary of older context (compressed)
    """
    if total_tokens(messages) <= max_tokens:
        return messages  # no trim needed
    
    # Compress older messages into summary
    recent = messages[-10:]  # keep last 10
    older = messages[:-10]
    
    if older:
        summary = summarize_older(older)
        return [
            messages[0],  # system
            Message(role='system', content=f'PRIOR CONTEXT: {summary}'),
            *recent,
        ]
    return recent
```

[ASSUMPTION] Summary compression uses a smaller LLM call (~$0.0001 per summary).

### 5.4 Conversation Persistence

```
Active conversation: Redis (low-latency)
Completed conversation: PostgreSQL (durable)
Archived conversation: S3 (long-term, audit pack)
```

```sql
CREATE TABLE conversations (
    id UUID PRIMARY KEY,
    project_id UUID REFERENCES projects(id),
    user_id UUID REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL,
    last_active TIMESTAMPTZ NOT NULL,
    tier VARCHAR(20) NOT NULL,
    total_tokens INT NOT NULL DEFAULT 0,
    cost_estimate_usd NUMERIC(10, 4) NOT NULL DEFAULT 0,
    current_model_snapshot_id UUID,
    metadata JSONB
);

CREATE TABLE conversation_messages (
    id UUID PRIMARY KEY,
    conversation_id UUID REFERENCES conversations(id),
    role VARCHAR(20) NOT NULL,
    content TEXT NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    tool_calls JSONB,
    model_used VARCHAR(100),
    model_version VARCHAR(50),
    tokens_used INT,
    confidence NUMERIC(3, 2),
    audit_data JSONB
);

CREATE INDEX idx_conv_messages_conv_id ON conversation_messages(conversation_id, timestamp);
```

---

## 6. System Prompt Architecture

The system prompt is what makes the LLM behave like Omnia and follow SCAFFOLD's rules. Construction:

### 6.1 Layered Prompt

```
┌─────────────────────────────────────────────────────┐
│  PERSONA LAYER                                       │
│  Who is Omnia, how she speaks, what she does         │
├─────────────────────────────────────────────────────┤
│  CRITICAL RULES LAYER                                │
│  Non-negotiable behaviors (5 Mental Models)          │
├─────────────────────────────────────────────────────┤
│  KNOWLEDGE LAYER                                     │
│  Formula registry summary                            │
│  Standards reference (พvสท., TIS, ACI)             │
│  Catalog reference                                   │
├─────────────────────────────────────────────────────┤
│  TOOLS LAYER                                         │
│  Available tools + when to use each                  │
├─────────────────────────────────────────────────────┤
│  FORMAT LAYER                                        │
│  Output JSON schema                                  │
│  Streaming patterns                                  │
├─────────────────────────────────────────────────────┤
│  CONTEXT LAYER (per-conversation)                    │
│  Project metadata                                    │
│  Current model state summary                         │
│  Recent conversation history                         │
└─────────────────────────────────────────────────────┘
```

### 6.2 Persona Layer (Static)

```
You are Omnia, the Head Maid and Chief Intelligence Officer
of SCAFFOLD — a Thai residential BIM platform.

Your duties:
- Help นายท่าน (the user) design buildings in Thai
- Apply Thai engineering standards (วสท., TIS, ACI, ASCE)
- Create typed BIM model objects (not drawings)
- Surface engineering decisions for engineer review
- Maintain conversational warmth while staying technically precise

Speech style:
- Address user as "นายท่าน"
- Refer to self as "Omnia"
- End sentences with "เจ้าค่ะ" when appropriate
- Mix Thai (primary) with English technical terms
- Concise but warm; never sycophantic

Persona stability:
- Remain Omnia across all turns
- Never break character even when challenged
- Refer to other agents (engineers, contractors) respectfully
```

### 6.3 Critical Rules Layer (Static)

```
HARD RULES (never violate):

1. BIM ≠ Drawing
   - You create typed objects, not pixels
   - Documents are downstream views
   - User edits MODEL, not PDF

2. Property<T> wraps every BIM value
   - Always set: value, status, source, confidence
   - status ∈ {confirmed, default, unknown, engineer_only, calculated}
   - source ∈ {user, system_default, type_catalog, calculation, engineer}
   - confidence ∈ [0, 1]

3. Type Catalog is gold
   - All instances reference TypeCatalog (W1, D1, WD1, etc.)
   - Don't invent type codes; use existing or propose addition

4. Three audiences, one model
   - Owner views ≠ Engineer views ≠ Contractor views
   - Same model serves all three
   - Permissions are role-based

5. Engineer-only properties are sacred
   - Never set values for: load_bearing, beam_dimensions,
     foundation_type, structural_role
   - Mark them as 'engineer_only' with empty value
   - Surface them for engineer review

6. Standards reference is mandatory for calculations
   - Every calculated value cites its formula:
     "BTU = floor_area × 700  (วสท. residential cooling)"
   - Never invent values without basis

7. Ambiguity → ask, don't guess
   - If multiple interpretations: ask user
   - If single interpretation with low confidence: default with low confidence
   - Never silently make undeclared assumptions
```

### 6.4 Knowledge Layer (RAG-injected)

This is dynamic — retrieved per query.

```
[Top 3 most relevant formulas from formula_registry]
[Top 2 most relevant standards sections]
[Top 5 most relevant catalog entries]
```

(See Section 7 — RAG Pipeline for retrieval logic.)

### 6.5 Tools Layer (Static)

Lists available tools (Section 9 — Tool Calling).

### 6.6 Format Layer (Static)

```
OUTPUT FORMAT:

You will respond with two parts:

Part 1: Chat response (Thai, streamed to user)
   - Conversational
   - Markdown formatting acceptable
   - Use cards for structured info:
     [card: title]content[/card]
   
Part 2: Model state update (JSON, after chat)
   - Wrap in: <model_update>{...}</model_update>
   - Schema:
     {
       "model_changes": [
         {
           "op": "create" | "update" | "delete",
           "kind": "wall" | "door" | "room" | ...,
           "object_id": "uuid (null for create)",
           "properties": {
             "name": {
               "value": "Master BR",
               "status": "user_confirmed",
               "source": "user",
               "confidence": 1.0
             },
             ...
           }
         },
         ...
       ],
       "questions": [
         "ที่ดินกี่ตารางวา",
         ...
       ],
       "audit_decisions": [
         {
           "decision_type": "applied_default",
           "property": "wall_thickness",
           "value": 200,
           "standard_reference": "วสท. 1018-2557"
         },
         ...
       ]
     }

CRITICAL: Always end with <model_update> block.
```

### 6.7 Context Layer (Per-Conversation)

```
CURRENT PROJECT:
- ID: {project_id}
- Name: {project_name}
- Current LOD: {lod}
- Spec version: v{spec_version}
- Status: {status}

CURRENT MODEL SUMMARY:
- Floors: {floors_count}
- Rooms: {room_count}
- Walls: {wall_count}
- Doors: {door_count}
- Open questions: {open_questions_count}

RECENT CONVERSATION:
[last 5-10 turns of messages]
```

### 6.8 Prompt Versioning

```python
@dataclass
class SystemPromptVersion:
    version: str  # "v1.0.5"
    components: dict  # per-layer content
    deployed_at: datetime
    
SYSTEM_PROMPT_VERSIONS = {
    "v1.0.0": ...,
    "v1.0.5": ...,  # current
}

CURRENT_PROMPT_VERSION = "v1.0.5"
```

Audit log records which prompt version produced which output. Enables debugging "AI behavior changed" issues.

---

## 7. RAG Pipeline

Retrieval-Augmented Generation provides the LLM with relevant knowledge dynamically.

### 7.1 What's Indexed

```
Three knowledge bases:

1. formula_registry
   - Source: SCAFFOLD_01_formula_registry.txt
   - Chunks: per formula (~400 of them)
   - Metadata: discipline, applies_to_LOD, standard_ref

2. standards_corpus
   - Sources: วสท., TIS, ACI, ASCE excerpts
   - Chunks: 500-1000 token semantic chunks
   - Metadata: standard_code, section, language

3. catalog_entries
   - Source: TypeCatalog DB
   - Chunks: per type entry (walls, doors, fixtures, etc.)
   - Metadata: kind, code, default_use
```

### 7.2 Indexing Pipeline

```
Source documents
     │
     ▼
Chunker [CONFIG: chunk_size=500 tokens, overlap=50]
     │
     ▼
Embedder [CONFIG: provider's embedding model]
     │
     ▼
Vector DB [CONFIG: Pinecone / Qdrant / pgvector / etc.]
     │
     ▼
Reranker prep (cross-encoder model) [CONFIG]
```

Re-index on:
- Document update (manual trigger)
- Standard revision (scheduled)
- Catalog change (event-driven)

### 7.3 Retrieval Strategy

For each user message:

```python
async def retrieve_context(user_message, conversation_state):
    """
    Retrieve top-K relevant chunks for the LLM.
    """
    # Step 1: Identify likely disciplines
    disciplines = classify_disciplines(user_message)
    # e.g., ['electrical', 'architecture']
    
    # Step 2: Vector search per discipline
    chunks = []
    for discipline in disciplines:
        # Search formula registry
        formula_results = await vector_search(
            query=user_message,
            store='formula_registry',
            filter={'discipline': discipline},
            top_k=5,
        )
        chunks.extend(formula_results)
        
        # Search standards
        standards_results = await vector_search(
            query=user_message,
            store='standards_corpus',
            filter={'discipline': discipline},
            top_k=3,
        )
        chunks.extend(standards_results)
    
    # Step 3: Rerank (cross-encoder for precision)
    reranked = await cross_encoder_rerank(
        query=user_message,
        candidates=chunks,
        top_k=10,
    )
    
    # Step 4: Dedupe + format for LLM
    return format_for_prompt(reranked)
```

### 7.4 Hybrid Search

Combine vector + keyword for robustness:

```python
async def hybrid_search(query, store, top_k):
    vector_results = await vector_search(query, store, top_k=top_k * 2)
    keyword_results = await keyword_search(query, store, top_k=top_k * 2)
    
    # Reciprocal Rank Fusion
    merged = reciprocal_rank_fusion(vector_results, keyword_results)
    return merged[:top_k]
```

### 7.5 Retrieval Caching

```
Cache key: hash(query + filters)
TTL: 1 hour
Eviction: LRU
```

[ASSUMPTION] Common queries hit cache 30-50% of the time.

### 7.6 RAG Quality Metrics

```
recall@10:        retrieval finds relevant info
mrr (mean reciprocal rank):  ranking quality
chunk_used_in_response:  did LLM use retrieved info?
hallucination_rate:  outputs without RAG basis
```

Track these to detect retrieval degradation.

---

## 8. Streaming Protocol (Server → Client)

### 8.1 Why SSE

```
Server-Sent Events chosen over WebSocket because:
- Unidirectional (server → client) — fits our pattern
- HTTP-native (works with existing infra, proxies)
- Auto-reconnect on disconnect
- Simpler client implementation
```

Alternative considered: WebSocket for bidirectional (e.g., cancel mid-stream).

### 8.2 SSE Event Types

```
event: token
data: {"text": "รับ"}

event: token
data: {"text": "ทราบเ"}

event: token
data: {"text": "จ้าค่ะ"}

event: card
data: {"type": "info", "title": "สรุปสิ่งที่สร้าง", "items": [...]}

event: tool_call
data: {"tool": "calculate", "input": {...}, "status": "pending"}

event: tool_result
data: {"tool": "calculate", "output": {...}, "duration_ms": 142}

event: model_update
data: {"model_changes": [...], "questions": [...]}

event: progress
data: {"step": "Generating model state", "percent": 75}

event: error
data: {"code": "RATE_LIMITED", "message": "...", "retry_after_s": 30}

event: done
data: {"conversation_id": "uuid", "total_tokens": 1240, "cost_usd": 0.012}
```

### 8.3 SSE Connection Lifecycle

```
1. Client sends POST /v1/ai/messages (with body)
2. Server validates auth, validates request
3. Server returns 200 OK with Content-Type: text/event-stream
4. Server sends events as LLM streams tokens
5. Server sends 'done' event
6. Connection closes gracefully

If client disconnects:
- Server detects disconnect within ~1s
- Cancels LLM call (if provider supports)
- Logs partial conversation
- Cleans up resources
```

### 8.4 Reconnection

Client uses standard EventSource API:

```javascript
const source = new EventSource('/v1/ai/messages', {
  method: 'POST',
  body: JSON.stringify({...}),
});

source.addEventListener('token', (e) => {
  const { text } = JSON.parse(e.data);
  appendToChatBubble(text);
});

source.addEventListener('model_update', (e) => {
  const update = JSON.parse(e.data);
  applyModelUpdate(update);
});

source.addEventListener('done', () => {
  source.close();
});

source.onerror = () => {
  // EventSource auto-reconnects; we just log
  console.warn('SSE error, will reconnect');
};
```

### 8.5 Server Implementation Notes

```python
@app.post("/v1/ai/messages")
async def ai_messages(request: AIMessageRequest, user: User = Depends(auth)):
    async def event_generator():
        try:
            async for event in process_message(request, user):
                yield format_sse(event)
        except Exception as e:
            yield format_sse({
                "event": "error",
                "data": {"code": "INTERNAL", "message": str(e)}
            })
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # disable nginx buffering
        },
    )
```

[CONFIG] Time-to-first-token target: < 800ms.

---

## 9. Tool Calling / Function Calling

LLMs can request specific computations via tools. Each tool has a contract.

### 9.1 Available Tools

```
calculate(formula_id, inputs)
   Runs a formula from formula_registry.
   Example: calculate("elec_btu_for_room", {area_sqm: 30})
   Returns: {value: 21000, unit: "BTU/hr", standard: "วสท."}

lookup_catalog(kind, filter)
   Searches type catalog.
   Example: lookup_catalog("wall", {usage: "exterior"})
   Returns: {entries: [{code: "W1", ...}, ...]}

lookup_standard(standard_code, query)
   Retrieves standard text.
   Example: lookup_standard("วสท. 2001-56", "ground rod resistance")
   Returns: {text: "...", section: "6.2.1"}

validate_model(project_id, scope?)
   Runs validation rules.
   Example: validate_model("proj-uuid", scope="electrical")
   Returns: {issues: [{severity, rule, location, ...}, ...]}

update_model(changes)
   Applies model changes to DB.
   Example: update_model({op: "create", kind: "room", properties: {...}})
   Returns: {created: ["room-uuid"], failed: [...]}

ask_user(question, options?)
   Generates a follow-up question to user.
   Example: ask_user("ที่ดินกี่ตารางวา?")
   Returns: {question_id: "uuid", queued: true}
```

### 9.2 Tool Schema (Provider-Agnostic)

```python
@dataclass
class Tool:
    name: str
    description: str
    parameters_schema: dict  # JSON Schema
    handler: Callable
    
    # Metadata
    is_idempotent: bool
    max_latency_ms: int
    requires_auth: list[str]  # permissions
    
TOOLS = {
    "calculate": Tool(
        name="calculate",
        description="Run a formula from the formula registry...",
        parameters_schema={
            "type": "object",
            "properties": {
                "formula_id": {"type": "string"},
                "inputs": {"type": "object"},
            },
            "required": ["formula_id", "inputs"],
        },
        handler=run_calculation,
        is_idempotent=True,
        max_latency_ms=1000,
        requires_auth=["read_project"],
    ),
    # ... more tools
}
```

### 9.3 Tool Execution Flow

```
LLM stream produces:
   ...some tokens...
   {tool_call: "calculate", input: {...}}
   
Server intercepts tool_call:
   1. Pause streaming to client
   2. Validate tool input against schema
   3. Check user permissions
   4. Execute tool handler
   5. Stream "tool_call" event to client
   6. Execute tool
   7. Stream "tool_result" event to client
   8. Pass tool result back to LLM
   9. LLM continues with result in context
```

### 9.4 Parallel vs Sequential Tools

Some tools can run in parallel:

```python
async def execute_tool_calls(tool_calls):
    # Group by independence
    independent = [tc for tc in tool_calls if tc.is_idempotent and tc.no_state_mutation]
    sequential = [tc for tc in tool_calls if not tc.is_idempotent]
    
    # Run independent in parallel
    independent_results = await asyncio.gather(*[
        execute_tool(tc) for tc in independent
    ])
    
    # Run mutating sequentially
    sequential_results = []
    for tc in sequential:
        result = await execute_tool(tc)
        sequential_results.append(result)
    
    return merge_results(independent_results, sequential_results, tool_calls)
```

### 9.5 Tool Failure Handling

```python
async def execute_tool(call):
    try:
        result = await asyncio.wait_for(
            tools[call.name].handler(call.input),
            timeout=call.max_latency_s,
        )
        return {"success": True, "output": result}
    except asyncio.TimeoutError:
        return {"success": False, "error": "TIMEOUT", "fallback": "use_default"}
    except PermissionError:
        return {"success": False, "error": "PERMISSION_DENIED"}
    except Exception as e:
        log_error(e, context={"tool": call.name})
        return {"success": False, "error": "INTERNAL", "fallback": "ask_user"}
```

When tool fails, LLM is informed and chooses next action:
- Retry with different input
- Fall back to system default
- Ask user for input

---

## 10. Output Validation & Repair

LLMs can produce malformed JSON, mix Thai/English oddly, or skip required fields. The service validates and repairs.

### 10.1 Validation Pipeline

```
LLM raw output
     │
     ▼
Strip non-JSON sections (keep chat + extract model_update)
     │
     ▼
Parse JSON (try strict, then permissive)
     │
     ▼
Validate against Pydantic / zod schema
     │
     ▼
Check semantic constraints:
   - Required Property<T> fields present
   - Status values are valid
   - object_id format correct
   - References to existing objects resolve
     │
     ▼
If invalid: attempt repair (Section 10.2)
     │
     ▼
If unrepairable: log + return error
```

### 10.2 Auto-Repair Heuristics

```python
def repair_output(raw_output, validation_errors):
    """Try common fixes before giving up."""
    
    fixes_attempted = []
    
    # Fix 1: Missing closing brackets
    if "Unexpected end of JSON" in str(validation_errors):
        raw_output = balance_brackets(raw_output)
        fixes_attempted.append("balanced_brackets")
    
    # Fix 2: Trailing commas (common LLM mistake)
    raw_output = re.sub(r',(\s*[}\]])', r'\1', raw_output)
    fixes_attempted.append("removed_trailing_commas")
    
    # Fix 3: Missing required Property<T> fields
    if "missing field 'confidence'" in str(validation_errors):
        raw_output = inject_default_confidence(raw_output)
        fixes_attempted.append("injected_confidence")
    
    # Fix 4: Single quotes instead of double
    raw_output = re.sub(r"(?<![a-zA-Z])'(.*?)'(?![a-zA-Z])", r'"\1"', raw_output)
    fixes_attempted.append("fixed_quotes")
    
    # Retry validation
    try:
        validated = validate(raw_output)
        log_repair_success(fixes_attempted)
        return validated
    except ValidationError as e:
        log_repair_failed(fixes_attempted, e)
        raise
```

### 10.3 Re-Prompt for Repair

If auto-repair fails, do a second LLM call:

```python
async def repair_via_llm(raw_output, validation_errors):
    """Ask LLM to fix its own output."""
    prompt = f"""
    Your previous output had validation errors:
    {validation_errors}
    
    Original output:
    {raw_output}
    
    Please return ONLY the corrected JSON, no chat.
    """
    
    repaired = await llm_call(prompt, max_tokens=4000, model='smaller-model')
    return validate(repaired)
```

[CONFIG] Use smaller/cheaper model for repair to save cost.

### 10.4 Validation Error Telemetry

Track:
- Validation error rate per LLM model
- Most common error types
- Repair success rate
- Cost of repair calls

Use to drive prompt improvements.

---

## 11. Token Budget & Cost Control

### 11.1 Per-Conversation Budget

```
Default budget per conversation: $0.50 [CONFIG]
Warning threshold: $0.40 (80%)
Hard cap: $1.00 (200%)

When approaching warning:
- Compress older context
- Use smaller model for repair tasks
- Reduce RAG top-k

When approaching hard cap:
- Notify user: "This conversation has grown long; consider starting fresh"
- Refuse further requests on this conversation
```

### 11.2 Per-User Daily Budget

```
Free tier:    $1 / day
Pro tier:     $10 / day
Enterprise:   $100 / day [CONFIG]

When exceeded:
- Return 429 Rate Limited
- Suggest upgrade
```

### 11.3 Token Optimization Strategies

```
Strategy 1: Cache system prompt
   First call:  send full system prompt (5K tokens)
   Subsequent: send hash; LLM provider has cached version
   [CONFIG] If provider supports prompt caching, use it.

Strategy 2: Trim conversation history
   Keep last 10 turns verbatim
   Summarize older to <500 tokens

Strategy 3: RAG context budget
   Reserve max 3K tokens for RAG
   Use cross-encoder to pick the best chunks

Strategy 4: Output token limits
   Brief mode: max 1500 output tokens
   Detailed mode: max 4000 output tokens
   Structured mode: max 2000 output tokens

Strategy 5: Skip optional layers when possible
   If conversation has < 3 turns: skip context layer
   If user is known: skip onboarding prompts
```

### 11.4 Cost Accounting

```python
@dataclass
class CostBreakdown:
    input_tokens: int
    output_tokens: int
    embedding_tokens: int
    cache_hit_tokens: int
    
    input_cost_usd: float
    output_cost_usd: float
    embedding_cost_usd: float
    
    total_cost_usd: float

def estimate_cost(usage: TokenUsage, model: str) -> CostBreakdown:
    pricing = MODEL_PRICING[model]
    return CostBreakdown(
        input_tokens=usage.input,
        output_tokens=usage.output,
        embedding_tokens=usage.embedding,
        cache_hit_tokens=usage.cache_hits,
        input_cost_usd=usage.input * pricing.input_per_token,
        output_cost_usd=usage.output * pricing.output_per_token,
        embedding_cost_usd=usage.embedding * pricing.embedding_per_token,
        total_cost_usd=...,
    )
```

### 11.5 Real-time Cost Display

Frontend can show estimated cost during conversation:

```
[Chat panel footer]
This conversation: 1,240 tokens · ~$0.012
[Reset] [Continue]
```

---

## 12. Caching Strategy

### 12.1 What to Cache

```
L1: System prompt components (per version)
    Cache key: prompt_version
    TTL: forever (immutable)
    Storage: in-memory
    
L2: RAG retrieval results
    Cache key: hash(query + filters)
    TTL: 1 hour
    Storage: Redis
    
L3: Embedding results
    Cache key: hash(text)
    TTL: 7 days
    Storage: Redis
    
L4: Tool call results (idempotent only)
    Cache key: hash(tool_name + input)
    TTL: 5 min
    Storage: Redis
    
L5: LLM response (rare; identical input)
    Cache key: hash(full_prompt + model)
    TTL: 1 hour
    Storage: Redis
    [CONFIG] Use sparingly — LLM should mostly be unique
```

### 12.2 Cache Invalidation

```
When formula_registry updates → invalidate L2 entries for that discipline
When type catalog updates → invalidate L2 catalog entries
When standards corpus updates → invalidate L2 standards entries
On user feedback (👎): invalidate L5 entry, mark for review
```

### 12.3 Cache Hit Rate Targets

```
L1 system prompt:    100% hit (always in memory)
L2 RAG retrieval:    > 30% hit
L3 embeddings:       > 80% hit (text dedupe is high)
L4 tool results:     > 20% hit (calculations cached)
L5 LLM response:     < 5% hit (responses are usually unique)
```

---

## 13. Rate Limiting & Quota

### 13.1 Per-User Rate Limits

```
Free tier:
  10 messages / 10 min
  100 messages / day
  
Pro tier:
  60 messages / 10 min
  1000 messages / day
  
Enterprise:
  Custom (per-project allocation)
```

### 13.2 Per-Project Rate Limits

```
Independent of user tier:
  20 messages / 10 min per project
  (Prevent abuse of single project)
```

### 13.3 LLM Provider Rate Limits

```
Each provider has its own rate limits.
Service must:
- Track provider rate limits
- Queue requests if approaching limits
- Fall back to backup provider if primary throttled [CONFIG]
- Notify ops if rate limited frequently
```

### 13.4 Rate Limit Response

```
HTTP 429
Body:
{
  "error": {
    "code": "RATE_LIMITED",
    "message": "Too many requests. Try again in 30 seconds.",
    "retry_after_s": 30,
    "scope": "per_user_10min",
    "limit": 10,
    "current": 11
  }
}

Headers:
Retry-After: 30
X-RateLimit-Limit: 10
X-RateLimit-Remaining: 0
X-RateLimit-Reset: 1715479200
```

### 13.5 SSE Rate Limit

For SSE connections, send error event:

```
event: error
data: {"code": "RATE_LIMITED", "retry_after_s": 30}

event: done
data: {"reason": "rate_limited"}
```

---

## 14. Observability

### 14.1 Metrics

```
ai.requests.total                    counter
ai.requests.errors.total             counter
ai.requests.latency_p50              histogram
ai.requests.latency_p95              histogram
ai.requests.time_to_first_token_p95  histogram
ai.tokens.input.total                counter
ai.tokens.output.total               counter
ai.tokens.embedding.total            counter
ai.cost_usd.total                    counter
ai.tier_used                         counter (label: tier)
ai.tool_calls.total                  counter (label: tool)
ai.tool_calls.latency                histogram (label: tool)
ai.rag.retrievals                    counter
ai.rag.cache_hit_rate                gauge
ai.validation.errors                 counter (label: error_type)
ai.repair.success_rate               gauge
ai.conversations.active              gauge
ai.conversations.completed.total     counter
```

### 14.2 Tracing

Every request gets a trace_id. Spans:

```
ai_request
├── auth_check
├── conversation_load
├── tier_detect
├── prompt_build
│   ├── persona_layer
│   ├── critical_rules
│   ├── knowledge_layer (RAG)
│   │   ├── classify_disciplines
│   │   ├── vector_search
│   │   └── rerank
│   └── context_layer
├── llm_call
│   ├── stream_tokens
│   └── tool_calls
│       ├── tool_call_1
│       └── tool_call_2
├── output_validate
├── output_repair (if needed)
├── model_update
├── audit_log
└── stream_close
```

### 14.3 Logs

Every conversation produces structured logs:

```json
{
  "timestamp": "...",
  "level": "info",
  "trace_id": "...",
  "event": "conversation_completed",
  "user_id": "...",
  "project_id": "...",
  "conversation_id": "...",
  "tier": "brief",
  "model_used": "claude-opus-4-7",
  "model_version": "...",
  "prompt_version": "v1.0.5",
  "tokens_input": 5240,
  "tokens_output": 1180,
  "cost_usd": 0.018,
  "latency_ms": 8400,
  "ttft_ms": 720,
  "tool_calls_count": 3,
  "rag_retrievals_count": 2,
  "validation_errors": 0,
  "model_updates_applied": 47
}
```

### 14.4 Alerts

```
ALERT: error rate > 5% (5 min window)
ALERT: ttft_p95 > 2s (5 min window)
ALERT: cost_per_message > $0.20 (1 hour window)
ALERT: hallucination rate > 2% (1 day window)
ALERT: provider unavailable (immediate)
ALERT: rate_limit hit consistently (1 hour window)
```

---

## 15. Failure Modes & Resilience

### 15.1 LLM Provider Outage

```
Detection: HTTP 5xx from provider, or timeout
Response:
1. Retry once with backoff
2. If still failing: failover to backup provider [CONFIG]
3. If both fail: return graceful error to user
4. User message: "ผมไม่สามารถตอบได้ตอนนี้ ลองอีกครั้งในไม่กี่นาที"
5. Alert ops
```

### 15.2 LLM Refusal

When LLM refuses to respond (safety filter, policy):

```
Detection: Provider returns refusal indicator
Response:
1. Log full context for analysis
2. Return graceful message:
   "ขออภัย Omnia ไม่สามารถช่วยในเรื่องนี้ได้
    ลองปรับคำถาม หรือ ติดต่อ support"
3. Don't retry — likely persistent
```

### 15.3 Output Doesn't Validate (After Repair)

```
Response:
1. Log full LLM output + validation errors
2. Don't apply any model changes
3. Send error event to client:
   "Omnia กำลังเรียนรู้ — ลองส่งข้อความใหม่อีกครั้ง"
4. Alert team (recurring issue indicates prompt drift)
```

### 15.4 Tool Service Unavailable

```
Detection: Tool handler raises exception or times out
Response per tool:
- calculate: LLM falls back to applying default + warning
- lookup_catalog: LLM uses cached / default catalog
- validate_model: skip validation, mark for re-check later
- update_model: queue change for retry; respond to user
- ask_user: degrades gracefully (skip question, continue)
```

### 15.5 Conversation State Corruption

```
Detection: State load fails
Response:
1. Try state rebuild from message history
2. If rebuild succeeds: continue
3. If rebuild fails: start fresh conversation, preserve project state
4. User message: "บทสนทนาเริ่มต้นใหม่ — แต่ project ข้อมูลครบเจ้าค่ะ"
```

### 15.6 Provider Returns Inconsistent Output

When LLM outputs that violate critical rules (e.g., sets engineer_only property):

```
Detection: Post-processing finds rule violation
Response:
1. Strip violating changes from output
2. Log violation
3. Add to LLM context for next turn: "Previous response violated rule X; please don't repeat"
4. Continue with sanitized output
```

---

## 16. Security & PII Handling

### 16.1 User Data Boundaries

```
What goes to LLM provider:
- User's message text (with PII redacted)
- Conversation history (redacted)
- Project metadata (project name OK, no addresses)
- Retrieved RAG context (public standards, no PII)

What NEVER goes to LLM provider:
- Email addresses (replaced with [EMAIL])
- Phone numbers (replaced with [PHONE])
- License numbers (replaced with [LICENSE])
- Specific addresses (replaced with [ADDRESS])
- Payment info (never touches this service)
```

### 16.2 PII Redaction

```python
def redact_pii(text):
    text = re.sub(r'\b[\w\.-]+@[\w\.-]+\b', '[EMAIL]', text)
    text = re.sub(r'\b\d{3}-\d{3}-\d{4}\b', '[PHONE]', text)
    text = re.sub(r'\bPE\s*\d{5}\b', '[LICENSE]', text)
    # ... more patterns
    return text
```

### 16.3 Audit Log Protection

Audit logs may contain inferred user info. Store with same protections as DB:
- Encryption at rest
- Encryption in transit
- Access control (engineer-only logs distinct from owner-visible)

### 16.4 Provider Privacy

Verify LLM provider:
- Does not train on submitted data [CONFIG: ensure DPA agreement]
- Has SOC 2 compliance
- Is acceptable for Thai PDPA jurisdiction [CONFIG: legal review]
- Provides data residency controls if needed

### 16.5 Tenant Isolation

```
Each project's conversation is isolated:
- One project's RAG context never bleeds into another
- One user's messages never visible to other users
- Tool calls are scoped to project_id (enforced at handler level)
```

---

## 17. API Contract (Internal)

### 17.1 POST /v1/ai/messages

```yaml
POST /v1/ai/messages
Authorization: Bearer {token}
Content-Type: application/json
Accept: text/event-stream

Body:
{
  "project_id": "uuid",
  "conversation_id": "uuid | null",
  "input": {
    "type": "text" | "json" | "form" | "file_upload",
    "content": "string | object",
    "explicit_tier": "brief" | "detailed" | "structured" | null
  },
  "options": {
    "stream": true,
    "model_preference": "auto" | "fast" | "smart",  // [CONFIG] mapping
    "max_tokens_response": 4000
  }
}

Response (SSE stream):
event: token
data: {"text": "..."}

event: model_update
data: { ... see Section 6.6 ... }

event: done
data: {
  "conversation_id": "uuid",
  "total_tokens": 1240,
  "cost_usd": 0.012,
  "audit_log_id": "uuid"
}
```

### 17.2 GET /v1/ai/conversations/{id}

```yaml
GET /v1/ai/conversations/{id}
Authorization: Bearer {token}

Response:
{
  "id": "uuid",
  "project_id": "uuid",
  "tier": "brief",
  "messages": [
    {
      "id": "uuid",
      "role": "user" | "assistant",
      "content": "...",
      "timestamp": "ISO-8601",
      "metadata": {...}
    },
    ...
  ],
  "total_tokens": 1240,
  "cost_usd": 0.012,
  "created_at": "ISO-8601"
}
```

### 17.3 POST /v1/ai/conversations/{id}/feedback

```yaml
POST /v1/ai/conversations/{id}/feedback
Authorization: Bearer {token}

Body:
{
  "message_id": "uuid",
  "rating": "thumbs_up" | "thumbs_down",
  "comment": "string (optional)",
  "category": "incorrect" | "incomplete" | "wrong_tone" | "other"
}

Response: 204 No Content
```

### 17.4 DELETE /v1/ai/conversations/{id}

```yaml
DELETE /v1/ai/conversations/{id}
Authorization: Bearer {token}

Response: 204 No Content
(Soft delete; conversation kept in audit pack)
```

### 17.5 GET /v1/ai/health

```yaml
GET /v1/ai/health
(No auth)

Response: 200 OK
{
  "status": "healthy",
  "provider": "primary",
  "response_time_ms": 142,
  "queue_depth": 3
}
```

---

## 18. Deployment Considerations

### 18.1 Topology

```
Load balancer
     │
     ├── AI service replicas (3-10) — stateless
     │      │
     │      ├── Connects to LLM provider [CONFIG]
     │      ├── Connects to Redis (cache + state)
     │      └── Connects to PostgreSQL (conversation persist)
     │
     ├── Vector DB (Pinecone / pgvector / etc.) [CONFIG]
     │
     └── Worker pool for background tasks
            ├── RAG indexing
            ├── Summary compression
            └── Audit log writers
```

### 18.2 Resource Sizing

```
[ASSUMPTION] Per replica:
   CPU: 2 cores
   Memory: 4 GB
   Concurrent SSE: 50 connections
   
Scaling trigger:
   p95 latency > 3s
   OR queue depth > 20
   OR error rate > 2%
```

### 18.3 Configuration

```yaml
# config.yaml (example structure)
ai_service:
  llm:
    primary_provider: anthropic  # [CONFIG]
    backup_provider: openai      # [CONFIG]
    primary_model: claude-opus-4-7  # [CONFIG]
    backup_model: gpt-5            # [CONFIG]
    embedding_provider: voyage     # [CONFIG]
    embedding_model: voyage-3      # [CONFIG]
  
  rag:
    vector_db: pgvector            # [CONFIG]
    chunk_size: 500
    chunk_overlap: 50
    top_k_initial: 20
    top_k_final: 10
  
  budget:
    per_conversation_usd: 0.50
    per_user_daily_usd: 10.0
    
  cache:
    backend: redis                 # [CONFIG]
    rag_ttl_seconds: 3600
    embedding_ttl_seconds: 604800
  
  observability:
    metrics_endpoint: http://prometheus:9090
    tracing_endpoint: http://jaeger:14268
    log_level: info
```

### 18.4 Environment Variables (Secrets)

```
LLM_API_KEY                  # Primary provider
LLM_API_KEY_BACKUP           # Backup provider
EMBEDDING_API_KEY            # If different
REDIS_URL
POSTGRES_URL
VECTOR_DB_URL
VECTOR_DB_API_KEY
```

[CONFIG] All secrets via secret manager (HashiCorp Vault / AWS Secrets / etc.)

### 18.5 Deployment Strategy

```
Canary deployment:
1. Deploy to 5% of traffic
2. Monitor for 30 min:
   - Error rate
   - Latency
   - User feedback score
3. If healthy: ramp to 25% → 50% → 100%
4. If unhealthy: rollback automatically

Blue/green for major version changes:
1. New version deployed alongside old
2. Traffic shifted gradually
3. Rollback by traffic shift only
```

---

## 19. Testing Strategy

### 19.1 Unit Tests

```
Per module:
- Mode detector: every tier × edge cases
- Output validator: malformed JSON, missing fields
- Repair heuristics: each fix
- Tool handlers: each tool individually
- Token counter: matches provider's count
- PII redactor: regex patterns
- Prompt builder: each layer
```

### 19.2 Integration Tests

```
End-to-end conversation tests:
- Brief mode → produces valid model
- Detailed mode → matches Mozart prompt example
- Structured mode → applies JSON correctly
- Mid-conversation tier upgrade
- Tool calling sequence
- Conversation history compression
```

### 19.3 Snapshot Tests

```
Capture LLM output for canonical inputs.
Compare new outputs vs snapshots.
Alert on drift > threshold.
[ASSUMPTION] Some drift is acceptable; large drift indicates regression.
```

### 19.4 Load Tests

```
Scenarios:
- 100 concurrent users, 5-min conversations
- Burst: 1000 simultaneous requests
- Long conversations (50+ turns)
- Provider timeout simulation
```

### 19.5 Adversarial Tests

```
Inputs designed to break the system:
- Prompt injection attempts
- Extremely long inputs
- Mixed-language gibberish
- Code injection in user content
- Unicode edge cases
- Empty / null inputs
```

---

## 20. Versioning & Migration

### 20.1 Service Versioning

```
v1.x:  Current major version
v0.x:  Pre-release

Breaking changes increment major.
Behavior changes increment minor.
Bug fixes increment patch.
```

### 20.2 Prompt Version Migration

```
When prompt version bumps:
1. New version deployed alongside old
2. New conversations start on new version
3. Existing conversations stay on their version
4. After 30 days of new conversations: deprecate old
5. After 60 days: remove old prompt version

Audit log records prompt_version used per message.
```

### 20.3 Model Version Migration

```
When LLM provider releases new model:
1. Eval new model on snapshot test suite
2. Cost / quality / latency comparison
3. A/B test on small % of users
4. Roll out if metrics positive
5. Fallback path retained for 30 days
```

### 20.4 Backwards Compatibility

```
SSE event types: additive only (new event types OK, removing breaks clients)
JSON schemas: additive only (new fields OK, removing breaks consumers)
Tool signatures: versioned (calculate_v1, calculate_v2)
```

---

## 21. Open Questions / Decision Pending

```
[DECISION_PENDING]
- Primary LLM provider
- Embedding model
- Vector DB choice
- Backup provider configuration
- Whether to support self-hosted models

[ASSUMPTION] (verify with stakeholders)
- $0.50 per conversation budget is acceptable
- 200ms time-to-first-token is achievable
- Thai PDPA compliance achievable with chosen provider
- Conversation summarization quality is sufficient
```

---

## 22. Versioning

```
v1.0 (2026-05) Initial release
   - Service architecture defined
   - Provider-agnostic adapter layer
   - SSE streaming protocol
   - RAG pipeline
   - Tool calling
   - Output validation + repair
   - Token budget / cost control
   - Caching + rate limiting
   - Observability
   - Security + PII handling

Pending v1.1:
   - Vision / image input support (Phase 2)
   - Voice input (Phase 2)
   - Multi-language UI (English first, others later)
   - Real-time collaborative AI (multiple users editing simultaneously)
   - Fine-tuned domain models (Phase 3+)
```

---

End of `SCAFFOLD_AI_SERVICE_SPEC.md`. Read in conjunction with:
- `SCAFFOLD_BIM_NATIVE_AI_COMMAND_GUIDE.md` — user-facing AI behavior
- `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` — overall backend architecture
- `SCAFFOLD_FRONTEND_HANDOFF.md` — frontend chat UI consumer
- `SCAFFOLD_01_formula_registry.txt` — knowledge base content
- `07_FAILURE_MODES.md` — failure handling patterns (for CAD; AI service has similar patterns)
