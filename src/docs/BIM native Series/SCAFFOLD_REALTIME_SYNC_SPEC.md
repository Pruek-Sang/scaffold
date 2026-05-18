# SCAFFOLD Realtime Sync Specification

> **File:** `SCAFFOLD_REALTIME_SYNC_SPEC.md`
> **Purpose:** Backend architecture for WebSocket-based real-time collaboration, presence, and event broadcasting
> **Companion to:** `SCAFFOLD_FRONTEND_HANDOFF.md` (frontend consumer) + `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` (overall backend) + `SCAFFOLD_STORAGE_STRATEGY_SPEC.md` (Redis pub/sub)
> **Audience:** Backend engineers implementing WebSocket server + frontend developers
> **Version:** 1.0 (2026-05)

---

## Table of Contents

```
0. How to Read
1. Sync Philosophy (5 principles)
2. Responsibilities & Boundaries
3. Architecture Overview
4. Connection Lifecycle
5. Message Protocol
6. Presence System
7. Event Broadcasting
8. Conflict Resolution
9. Optimistic Updates
10. Scaling Strategy
11. Reconnection & State Recovery
12. Security & Authorization
13. Failure Modes & Recovery
14. Performance Targets
15. API Contract
16. Testing Strategy
17. Versioning
```

---

## 0. How to Read

This document defines **how real-time updates flow** between server and clients. Key concepts:

```
- WebSocket: bidirectional connection per user per project
- Presence: who's currently viewing/editing
- Events: object updates, comments, document generation
- Conflict resolution: when 2 users edit same thing
```

Reading paths:
- Frontend developer: Sections 4-7, 11
- Backend developer: Sections 3, 8, 10
- Operations: Sections 10, 13, 14

---

## 1. Sync Philosophy

### 1.1 Five Principles

#### Principle 1: Server is authoritative

```
Client edits → server validates → server broadcasts
                    ↑
                Source of truth

Client never broadcasts to other clients directly.
Server is the single arbiter of state.
```

#### Principle 2: Optimistic UI, pessimistic conflict

```
Optimistic: Client applies edit immediately, sends to server
Pessimistic: Server detects conflict, rejects, client rolls back

Best UX (fast feedback) + correctness (server arbitrates).
```

#### Principle 3: Last-write-wins for properties; CRDT for unbounded data

```
Property edits (wall.thickness): LWW with timestamp
Comments / annotations: CRDT (commutative; all preserved)
Geometry: LWW (one author per move)
Cursor positions: ephemeral (not persisted)
```

#### Principle 4: Presence is ephemeral, never persisted

```
"User X is viewing Project Y" — Redis only, expires when WS disconnects
Never persisted to DB.
Never in audit log (privacy).
```

#### Principle 5: Sync layer is stateless beyond connections

```
Each WS connection has minimal state:
- user_id
- project_id
- subscriptions

Server-side state (presence, locks) → Redis
Persistent state (model, audit) → PostgreSQL

If WS server crashes: clients reconnect, state restored.
```

### 1.2 What This Service Is NOT

- ❌ Not a database (reads from / writes to BIM service)
- ❌ Not a CRDT engine (uses CRDT only for specific data classes)
- ❌ Not a message queue (uses Redis pub/sub, not persistent)
- ❌ Not an OT (Operational Transform) implementation
- ❌ Not a video/audio sync layer

---

## 2. Responsibilities & Boundaries

### 2.1 In Scope

```
✓ Accept WebSocket connections
✓ Authenticate connections
✓ Maintain presence (who's online per project)
✓ Broadcast object updates across clients
✓ Broadcast cursor positions
✓ Broadcast comments + annotations
✓ Broadcast document generation events
✓ Broadcast validation events
✓ Detect conflicting edits
✓ Coordinate optimistic update reconciliation
✓ Handle reconnection state recovery
✓ Apply object-level locking (advisory)
✓ Track per-connection rate limits
```

### 2.2 Out of Scope

```
✗ Persistent model storage → BIM service
✗ Permission checks (asks Auth service)
✗ Object validation → Validation engine
✗ Calculations → Calc engine
✗ User profiles → Auth service
✗ HTTP API endpoints → API gateway
```

### 2.3 Topology

```
┌──────────┐   ┌──────────┐   ┌──────────┐
│ Client 1 │   │ Client 2 │   │ Client 3 │
└────┬─────┘   └────┬─────┘   └────┬─────┘
     │              │              │
     │  WebSocket (wss://)         │
     ▼              ▼              ▼
┌──────────────────────────────────────────┐
│        Load Balancer (sticky)            │
└────┬──────────────────┬──────────────────┘
     │                  │
     ▼                  ▼
┌──────────┐      ┌──────────┐
│ WS Pod 1 │      │ WS Pod 2 │  (multiple replicas)
└────┬─────┘      └────┬─────┘
     │                 │
     └────┬────────────┘
          │
          ▼
┌──────────────────────────────────────────┐
│      Redis Pub/Sub + Presence            │
│   Channel: project:{id}:events           │
│   Channel: project:{id}:cursors          │
│   Hash: presence:project:{id}            │
└────┬─────────────────────────────────────┘
     │
     ▼
┌──────────────────────────────────────────┐
│   BIM Service (writes broadcast events)  │
│   AI Service (writes streaming events)   │
│   Doc Generator (writes status events)   │
│   Validation (writes issue events)       │
└──────────────────────────────────────────┘
```

---

## 3. Architecture Overview

### 3.1 Module Structure

```
realtime_sync/
├── server/
│   ├── ws_server.py            # WebSocket server (Starlette/FastAPI)
│   ├── connection.py           # Per-connection handler
│   ├── auth.py                 # Token validation
│   └── routing.py              # Message router
│
├── presence/
│   ├── tracker.py              # Presence in Redis
│   ├── heartbeat.py            # Liveness check
│   └── publisher.py            # Broadcast presence updates
│
├── events/
│   ├── broadcaster.py          # Publish events to subscribers
│   ├── subscriber.py           # Subscribe to Redis channels
│   ├── filter.py               # Per-user filtering (permissions)
│   └── batcher.py              # Batch high-frequency events
│
├── messages/
│   ├── protocol.py             # Message schemas
│   ├── serialization.py        # JSON encode/decode
│   ├── validation.py           # Validate incoming messages
│   └── compression.py          # Optional gzip/brotli
│
├── conflict/
│   ├── detector.py             # Detect conflicting edits
│   ├── resolver.py             # Resolution strategies
│   ├── locks.py                # Advisory locks
│   └── reconcile.py            # Reconcile optimistic + server state
│
├── recovery/
│   ├── state_snapshot.py       # On reconnect: get latest state
│   ├── event_log.py            # Replay missed events
│   └── catchup.py              # Bring client up-to-date
│
├── rate_limit/
│   ├── per_user.py
│   ├── per_connection.py
│   └── per_message_type.py
│
└── observability/
    ├── metrics.py              # Connection count, message rate
    ├── tracing.py
    └── alerts.py
```

### 3.2 Per-Connection Flow

```
1. Client opens WebSocket: wss://api.scaffold.app/ws/projects/{project_id}
   ↓
2. Server accepts; expects auth message
   ↓
3. Client sends: {"type": "auth", "token": "..."}
   ↓
4. Server validates token (auth service); checks project access
   ↓
5. Server responds: {"type": "auth.ok", "session_id": "..."}
   ↓
6. Server subscribes connection to project channel
   ↓
7. Server fetches current presence; sends to client
   ↓
8. Bidirectional message flow:
   - Client → Server: cursor moves, edit attempts, comments
   - Server → Client: presence updates, broadcasts, ack/nack
   ↓
9. Heartbeat every 30s
   ↓
10. On disconnect: cleanup presence, log
```

---

## 4. Connection Lifecycle

### 4.1 Connection URL

```
wss://api.scaffold.app/ws/projects/{project_id}

Query params (optional):
- ?session_resume={previous_session_id}  // for reconnects
- ?last_event_id={event_id}              // for replay
- ?subscriptions=presence,events,cursors // selective subscription
```

### 4.2 Connection States

```
INIT → AUTHENTICATING → AUTHENTICATED → ACTIVE → CLOSING → CLOSED

INIT:
- TCP socket open
- WS handshake complete
- Server waiting for auth message
- Timeout: 10 seconds

AUTHENTICATING:
- Auth message received
- Validating token + permissions
- Timeout: 5 seconds

AUTHENTICATED:
- Token valid
- Project access confirmed
- Sending initial state

ACTIVE:
- Normal operation
- Heartbeats every 30s
- Idle timeout: 90s without pong

CLOSING:
- Either side initiated close
- Cleanup in progress
- Final messages drained

CLOSED:
- Connection released
- Presence removed
- Resources freed
```

### 4.3 Authentication

```python
async def authenticate_connection(ws, auth_msg):
    token = auth_msg.get("token")
    project_id = ws.path_params["project_id"]
    
    # Verify token with auth service
    user = await auth_service.verify_token(token)
    if not user:
        await ws.send_json({
            "type": "auth.failed",
            "code": "INVALID_TOKEN"
        })
        await ws.close(code=4001)
        return None
    
    # Check project access
    has_access = await auth_service.check_project_access(
        user_id=user.id,
        project_id=project_id,
        action="read"
    )
    if not has_access:
        await ws.send_json({
            "type": "auth.failed",
            "code": "FORBIDDEN"
        })
        await ws.close(code=4003)
        return None
    
    # Send success
    session_id = generate_session_id()
    await ws.send_json({
        "type": "auth.ok",
        "session_id": session_id,
        "user_id": str(user.id),
        "role": user.role
    })
    
    return Session(
        ws=ws,
        user=user,
        project_id=project_id,
        session_id=session_id,
        connected_at=datetime.utcnow()
    )
```

### 4.4 Heartbeat

```
Client sends every 30s:
   {"type": "ping"}

Server responds:
   {"type": "pong", "server_time": "ISO-8601"}

If client misses 3 consecutive pongs (90s):
   Client reconnects

If server doesn't receive ping within 90s:
   Server closes connection
   Cleanup presence
```

### 4.5 Graceful Shutdown

When server pod is terminated (deployment, scaling):

```
1. Pod receives SIGTERM
2. Stop accepting new connections
3. Send to all active connections:
   {"type": "server.shutdown", "reason": "deployment", "reconnect_in_ms": 5000}
4. Wait up to 30 seconds for clean disconnects
5. Force-close remaining
6. Pod terminates
```

Client behavior on receipt:
- Show subtle "reconnecting..." indicator
- Wait suggested delay
- Reconnect to different pod (via LB)

---

## 5. Message Protocol

### 5.1 Message Format

```typescript
// All messages share envelope:
interface Message {
  type: string;        // "object.updated", "cursor.moved", etc.
  id?: string;         // Optional UUID for ack
  timestamp: string;   // ISO 8601
  data: object;        // Payload (per type)
}
```

### 5.2 Client → Server Messages

#### auth
```json
{"type": "auth", "token": "Bearer ..."}
```

#### ping
```json
{"type": "ping"}
```

#### subscribe
```json
{
  "type": "subscribe",
  "channels": ["events", "cursors", "presence"]
}
```

#### unsubscribe
```json
{
  "type": "unsubscribe",
  "channels": ["cursors"]
}
```

#### cursor.moved
```json
{
  "type": "cursor.moved",
  "data": {
    "x": 1240,
    "y": 850,
    "viewport": "canvas-2d"
  }
}
```

#### object.editing
```json
{
  "type": "object.editing",
  "data": {
    "object_id": "wall-uuid",
    "field": "thickness"
  }
}
```

#### object.editing.stop
```json
{
  "type": "object.editing.stop",
  "data": {
    "object_id": "wall-uuid"
  }
}
```

#### request.state
```json
{
  "type": "request.state",
  "data": {
    "since_event_id": "event-uuid"
  }
}
```

### 5.3 Server → Client Messages

#### auth.ok / auth.failed
```json
{
  "type": "auth.ok",
  "session_id": "uuid",
  "user_id": "uuid",
  "role": "engineer"
}
```

#### pong
```json
{"type": "pong", "server_time": "ISO-8601"}
```

#### presence.snapshot
```json
{
  "type": "presence.snapshot",
  "data": {
    "users": [
      {
        "user_id": "uuid",
        "name": "นายสมศักดิ์",
        "role": "engineer",
        "viewport": "canvas-2d",
        "last_active": "ISO-8601"
      }
    ]
  }
}
```

#### presence.joined
```json
{
  "type": "presence.joined",
  "data": {
    "user_id": "uuid",
    "name": "...",
    "role": "owner"
  }
}
```

#### presence.left
```json
{
  "type": "presence.left",
  "data": {"user_id": "uuid"}
}
```

#### cursor.moved
```json
{
  "type": "cursor.moved",
  "data": {
    "user_id": "uuid",
    "x": 1240,
    "y": 850,
    "viewport": "canvas-2d"
  }
}
```

#### object.updated
```json
{
  "type": "object.updated",
  "id": "event-uuid",
  "data": {
    "object_id": "wall-uuid",
    "changes": {
      "thickness": {
        "value": 120,
        "status": "user_confirmed",
        "source": "user",
        "confidence": 1.0
      }
    },
    "by": "uuid",
    "spec_version": 3,
    "run_id": "010"
  }
}
```

#### object.created / object.deleted
Similar structure.

#### object.locked
```json
{
  "type": "object.locked",
  "data": {
    "object_id": "wall-uuid",
    "locked_by": "uuid",
    "user_name": "นายสมศักดิ์",
    "field": "thickness",
    "expires_at": "ISO-8601"
  }
}
```

#### object.unlocked
```json
{
  "type": "object.unlocked",
  "data": {"object_id": "wall-uuid"}
}
```

#### validation.completed
```json
{
  "type": "validation.completed",
  "data": {
    "summary": "47 rules checked, 3 issues found",
    "critical_count": 1,
    "warning_count": 2,
    "info_count": 0,
    "report_id": "uuid"
  }
}
```

#### document.generated
```json
{
  "type": "document.generated",
  "data": {
    "doc_type": "floor_plans",
    "doc_id": "uuid",
    "audit_tag": "SCAFFOLD-RUN:...",
    "url": "..."
  }
}
```

#### document.generation_failed
```json
{
  "type": "document.generation_failed",
  "data": {
    "doc_type": "floor_plans",
    "error_code": "GEN-DOC-03",
    "user_message": "Template render error, team notified"
  }
}
```

#### engineer.signed_off
```json
{
  "type": "engineer.signed_off",
  "data": {
    "discipline": "architecture",
    "engineer_name": "นายสมศักดิ์",
    "engineer_license": "PE 12345",
    "signoff_id": "uuid",
    "timestamp": "ISO-8601"
  }
}
```

#### comment.added
```json
{
  "type": "comment.added",
  "data": {
    "comment_id": "uuid",
    "object_id": "wall-uuid",
    "author_id": "uuid",
    "author_name": "...",
    "body_th": "ผนังควรหนากว่านี้",
    "thread_id": "uuid"
  }
}
```

#### conflict.detected
```json
{
  "type": "conflict.detected",
  "data": {
    "object_id": "wall-uuid",
    "field": "thickness",
    "your_value": 100,
    "server_value": 120,
    "by": "นายสมศักดิ์",
    "resolution": "server_wins",
    "your_change_rejected": true
  }
}
```

#### error
```json
{
  "type": "error",
  "data": {
    "code": "WS-001",
    "message": "Rate limit exceeded",
    "retry_after_ms": 5000
  }
}
```

#### server.shutdown
```json
{
  "type": "server.shutdown",
  "data": {
    "reason": "deployment",
    "reconnect_in_ms": 5000
  }
}
```

### 5.4 Message Validation

Every incoming message validated:

```python
from pydantic import BaseModel, ValidationError

class CursorMovedMessage(BaseModel):
    type: Literal["cursor.moved"]
    data: CursorData

class CursorData(BaseModel):
    x: float
    y: float
    viewport: str

async def handle_message(ws, raw_message):
    try:
        msg = parse_message(raw_message)
    except ValidationError as e:
        await ws.send_json({
            "type": "error",
            "data": {"code": "WS-002", "message": "Invalid message format"}
        })
        return
    
    await route_message(ws, msg)
```

### 5.5 Message Size Limits

```
Max message size:        64 KB
Max binary frame size:   1 MB (rare; for IFC chunks)
Max total connection rate: 100 messages / sec
Max cursor rate:         20 / sec (server throttles)
```

---

## 6. Presence System

### 6.1 Presence Data Model

```python
@dataclass
class Presence:
    user_id: UUID
    name: str
    role: str  # owner, engineer, contractor
    avatar_url: Optional[str]
    project_id: UUID
    viewport: str  # canvas-2d, canvas-3d, schedule, etc.
    last_active: datetime
    cursor_position: Optional[CursorPosition]
    editing_object_id: Optional[UUID]
```

### 6.2 Redis Storage

```
Key:   presence:project:{project_id}
Type:  Hash
Fields: {user_id} → JSON of presence data
TTL:   2 minutes (refreshed on each heartbeat)

# Example operations:
HSET presence:project:abc user:123 '{"name":"...","viewport":"canvas-2d"}'
EXPIRE presence:project:abc 120

HGETALL presence:project:abc  → all users in project
```

### 6.3 Presence Lifecycle

```
On connection:
   1. Add user to presence hash
   2. Set TTL
   3. Publish "presence.joined" to project channel
   4. Send presence snapshot to new user

On heartbeat:
   1. Refresh TTL (HEXPIRE if Redis 7.4+, else HSET with new value)
   2. Update last_active

On disconnect:
   1. Remove from presence hash
   2. Publish "presence.left" to project channel

On TTL expiry (zombie connections):
   1. Background sweeper removes
   2. Publish "presence.left" (after 30s grace)
```

### 6.4 Presence Privacy

```
Visible to all project members:
- User name
- Role (owner/engineer/contractor)
- Avatar
- Current viewport (canvas-2d, etc.)
- Object being edited

NOT visible:
- Email address (use auth service if needed)
- IP address
- Browser/OS details
- Idle time (only "last active")
```

### 6.5 Cross-Server Presence

When multiple WS server pods exist, each pod knows only its own connections. Presence aggregates via Redis:

```
Pod 1: Connection from User A → adds to Redis
Pod 2: Connection from User B → adds to Redis
Pod 1: Reads presence hash → sees both A and B
Pod 2: Reads presence hash → sees both A and B
```

Subscription to "presence:project:{id}:changes" channel keeps each pod current.

---

## 7. Event Broadcasting

### 7.1 Event Sources

```
BIM Service writes →
   Redis: publish event to project:{id}:events
   
AI Service writes →
   Redis: publish AI streaming events
   
Doc Generator writes →
   Redis: publish doc.generated events
   
Validation Engine writes →
   Redis: publish validation.completed events
```

### 7.2 Channel Structure

```
project:{project_id}:events          # All BIM events
project:{project_id}:cursors         # Cursor positions (high freq, separate channel)
project:{project_id}:presence        # Presence changes
project:{project_id}:notifications   # User-targeted notifications
user:{user_id}:notifications         # Personal notifications
system:announcements                 # Global announcements
```

### 7.3 Subscriber (WS Server)

```python
class EventSubscriber:
    def __init__(self, redis_client):
        self.redis = redis_client
        self.subscriptions: dict[str, list[Connection]] = defaultdict(list)
    
    async def subscribe(self, connection: Connection, project_id: UUID):
        channels = [
            f"project:{project_id}:events",
            f"project:{project_id}:cursors",
            f"project:{project_id}:presence",
            f"user:{connection.user_id}:notifications",
        ]
        
        for channel in channels:
            self.subscriptions[channel].append(connection)
            if len(self.subscriptions[channel]) == 1:
                # First subscriber to this channel; subscribe to Redis
                await self.redis.subscribe(channel, self._handle_redis_message)
    
    async def _handle_redis_message(self, channel: str, message: bytes):
        event = json.loads(message)
        
        # Get all connections subscribed to this channel
        connections = self.subscriptions.get(channel, [])
        
        # Filter by permission
        for conn in connections:
            if self._user_can_see_event(conn.user, event):
                # Send to this user's connection
                try:
                    await conn.ws.send_json(event)
                except ConnectionClosed:
                    self.unsubscribe(conn)
```

### 7.4 Per-User Event Filtering

```
Owner: sees all events EXCEPT engineer-only signoff details
Engineer: sees all events
Contractor: sees only documents.generated, project.status events

Filter applied server-side before send.
```

### 7.5 High-Frequency Events (Cursors)

Cursors update frequently (every 16ms = 60 FPS). Special handling:

```
Server-side throttling:
- Per user: max 20 cursor updates / second forwarded
- Excess: dropped (latest wins)

Channel separation:
- cursors on dedicated Redis channel
- Easier to selectively subscribe/unsubscribe
```

### 7.6 Event Ordering

```
Events have monotonically-increasing event_id
Client tracks last_received_event_id
On reconnect: request missed events since last_received

Redis Streams (consider Phase 2):
- Persistent event log
- Replay capability
- Stronger ordering guarantee
```

For Phase 1: events in Redis pub/sub (best-effort ordering); reconnect fetches from DB snapshot.

---

## 8. Conflict Resolution

### 8.1 Conflict Types

```
Type 1: Two users edit same property
   User A: wall.thickness = 100
   User B: wall.thickness = 120  (concurrent)
   
Type 2: User edits object that was deleted
   User A: edits wall W3
   User B: deleted W3 1 second ago
   
Type 3: User creates duplicate
   User A: creates door at position X
   User B: creates door at position X
   
Type 4: Optimistic update fails server validation
   User A: thickness = -50 (invalid)
   Server: rejects
```

### 8.2 Resolution Strategy: Last-Write-Wins with Versioning

```
Every property edit carries:
- timestamp (server timestamp on accept)
- editor (user_id)
- spec_version (project-level version)

Server reconciliation:
1. Receive edit
2. Check spec_version matches latest
3. If matches: accept, increment spec_version
4. If older: reject as STALE
5. Broadcast accepted edit to all subscribers
```

### 8.3 Advisory Locking (Soft)

```
When user starts editing:
   Client → Server: {"type": "object.editing", "object_id": "..."}
   Server: sets lock in Redis with 30s TTL
   Server broadcasts "object.locked" event
   Other clients show lock indicator
   
When user stops:
   Client → Server: {"type": "object.editing.stop"}
   Server: releases lock
   Server broadcasts "object.unlocked"
   
Lock auto-expires after 30s of inactivity.
```

Locks are **advisory**: other users CAN still edit (server doesn't reject), but UI shows warning.

### 8.4 Hard Locks (For Engineer Signoff)

```
Once engineer signs off a discipline:
   All engineer-only properties in that discipline → hard-locked
   Backend rejects edits without engineer revoke
   
Soft locks: UI hints
Hard locks: backend enforces
```

### 8.5 Conflict Detection Flow

```
Client A: optimistic update; wall.thickness = 120 (local immediate)
            Sends to server with spec_version=3
            
Server: receives, current spec_version=3 → match → accept
        Set spec_version=4, broadcast
        
Client B (had spec_version=3): receives broadcast
        spec_version locally = 3 → server says 4
        Apply update: local = 4

Conflict case:
Client A: edits with spec_version=3
Client B: edits with spec_version=3 simultaneously
Server: receives A first → applies, spec_version=4
        Receives B → spec_version mismatch (3 vs 4) → reject

Server response to B:
   {
     "type": "conflict.detected",
     "data": {
       "object_id": "...",
       "your_value": 110,
       "server_value": 120 (from A),
       "by": "User A",
       "resolution": "server_wins",
       "your_change_rejected": true
     }
   }

Client B: rolls back local optimistic update; shows banner
```

### 8.6 CRDT Subset (Comments + Annotations)

For data classes where conflict resolution is unnecessary (additive):

```
Comments on object:
- Each comment has UUID
- Adding 2 comments concurrently: both kept (no conflict)
- Deleting: tombstone (preserved for audit)
- Editing own comment: LWW
- Use case: real-time discussion thread
```

```python
@dataclass
class Comment:
    id: UUID  # CRDT identifier
    author_id: UUID
    object_id: UUID
    body: str
    timestamp: datetime
    parent_id: Optional[UUID]  # for threading
    deleted: bool = False  # tombstone
    
# Add operation: always commutative (set semantics)
# Edit operation: LWW by timestamp
# Delete: set deleted=True (don't remove)
```

---

## 9. Optimistic Updates

### 9.1 Client-Side Flow

```
1. User edits wall.thickness on Canvas
2. Client immediately:
   - Updates local model state
   - Re-renders canvas (instant feedback)
   - Marks update as "pending"
3. Client sends to API (HTTP PATCH):
   PATCH /api/v1/projects/{id}/objects/{wall_id}
   Body: {thickness: 120, spec_version: 3}
4. Server processes:
   - Validates
   - Updates DB
   - Broadcasts via WS
5. Client receives WS echo:
   - Marks update as "confirmed"
   - Update spec_version to 4
6. If server rejects (HTTP 409):
   - Client rolls back local state
   - Shows error
```

### 9.2 Optimistic Update Reconciliation

```python
// Frontend (TypeScript)
async function updateObjectOptimistic(objectId: string, changes: object) {
  // Apply optimistically
  const previousState = store.getState().model.objects[objectId];
  store.applyOptimistic({ objectId, changes });
  
  try {
    const response = await api.patchObject(objectId, changes);
    // Success: server confirmed (will also broadcast via WS)
    store.confirmOptimistic(objectId);
  } catch (err) {
    if (err.code === "CONFLICT") {
      // Rollback
      store.rollbackOptimistic(objectId, previousState);
      toast.error("Edit conflict — please refresh");
    } else {
      // Other error
      store.rollbackOptimistic(objectId, previousState);
      toast.error(err.message);
    }
  }
}
```

### 9.3 Idempotency

Each mutation request carries `idempotency_key`:

```
PATCH /api/v1/projects/{id}/objects/{wall_id}
Headers: Idempotency-Key: client-generated-uuid
Body: {...}

Server: 
- If first time: process, store result with key
- If duplicate: return same result
- TTL of idempotency cache: 24 hours
```

Prevents accidental double-application on retries.

---

## 10. Scaling Strategy

### 10.1 Connection Capacity

```
Per WS pod:
- CPU: 4 cores
- RAM: 8 GB
- Max connections: 5,000
- Memory per connection: ~150 KB (incl. message buffers)

Cluster:
- 10 pods baseline → 50,000 concurrent connections
- Auto-scale to 50 pods → 250,000 connections
```

### 10.2 Load Balancing

```
LB: nginx / HAProxy / cloud LB (ELB, GCP LB)
Strategy: sticky session (consistent hashing by session_id)

Why sticky:
- Connection state lives on one pod
- Reconnects ideally land on same pod
- If pod dies: client reconnects to different pod (state restored from Redis)
```

### 10.3 Horizontal Scaling

```
Stateless service: scales linearly with replicas

Bottleneck: Redis pub/sub throughput
   Single Redis can handle ~100K msgs/sec
   Shard Redis pub/sub if needed (per-project hashing)
```

### 10.4 Pub/Sub Sharding

When pub/sub load exceeds single Redis:

```
Project IDs hash to Redis cluster nodes:
   hash(project_id) % N → which Redis node holds pub/sub for this project

Each WS pod connects to all Redis nodes
Subscribes to projects on each node as needed
```

### 10.5 Resource Budget

```
Per connection per second:
- ~5 messages (mix of cursors, edits, presence)
- ~100 bytes avg
- ~500 bytes/sec out, ~250 bytes/sec in

Per pod:
- 5,000 conns × 5 msgs/s = 25,000 msgs/s
- 5,000 conns × 500 B/s = 2.5 MB/s out
- Easily within 4-core / 1 Gbps capacity
```

---

## 11. Reconnection & State Recovery

### 11.1 Client Reconnect Strategy

```javascript
class ScaffoldWS {
  constructor(projectId) {
    this.projectId = projectId;
    this.backoff = 1000;
    this.maxBackoff = 30000;
    this.lastEventId = null;
    this.sessionId = null;
    this.connect();
  }
  
  connect() {
    const url = new URL(`/ws/projects/${this.projectId}`, WS_BASE);
    if (this.lastEventId) url.searchParams.set('last_event_id', this.lastEventId);
    if (this.sessionId) url.searchParams.set('session_resume', this.sessionId);
    
    this.ws = new WebSocket(url.toString());
    
    this.ws.onopen = () => this.onOpen();
    this.ws.onclose = (e) => this.onClose(e);
    this.ws.onerror = () => {};  // handled in onClose
    this.ws.onmessage = (e) => this.onMessage(JSON.parse(e.data));
  }
  
  onClose(event) {
    if (event.code === 4001 || event.code === 4003) {
      // Auth failure; don't retry
      this.emit('auth_failed');
      return;
    }
    
    // Reconnect with backoff
    setTimeout(() => this.connect(), this.backoff);
    this.backoff = Math.min(this.backoff * 1.5, this.maxBackoff);
  }
  
  onOpen() {
    this.backoff = 1000;  // reset
    this.send({ type: 'auth', token: getAuthToken() });
  }
  
  onMessage(msg) {
    if (msg.id) this.lastEventId = msg.id;
    if (msg.type === 'auth.ok') this.sessionId = msg.session_id;
    this.emit(msg.type, msg.data);
  }
}
```

### 11.2 Server-Side State Recovery

```
On reconnect with session_resume:
1. Validate session ID
2. Restore presence (re-add user)
3. Re-subscribe to channels
4. Send missed events since last_event_id (if available)
5. Send presence snapshot
```

### 11.3 Missed Event Replay

Two approaches:

```
Approach A (Phase 1): Resync via snapshot
- Client reconnects with last_event_id
- Server fetches current model state from BIM service
- Compare client's version vs server version
- Send "model.snapshot" event with full state
- Client replaces local state with snapshot

Approach B (Phase 2): Event log replay
- Persist events to Redis Stream (XADD)
- On reconnect, XRANGE from last_event_id
- Replay missed events
- More complex; better for high-frequency edits
```

### 11.4 Resync Trigger Conditions

```
Server forces resync when:
- Client's spec_version is too far behind (> 10 events)
- Last event ID not in retention window (> 5 minutes)
- Significant state change (engineer signoff)
- After server-side error

"Resync" event:
{
  "type": "resync.required",
  "data": {
    "reason": "version_too_old",
    "snapshot_url": "/api/v1/projects/{id}/snapshot",
    "spec_version": 4
  }
}

Client fetches full state via HTTP, applies.
```

---

## 12. Security & Authorization

### 12.1 Token Validation

```
Every WS connection authenticates via Bearer token (same as HTTP).
Token expires after 1 hour.

Long-lived WS:
- Connection persists beyond token expiry
- Server periodically re-checks token (every 15 min)
- If expired: refresh via refresh token or disconnect
```

### 12.2 Permission Checks

```
On every incoming message that mutates state:
1. Check user has permission for action
2. If not: send error, log
3. Server NEVER applies un-authorized actions

Examples:
- "object.editing": check read permission
- Sending "engineer.signoff" via WS: NOT ALLOWED (HTTP only)
- Modifying engineer-only property: check role
```

### 12.3 Rate Limiting

```
Per connection:
- 100 messages / 10 seconds (burst)
- 1000 messages / minute (sustained)
- Cursor updates throttled to 20/sec

If exceeded:
- Drop message
- Send "error" with retry_after
- After 3 violations: disconnect (code 4029)

Per user across all connections:
- 200 messages / 10 seconds
- Prevents single user opening many tabs to bypass
```

### 12.4 Cross-Project Isolation

```
Connection scoped to one project:
- URL contains project_id
- Token must have access to that project
- Server filters all events by project_id
- Cannot subscribe to other projects on same connection

Multi-project: client opens multiple WS connections.
```

### 12.5 Audit Logging

```
NOT logged (privacy):
- Cursor positions
- Presence heartbeats
- Failed pings

LOGGED:
- Connection open/close (with IP)
- Authentication failures
- Permission violations
- Lock acquisitions/releases on engineer-only props
- Conflict resolutions
```

---

## 13. Failure Modes & Recovery

### 13.1 WS Server Pod Crash

```
Impact: ~5,000 connections lost
Recovery:
- Clients detect disconnect (~10s)
- Reconnect with backoff
- LB routes to other pods
- State recovered from Redis + DB
- Total user-visible disruption: ~5-10 seconds
```

### 13.2 Redis Pub/Sub Failure

```
Impact: No event broadcasting; HTTP operations still work
Recovery:
- Redis Sentinel/Cluster failover (~30s)
- WS pods reconnect Redis
- Events resume

User experience:
- HTTP edits succeed but other users don't see them in real-time
- Stale state warning shown
- On Redis recovery: clients auto-resync
```

### 13.3 BIM Service Slowdown

```
Impact: Edits accepted but slow to broadcast
Recovery:
- Event publishing remains best-effort
- Clients tolerate (state catches up)
- No data loss (HTTP API has the writes)
```

### 13.4 Auth Service Outage

```
Impact: Existing connections continue; new can't authenticate
Recovery:
- Existing WS use cached auth (15 min cache)
- New connections fail until auth recovers
- Frontend shows "Authentication unavailable, try again shortly"
```

### 13.5 Network Partition (Client-Side)

```
Client offline:
- Detect via failed heartbeats
- UI shows "Working offline" banner
- Queue mutations locally
- On reconnect:
  - Drain queue (in order)
  - Handle conflicts per Section 8
```

---

## 14. Performance Targets

### 14.1 Latency

```
Cursor latency (other user to see):  p95 < 100ms
Edit propagation:                    p95 < 200ms
Presence updates:                    p95 < 500ms
Reconnect + state restore:           p95 < 3s
```

### 14.2 Throughput

```
Per WS pod:
- 5,000 concurrent connections
- 25,000 msgs/sec inbound
- 50,000 msgs/sec outbound (broadcast amplification)

Cluster (10 pods):
- 50,000 connections
- 250K msgs/sec inbound
- 500K msgs/sec outbound
```

### 14.3 Resource Usage

```
Per pod (idle, no connections):
- CPU: < 5%
- RAM: ~500 MB

Per pod (full, 5000 conns):
- CPU: ~60%
- RAM: ~4 GB
- Network: ~5 MB/s out
```

### 14.4 SLOs

```
WS connection success rate:           > 99.5%
Cursor latency p95 < 100ms:           > 95%
Edit propagation p95 < 200ms:         > 95%
Reconnect success:                    > 99%
```

---

## 15. API Contract

### 15.1 WebSocket Endpoint

```
URL: wss://api.scaffold.app/ws/projects/{project_id}

Query parameters:
- session_resume (optional): UUID of previous session
- last_event_id (optional): UUID of last received event
- subscriptions (optional): comma-separated channel list
  default: events,cursors,presence,notifications

Headers:
- Authorization: Bearer {token}  (also accepted in first message)
- Origin: must match allowed origins
```

### 15.2 Status Endpoint

```yaml
GET /v1/realtime/status
Authorization: Bearer {service_token}

Response:
{
  "status": "healthy",
  "active_connections": 4823,
  "pods": 10,
  "average_pod_load": 0.48,
  "redis_pubsub_msgs_per_sec": 12543
}
```

### 15.3 Force Disconnect (Admin)

```yaml
POST /v1/realtime/disconnect
Authorization: Bearer {admin_token}
Body:
{
  "user_id": "uuid",  # disconnect all of user's sessions
  "session_id": "uuid",  # or specific session
  "reason": "policy_violation"
}

Response 204
```

---

## 16. Testing Strategy

### 16.1 Unit Tests

```
- Message protocol validation (every message type)
- Presence add/remove/update
- Permission filter (per role × event type)
- Rate limiter logic
- Conflict detection (timestamp ordering)
- Idempotency cache
```

### 16.2 Integration Tests

```
- Open connection → auth → subscribe → receive events
- Two users editing same object → conflict resolution
- User disconnects mid-edit → lock auto-release
- Server restart → clients reconnect cleanly
- Rate limit exceeded → connection throttled
```

### 16.3 Load Tests

```
- 50,000 concurrent connections
- 250,000 msgs/sec sustained
- Verify latency targets met
- Verify no message loss
- Verify graceful degradation
```

### 16.4 Chaos Tests

```
- Kill random WS pod → clients reconnect
- Kill Redis primary → events resume after failover
- Network partition → state reconciles on recovery
- LB switches pods → sticky session honored or recovered
```

---

## 17. Versioning

```
v1.0 (2026-05) Initial release
   - WebSocket protocol
   - Presence system
   - Event broadcasting via Redis pub/sub
   - Last-write-wins conflict resolution
   - Soft locks (advisory)
   - Optimistic update reconciliation
   - Auto-reconnect with backoff
   - Per-connection rate limiting
   - Auth via token

Pending v1.1:
   - Redis Streams for event log replay (Phase 2)
   - Full CRDT for collaborative editing (Phase 2)
   - Per-region edge servers (Phase 2)
   - Voice/video presence (Phase 3+)
   - Operational Transform for text comments (Phase 3+)
```

---

End of `SCAFFOLD_REALTIME_SYNC_SPEC.md`. Read in conjunction with:
- `SCAFFOLD_FRONTEND_HANDOFF.md` — frontend WS consumer
- `SCAFFOLD_STORAGE_STRATEGY_SPEC.md` — Redis pub/sub
- `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` — BIM service that broadcasts
- `SCAFFOLD_OBSERVABILITY_SPEC.md` — monitoring WS health
