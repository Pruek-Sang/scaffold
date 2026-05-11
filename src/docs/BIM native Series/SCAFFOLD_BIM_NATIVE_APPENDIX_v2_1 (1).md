# 🏛️ SCAFFOLD BIM-Native — Appendix v2.1 (Operational Concerns)

> **ส่วนขยายของ Appendix v2** — ครอบคลุม 7 ประเด็น operational ที่ยังขาด
> Companion ของ: `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` + `SCAFFOLD_BIM_NATIVE_APPENDIX_v2.md`

---

## 📋 Appendix v2.1 Metadata

| Field | Value |
|---|---|
| **Document Type** | Operational Appendix v2.1 |
| **Project** | SCAFFOLD — Thai Residential BIM Platform |
| **Author** | Omnia (Claude Opus 4.7) |
| **Date** | 2026-05-02 |
| **Parent** | SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md + SCAFFOLD_BIM_NATIVE_APPENDIX_v2.md |
| **Scope** | Disaster Recovery, Auth/Onboarding, Multi-user Collaboration, Error Handling, i18n, Observability, Legal |
| **Status** | Optional sections — implement based on launch readiness needs |

---

## 🧭 Section Index

```
Section H — Disaster Recovery & Backup Strategy        [OPTIONAL — defer until users exist]
Section I — Authentication & Onboarding Flow            [CRITICAL — Wave 0/1]
Section J — Multi-User Collaboration Model              [CRITICAL — must design before Wave 2]
Section K — Error Handling & User-Facing Messages       [HIGH — Wave 1+]
Section L — Internationalization & Localization (i18n)  [HIGH — Wave 1 frame, full Wave 4+]
Section M — Observability & Monitoring                  [HIGH — Wave 1+]
Section N — Legal, Compliance & Liability               [MEDIUM — before public launch]
```

---

# Section H — Disaster Recovery & Backup Strategy

> ⚠️ **Status: OPTIONAL — Deferred until production users exist**
>
> นายท่านระบุว่า "ตอนนี้ยังไม่มีใครใช้" — DR plan จึงเป็น **nice-to-have ไม่ใช่ blocking**
>
> เอกสารส่วนนี้คงไว้เป็น **reference** เมื่อมีลูกค้าจริงรายแรก ค่อย activate
>
> ก่อน production launch ให้ตรวจ checklist ใน H.6 อีกครั้ง

## H.1 Why Defer-able

| Reason | Implication |
|---|---|
| ยังไม่มี production data | ไม่มีอะไรให้กู้ |
| Neon DB มี automatic backup ในตัว | Built-in safety net เพียงพอช่วงพัฒนา |
| R2/S3 มี durability 11 nines (99.999999999%) | File ไม่หายเอง |
| Wave 0–4 = development phase | Test data สามารถ regenerate ได้ |
| Cost concern | DR setup เปลือง ฿/เดือน โดยไม่จำเป็น |

## H.2 Activation Triggers (เมื่อไหร่ต้องเริ่ม)

เริ่ม implement DR plan **เมื่อใดก็ได้ที่เกิดอย่างน้อย 1 ใน 5 trigger:**

```
☐ Trigger 1: ลูกค้า paid รายแรก signed contract
☐ Trigger 2: มี active project ที่ engineer signed-off แล้ว
☐ Trigger 3: ระบบมี data > 1 GB ที่ regenerate ไม่ได้ (user uploads)
☐ Trigger 4: ลูกค้ารายใดรายหนึ่งถามเรื่อง backup policy
☐ Trigger 5: เตรียม pre-launch (T-30 days)
```

## H.3 Reference Spec (เมื่อพร้อม implement)

### H.3.1 RPO / RTO Targets (Recommended)

| Tier | Description | RPO | RTO |
|---|---|---|---|
| **Critical** | Audit log, signed-off projects | 1 ชั่วโมง | 4 ชั่วโมง |
| **Important** | Active project specs, calc results | 6 ชั่วโมง | 12 ชั่วโมง |
| **Standard** | Draft projects, generated documents | 24 ชั่วโมง | 48 ชั่วโมง |
| **Low** | RAG embeddings, cache | 7 วัน | 7 วัน (regenerate) |

### H.3.2 Backup Layers (Defense in Depth)

```
Layer 1: Neon Automatic Backups
  - Point-in-time recovery (PITR) up to 7 days
  - Branch-based snapshots
  - Cost: included in Neon plan

Layer 2: Manual Daily Snapshots
  - pg_dump → R2 bucket (different region)
  - Encryption-at-rest with GPG
  - Retention: 30 days
  - Cron: 02:00 ICT daily

Layer 3: Weekly Cold Storage
  - Full DB dump → R2 Glacier-class
  - Retention: 1 year
  - Cron: Sunday 03:00 ICT

Layer 4: Audit Log Replication
  - audit.* tables → separate read-replica
  - Real-time streaming
  - Retention: 7 years (legal requirement)
```

### H.3.3 Recovery Procedures (Runbook Skeleton)

```
Scenario A: Data corruption in single project
  1. Identify project_id + corruption time
  2. Restore from PITR to staging
  3. Cherry-pick affected rows
  4. Apply to production
  5. Audit log entry: 'recovery.manual'
  Estimated: 1-2 hours

Scenario B: Full DB loss (Neon outage)
  1. Activate failover region
  2. Restore latest pg_dump (RPO ≤ 24hr)
  3. Replay audit log from cold storage
  4. Notify all users
  Estimated: 4-12 hours

Scenario C: R2 file loss
  1. Re-generate documents from Model
  (Documents are lazy-generated — no real loss)
  Estimated: minutes per document
```

## H.4 Cost Estimate (Reference)

| Component | Monthly Cost (THB) | Notes |
|---|---|---|
| Neon PITR (7-day) | ~฿0 | Included |
| pg_dump → R2 storage | ~฿100 | <10 GB |
| Cold storage (Glacier) | ~฿50 | <50 GB/year |
| Audit replication | ~฿300 | Small replica |
| **Total** | **~฿450/month** | When active |

## H.5 Compliance Note

ถ้าวิศวกรเซ็น signed-off design แล้ว — **audit log ตามกฎหมายต้องเก็บ 5–10 ปี** (เผื่อฟ้องร้อง). นี่คือ **legal requirement** ที่ override DR cost concerns

## H.6 Pre-Launch Checklist

```
30 days before launch:
  ☐ Activate Layer 1 + 2 (Neon PITR + daily pg_dump)
  ☐ Test recovery procedure (Scenario A) on staging
  ☐ Document runbook in /ops/runbooks/

7 days before launch:
  ☐ Activate Layer 3 + 4 (cold + audit replication)
  ☐ Run full disaster simulation
  ☐ Train on-call team

Day 0:
  ☐ Verify all 4 layers running
  ☐ Set up alerts for backup failure
  ☐ Confirm legal team approves retention policy
```

---

# Section I — Authentication & Onboarding Flow

## I.1 Auth Stack (Locked)

| Component | Choice | Rationale |
|---|---|---|
| Token format | JWT (RS256) | Industry standard, signature verifiable |
| Refresh strategy | Refresh token rotation | Security best practice |
| Storage (server) | `admin.auth_sessions` | DB Handoff Wave 0 |
| Storage (client) | httpOnly cookie + memory | XSS protection |
| 2FA (engineer) | TOTP (RFC 6238) | Free, no SMS cost |
| 2FA library | pyotp + qrcode | Python standard |

## I.2 User Types & Onboarding Paths

```
┌──────────────────────────────────────────────────────────────┐
│                    SIGNUP ENTRY                              │
└──────────────────────────────────────────────────────────────┘
                              │
            ┌─────────────────┼─────────────────┐
            ▼                 ▼                 ▼
      [Owner/บ้าน]      [Engineer/วิศวกร]   [Contractor/ผรม.]
            │                 │                 │
            ▼                 ▼                 ▼
   ┌─────────────────┐  ┌──────────────┐  ┌──────────────────┐
   │ Email + Pass    │  │ Email + Pass │  │ Invited only     │
   │ Verify email    │  │ Verify email │  │ (no self-signup) │
   │ Done — 2 mins   │  │ + License #  │  │                  │
   │                 │  │ + 2FA setup  │  │                  │
   │                 │  │ + License    │  │                  │
   │                 │  │   docs upload│  │                  │
   │                 │  │ + Manual     │  │                  │
   │                 │  │   review     │  │                  │
   │                 │  │   (24-72hr)  │  │                  │
   │                 │  │ Done — 1-3   │  │                  │
   │                 │  │ days         │  │                  │
   └─────────────────┘  └──────────────┘  └──────────────────┘
```

## I.3 Engineer License Verification

### I.3.1 Verification Flow

```
Engineer signs up:
  ↓
1. Provides:
   - ก.ว. license number (เลขทะเบียน)
   - License level: ภาคี, สามัญ, วุฒิ, ภาคีพิเศษ
   - Discipline: โยธา, ไฟฟ้า, เครื่องกล, อุตสาหการ, สิ่งแวดล้อม
   - Issued date + expiry
   - Photo of physical card (optional but recommended)
  ↓
2. System validation:
   - Format check (e.g., ก.ว.โยธา-12345)
   - Cross-reference with ก.ว. public registry (if API available)
   - If no API → manual verification by admin
  ↓
3. Admin review queue:
   - Background check vs ก.ว. database
   - Validate license is active (not expired/suspended)
   - Approve → user_roles grants 'engineer' role
   - Reject → email reason + appeal option
  ↓
4. License re-verification (annual):
   - Cron job 30 days before expiry
   - Email engineer to upload renewed license
   - If not renewed → demote to 'engineer_pending' (read-only Engineer Mode)
```

### I.3.2 License Storage Schema

```
admin.engineer_licenses
  id UUID PK
  user_id UUID FK → admin.users
  license_number TEXT UNIQUE
  license_level TEXT     -- 'phakhi' | 'samanya' | 'wuthi' | 'phakhi_special'
  discipline TEXT[]      -- ['civil', 'electrical', ...]
  issued_at DATE
  expires_at DATE
  verified_at TIMESTAMPTZ
  verified_by UUID FK → admin.users (admin who approved)
  status TEXT            -- 'pending' | 'verified' | 'expired' | 'suspended' | 'rejected'
  document_files JSONB   -- references to R2 uploaded license images
  notes TEXT
  created_at TIMESTAMPTZ
  updated_at TIMESTAMPTZ
```

## I.4 Email Verification Flow

```
Signup → Email Verify → Activated

1. User enters email + password
2. POST /auth/signup
3. System:
   - Hash password (argon2id)
   - INSERT admin.users (is_active=false, email_verified=false)
   - Generate verification token (UUID, 24hr TTL)
   - Send email with link: /verify?token=...
4. User clicks link
5. POST /auth/verify-email
6. System:
   - Validate token
   - UPDATE admin.users SET email_verified=true, is_active=true
   - audit.log_audit_event('user.email_verified')
   - Redirect to login
```

## I.5 Password Reset Flow

```
1. User clicks "Forgot Password"
2. POST /auth/request-reset (email)
3. System:
   - Find user by email
   - Generate reset token (UUID, 1hr TTL)
   - INSERT admin.password_reset_tokens
   - Send email with link
   - ALWAYS return 200 (don't leak whether email exists)
4. User clicks link → /reset?token=...
5. POST /auth/reset-password (token + new_password)
6. System:
   - Validate token (not expired, not used)
   - Hash new password
   - UPDATE admin.users
   - DELETE token
   - Invalidate all admin.auth_sessions for user
   - Email confirmation
   - audit.log_audit_event('user.password_reset')
```

## I.6 Session Management

### I.6.1 Token Lifecycle

```
Access token   : 15 minutes  (short, signed RS256)
Refresh token  : 7 days      (rotated on every use)
Engineer 2FA   : 30 days     (after fresh 2FA verify, can refresh w/o re-2FA)
```

### I.6.2 Concurrent Session Limits

| Role | Max Concurrent Sessions | Behavior on Limit |
|---|---|---|
| Owner | 3 | Oldest session revoked |
| Engineer | 5 | Oldest session revoked + email alert |
| Contractor | 2 | Oldest session revoked |

### I.6.3 Session Revocation Triggers

```
Auto-revoke conditions:
  - Password changed
  - Engineer license expired
  - User deactivated by admin
  - Suspicious activity detected (new IP + new device + new country)
  - User clicks "Logout all devices"
  - 30 days of inactivity
```

## I.7 2FA Setup Flow (Engineer-Only)

```
After license verified:
  ↓
1. Display QR code (TOTP secret)
2. User scans with Authenticator app (Google Authenticator, Authy, etc.)
3. User enters 6-digit code to confirm
4. System validates → enable 2FA
5. Generate 8 backup codes (one-time use)
6. Display + email backup codes (last time shown)
7. UPDATE admin.users SET two_fa_enabled=true
8. From now on: every login requires email + password + TOTP code
```

## I.8 Auth Audit Events (Required)

ทุก event ลง `audit.audit_events`:

```
user.signup
user.email_verified
user.login
user.logout
user.login_failed
user.password_changed
user.password_reset_requested
user.password_reset_completed
user.2fa_enabled
user.2fa_disabled
user.2fa_failed
user.session_revoked
user.deactivated
user.suspicious_activity_detected
engineer.license_uploaded
engineer.license_verified
engineer.license_rejected
engineer.license_expired
```

---

# Section J — Multi-User Collaboration Model

## J.1 The Problem

SCAFFOLD เป็น **B2B engineer platform** — engineer ต้องเชื่อมกับ owner กับ contractor

```
Scenario:
  Engineer แก้ engineer-only properties ที่ Master Bedroom
  Owner ลาก wall ที่ Master Bedroom
  Contractor download Owner Pack
  
ทุกคนทำงานพร้อมกัน — ใครชนะ?
```

ถ้าไม่ออกแบบเรื่องนี้ตั้งแต่ Wave 1 → ต้อง refactor ใหญ่ที่ Wave 2-3

## J.2 Concurrency Model: Optimistic Locking + Object-Level Lock

### J.2.1 Why Optimistic Locking

| Strategy | Pros | Cons | SCAFFOLD Choice |
|---|---|---|---|
| Pessimistic (Lock everything) | Simple | Blocks everyone; bad UX | ❌ |
| Optimistic (Version check) | Non-blocking | Conflict on commit | ✅ Default |
| Object-level Lock | Fine-grained | Complex | ✅ For engineer review |
| CRDT (real-time merge) | Magic UX | Very complex; not worth for BIM | ❌ |

### J.2.2 Optimistic Locking Implementation

```python
class OptimisticUpdateService:
    async def update_object(
        self,
        object_id: UUID,
        expected_version: int,
        changes: dict,
        user_id: UUID,
    ) -> UpdateResult:
        async with self.db.transaction():
            # Lock the row for update (within transaction)
            current = await self.db.fetch_one(
                "SELECT version, props_json FROM bim.room_elements "
                "WHERE id = :id FOR UPDATE",
                id=object_id,
            )
            
            if current.version != expected_version:
                return UpdateResult.conflict(
                    current_version=current.version,
                    expected=expected_version,
                    current_data=current.props_json,
                )
            
            # Apply changes
            new_props = {**current.props_json, **changes}
            new_version = current.version + 1
            
            await self.db.execute(
                "UPDATE bim.room_elements "
                "SET props_json = :props, version = :v, "
                "    modified_by = :uid, updated_at = now() "
                "WHERE id = :id",
                props=new_props, v=new_version, uid=user_id, id=object_id,
            )
            
            return UpdateResult.success(new_version=new_version)
```

### J.2.3 Conflict Resolution UX

When user A's update fails because user B changed first:

```
┌─────────────────────────────────────────────┐
│  ⚠ Conflict Detected                         │
│                                              │
│  User วิศวกร_แอน edited this wall first      │
│  while you were editing                      │
│                                              │
│  Their change:                               │
│  • Wall thickness: 100mm → 200mm             │
│                                              │
│  Your change:                                │
│  • Wall type: W1 → W2                        │
│                                              │
│  Choose:                                     │
│  ☐ Keep their change, discard mine           │
│  ☐ Override with my change                   │
│  ☐ Merge: my type + their thickness          │
│  ☐ Cancel & discuss in comments              │
└─────────────────────────────────────────────┘
```

## J.3 Object-Level Lock (Engineer Review)

### J.3.1 When to Lock

| Action | Lock Type | Duration |
|---|---|---|
| Engineer opens Engineer Review for object | Soft lock (warning) | While editing |
| Engineer signs off discipline | Hard lock | Permanent (until LOD upgrade) |
| Engineer adds comment in progress | None | — |
| Owner edits wall on Canvas | Soft lock (other users see "Owner editing") | 30 sec inactivity |

### J.3.2 Lock Schema

```
bim.object_locks
  id UUID PK
  object_table TEXT       -- 'room_elements' | 'rooms' | etc.
  object_id UUID
  locked_by UUID FK → admin.users
  lock_type TEXT          -- 'soft' | 'hard' | 'sign_off'
  reason TEXT             -- 'editing' | 'engineer_review' | 'signed_off'
  acquired_at TIMESTAMPTZ
  expires_at TIMESTAMPTZ  -- NULL for hard lock
  released_at TIMESTAMPTZ
  
  UNIQUE (object_table, object_id) WHERE released_at IS NULL
```

### J.3.3 Lock Lifecycle

```
Soft Lock (auto-release):
  1. User A clicks object → INSERT lock (expires_at = now() + 30s)
  2. Heartbeat every 10s extends lock
  3. User B sees "Anan is editing" badge
  4. User B can still view, but edit triggers warning
  5. User A stops → 30s timeout → lock auto-released

Hard Lock (manual release):
  1. Engineer enters Engineer Review for object → INSERT lock (expires_at NULL)
  2. Other users see object as read-only
  3. Engineer must explicitly "Release Lock" or "Sign Off"
  4. Sign-off transitions to sign_off lock (cannot be edited at all)

Sign-Off Lock (immutable):
  1. Engineer signs off discipline for object
  2. lock_type = 'sign_off', expires_at = NULL
  3. ONLY removable by:
     - LOD upgrade (creates new spec_version, locks reset)
     - Engineer revoke (with audit trail)
```

## J.4 Real-Time Presence (Who's Online)

### J.4.1 Presence Tracking

```python
class PresenceService:
    """
    Redis-based real-time presence
    Updated via WebSocket heartbeat (every 30s)
    """
    
    REDIS_KEY = "presence:project:{project_id}"
    TTL_SECONDS = 90  # 30s heartbeat × 3 misses
    
    async def heartbeat(self, project_id: UUID, user_id: UUID, page: str):
        await self.redis.hset(
            f"presence:project:{project_id}",
            user_id,
            json.dumps({
                'page': page,
                'last_seen': datetime.utcnow().isoformat(),
            }),
        )
        await self.redis.expire(f"presence:project:{project_id}", self.TTL_SECONDS)
    
    async def get_active_users(self, project_id: UUID) -> List[ActiveUser]:
        raw = await self.redis.hgetall(f"presence:project:{project_id}")
        return [parse_active_user(uid, data) for uid, data in raw.items()]
```

### J.4.2 UI Indicator

```
┌─────────────────────────────────────────────┐
│  Project: บ้านนายท่าน                        │
│                                              │
│  Active now (3):                             │
│  🟢 Anan (engineer) — Engineer Review        │
│  🟢 Owner — Canvas 2D                        │
│  🟡 Contractor — Documents (idle 45s)        │
└─────────────────────────────────────────────┘
```

## J.5 Comments & Discussion Threads

### J.5.1 Schema

```
bim.comments
  id UUID PK
  project_id UUID FK → bim.projects
  attached_to_table TEXT  -- 'rooms' | 'room_elements' | 'projects'
  attached_to_id UUID
  parent_comment_id UUID FK → bim.comments (nullable, for replies)
  author_id UUID FK → admin.users
  content TEXT
  resolved BOOLEAN DEFAULT FALSE
  resolved_by UUID FK → admin.users
  resolved_at TIMESTAMPTZ
  created_at TIMESTAMPTZ
  updated_at TIMESTAMPTZ
```

### J.5.2 Comment UX

```
On Canvas, click an object:
  Right Panel:
  ┌───────────────────────────────┐
  │ Master Bedroom                │
  │ ────────────────              │
  │ Properties...                 │
  │                               │
  │ Comments (2)        [+Add]    │
  │ ┌──────────────────────────┐  │
  │ │ Anan (engineer) 2h ago   │  │
  │ │ "ขนาดห้องเล็กไป         │  │
  │ │  สำหรับเตียง king-size"  │  │
  │ │ ↳ Reply (1)              │  │
  │ │   Owner: "เตียง queen ก็พอ"│ │
  │ │ ☑ Resolve                │  │
  │ └──────────────────────────┘  │
  └───────────────────────────────┘
```

## J.6 Project Invitation Flow

### J.6.1 Invite Engineer to Owner's Project

```
Owner creates project → wants Engineer review:
  ↓
1. Owner clicks "Invite Engineer"
2. Owner enters email
3. System checks:
   - Email exists in admin.users? → reuse
   - Email is verified engineer? → require yes
   - If not engineer → reject ("ต้องเป็นวิศวกรที่ verified")
4. INSERT bim.project_invitations
5. Send email to engineer
6. Engineer accepts:
   - INSERT bim.project_members (role='engineer')
   - audit.log_audit_event('project.engineer_added')
7. Engineer can now access project
```

### J.6.2 Invite Owner from Engineer Side

```
Engineer creates project for client → invite Owner:
  ↓
1. Engineer creates project (he's the owner_id initially)
2. Engineer clicks "Add Client (Owner)"
3. Engineer enters owner email + name
4. System:
   - If email exists → invite
   - If email new → create pending account + send signup link
5. Owner accepts → bim.project_members updated
6. Engineer can transfer ownership later (or keep co-ownership)
```

## J.7 Read-Only Sharing Link

For sharing with non-users (clients, family members):

```
Engineer/Owner clicks "Share Read-Only Link":
  ↓
1. Generate signed token (JWT, 7-day TTL)
2. Token encodes: project_id, allowed_pages, expires_at
3. URL: https://scaffold.app/view?token=...
4. Anonymous viewer:
   - Can see Owner Pack documents
   - Can navigate Canvas 2D (no edit)
   - Cannot see Engineer details
   - Cannot see comments
5. After expiry → 410 Gone
```

## J.8 Concurrent Edit Resolution Matrix

| Scenario | Resolution |
|---|---|
| Owner edits wall + Engineer edits same wall | First commits wins; second sees conflict UI |
| Owner edits Room A + Engineer edits Room B | Both succeed (no conflict) |
| Two engineers edit same engineer-only field | First commits wins; second sees conflict |
| Engineer signs off + Owner tries to edit signed-off object | Owner blocked (hard lock) |
| Two users add comments simultaneously | Both succeed (no conflict — append-only) |
| LOD upgrade + concurrent edit | Edit fails; "spec version moved" error |

---

# Section K — Error Handling & User-Facing Messages

## K.1 Error Code Taxonomy

### K.1.1 Code Format

```
E[Layer][Category][Number]
   1     2          3
   
Layer: 1 = Validation, 2 = Permission, 3 = Resource, 4 = System,
       5 = Integration, 6 = AI/Cost, 7 = Concurrency

Examples:
  E1001 = Invalid input format
  E2001 = Permission denied
  E3001 = Resource not found
  E4001 = Database connection lost
  E6001 = AI quota exhausted
  E7001 = Optimistic lock conflict
```

### K.1.2 Standard Error Codes

| Code | Category | Thai Message | English Message |
|---|---|---|---|
| E1001 | Validation | ข้อมูลที่กรอกไม่ถูกต้อง | Invalid input format |
| E1002 | Validation | กรอกข้อมูลไม่ครบถ้วน | Missing required fields |
| E1003 | Validation | ค่าเกินขอบเขตที่กำหนด | Value out of allowed range |
| E2001 | Permission | คุณไม่มีสิทธิ์ทำรายการนี้ | Permission denied |
| E2002 | Permission | ต้องเป็นวิศวกรที่ verified เท่านั้น | Engineer verification required |
| E2003 | Permission | ต้องผ่าน 2FA ก่อนทำรายการนี้ | 2FA required |
| E3001 | Resource | ไม่พบโปรเจกต์ที่ต้องการ | Project not found |
| E3002 | Resource | โปรเจกต์ถูกลบไปแล้ว | Project archived |
| E4001 | System | ระบบขัดข้อง กรุณาลองใหม่ | Service temporarily unavailable |
| E4002 | System | ระบบกำลังบำรุงรักษา | Scheduled maintenance |
| E5001 | Integration | ไม่สามารถสร้างเอกสารได้ | Document generation failed |
| E5002 | Integration | ไม่สามารถส่งอีเมลได้ | Email service unavailable |
| E6001 | AI/Cost | ใช้สิทธิ์ AI ครบโควต้าวันนี้ | AI quota exhausted today |
| E6002 | AI/Cost | คำถามนี้ใช้ token เกินกำหนด | Question exceeds token budget |
| E6003 | AI/Cost | ระบบจำกัดความเร็ว กรุณารอสักครู่ | Rate limited; try again later |
| E7001 | Concurrency | มีคนอื่นแก้ไขก่อนคุณ | Edit conflict detected |
| E7002 | Concurrency | Object นี้ถูกล็อคอยู่ | Object is locked |

## K.2 Error Response Format

```json
{
  "error": {
    "code": "E7001",
    "message_th": "วิศวกร Anan แก้ไข wall นี้ก่อนคุณเมื่อ 30 วินาทีที่แล้ว",
    "message_en": "Engineer Anan edited this wall 30 seconds ago",
    "severity": "warning",
    "recoverable": true,
    "suggestions": [
      {
        "action": "view_their_change",
        "label_th": "ดูสิ่งที่เขาแก้",
        "label_en": "View their change"
      },
      {
        "action": "force_override",
        "label_th": "ใช้ของฉันแทน",
        "label_en": "Override with mine"
      },
      {
        "action": "discuss",
        "label_th": "แชทคุย",
        "label_en": "Open discussion"
      }
    ],
    "context": {
      "object_id": "...",
      "their_version": 5,
      "your_expected_version": 4
    },
    "trace_id": "req-abc-123",
    "timestamp": "2026-05-02T10:30:00+07:00"
  }
}
```

## K.3 Error Severity Levels

| Severity | Behavior | Examples |
|---|---|---|
| `info` | Toast notification, dismiss-able | "Your changes saved automatically" |
| `warning` | Modal with options, recoverable | E7001 conflict, E6003 rate limit |
| `error` | Modal with retry, partially recoverable | E5001 doc gen fail |
| `critical` | Full-screen, support contact required | E4001 DB lost, data integrity issues |

## K.4 Logging Strategy

### K.4.1 Log Levels

```python
logger.debug("Token validation passed for user_id={}")     # Dev only
logger.info("Project created: project_id={}, user={}")     # Audit-relevant
logger.warning("AI quota near limit: user={}, used={}/{}") # Worth attention
logger.error("Document generation failed: doc_type={}")    # Need fix
logger.critical("DB connection lost; failover triggered")  # Page on-call
```

### K.4.2 Structured Logging Format

```json
{
  "timestamp": "2026-05-02T10:30:00.123+07:00",
  "level": "error",
  "service": "scaffold-api",
  "trace_id": "req-abc-123",
  "user_id": "uuid-...",
  "project_id": "uuid-...",
  "event": "document.generation.failed",
  "error_code": "E5001",
  "error_message": "PDF library raised IOError",
  "duration_ms": 1234,
  "metadata": {
    "doc_type": "load_schedule_xlsx",
    "spec_version": 5,
    "stack_trace": "..."
  }
}
```

### K.4.3 Logging Backend

| Stage | Backend | Retention |
|---|---|---|
| Dev | stdout (uvicorn) | session only |
| Staging | Cloudflare Logpush → R2 | 30 days |
| Production | Sentry (errors) + Cloudflare (all) | 90 days hot, 1 year cold |

## K.5 Alert Thresholds

```
ALERT immediately (page on-call):
  - critical level event
  - DB connection failures > 1/minute
  - Auth failure rate > 100/minute (potential attack)
  - AI cost spike: > ฿500/hour (quota system likely broken)
  - Document generation failure rate > 5%
  - Application response time p99 > 10s

ALERT during business hours (Slack/email):
  - error level events count > 10/hour
  - User-reported issue via support
  - Engineer license about to expire (T-30, T-7, T-1)
  - Backup job failed
  - Disk usage > 80%

INFO (daily digest):
  - User signups (count + breakdown)
  - AI cost summary per user
  - Top error codes of the day
  - Slow query report
```

## K.6 Error Recovery Patterns

### K.6.1 Auto-retry (Idempotent operations)

```python
@retry(
    max_attempts=3,
    backoff=exponential(base_seconds=1, max_seconds=10),
    retry_on=(IntegrityError, TimeoutError, ConnectionError),
)
async def queue_document_generation(...):
    ...
```

### K.6.2 Manual Retry (User-initiated)

```
Document generation failed?
  → Show error E5001
  → Offer "Retry" button
  → On retry, regenerate from same spec_version (deterministic)
```

### K.6.3 Graceful Degradation

```
RAG service unavailable?
  → Tier 2 AI fallback to "I can't access knowledge base right now,
     but here's what I can answer from cached information..."
  → Lower confidence flag in response
  → Don't fail the whole feature
```

---

# Section L — Internationalization & Localization (i18n)

## L.1 i18n Strategy: Thai-First, ASEAN-Ready

| Phase | Languages | Timeline |
|---|---|---|
| MVP (Wave 1-4) | Thai only | Locked |
| Wave 5+ | + English | When first foreign client |
| Wave 6+ | + ASEAN (Lao, Khmer, Vietnamese, Burmese) | When market expands |

**Critical decision:** Frame i18n architecture from Wave 1 even though only Thai. Adding later is expensive.

## L.2 Frontend i18n (React)

```typescript
// Use react-i18next from day 1
import { useTranslation } from 'react-i18next';

function BriefMode() {
  const { t } = useTranslation();
  return (
    <h1>{t('brief.title')}</h1>  // ✅
    // NOT: <h1>กรอกข้อมูลโครงการ</h1>  ❌
  );
}

// locale files
// public/locales/th/common.json  ← primary
// public/locales/en/common.json  ← future
```

## L.3 Backend i18n (FastAPI)

```python
# All user-facing messages via i18n keys
class ErrorMessages:
    KEYS = {
        'E1001': {
            'th': 'ข้อมูลที่กรอกไม่ถูกต้อง',
            'en': 'Invalid input format',
        },
        'E2001': {
            'th': 'คุณไม่มีสิทธิ์ทำรายการนี้',
            'en': 'Permission denied',
        },
    }
    
    @classmethod
    def get(cls, code: str, lang: str = 'th') -> str:
        return cls.KEYS.get(code, {}).get(lang, code)

# Detect lang from Accept-Language header
# Fallback: Thai
```

## L.4 Units & Formatting

### L.4.1 Length / Area

| Unit | Used For | Display Format |
|---|---|---|
| meter (m) | building dimensions | `12.5 m` |
| millimeter (mm) | element thickness | `100 mm` |
| ตารางเมตร (m²) | area | `142 ตร.ม.` (Thai), `142 m²` (Eng) |
| ตารางวา (sqw) | land area | `50 ตร.ว.` (Thai), `50 sqw` (Eng) |
| 1 sqw = 4 m² | conversion | shown alongside if user toggles |

### L.4.2 Currency

```typescript
formatCurrency(2_500_000, 'th')  // "฿2,500,000"
formatCurrency(2_500_000, 'en')  // "THB 2,500,000"
formatCurrency(2_500_000, 'th', 'short')  // "฿2.5 ล้าน"
```

### L.4.3 Date

```typescript
formatDate('2026-05-02', 'th')          // "2 พ.ค. 2569" (พ.ศ.)
formatDate('2026-05-02', 'th', 'long')  // "2 พฤษภาคม 2569"
formatDate('2026-05-02', 'en')          // "May 2, 2026"

// CRITICAL: DB always stores ค.ศ. (UTC ISO 8601)
// พ.ศ. is display-only
```

### L.4.4 Numbers

```typescript
formatNumber(1234567.89, 'th')  // "1,234,567.89"
formatNumber(1234567.89, 'en')  // "1,234,567.89"
// Thai uses comma as thousand separator (same as English)
// Some old conventions used '.' as thousand separator — DON'T use that
```

## L.5 Bilingual Documents

### L.5.1 When to Generate Bilingual

| Document | Default | Bilingual Option |
|---|---|---|
| Floor Plan | Thai | Yes (toggle) |
| BOQ | Thai | Yes (toggle) |
| SLD | Thai labels | Yes |
| AutoLISP | Thai labels | English-only also OK |
| Engineer Calc | Thai | Yes — for international peer review |
| Legal Disclaimer | Thai (binding) + English (informational) | Always bilingual |

### L.5.2 Implementation Pattern

```python
class DocumentGenerator:
    def render(self, spec, lang: Literal['th', 'en', 'th_en']):
        if lang == 'th_en':
            # Side-by-side or interleaved
            return render_bilingual(spec)
        return render_monolingual(spec, lang)
```

## L.6 Standard Reference Naming

```
Thai context:  วสท. 2001-56, มอก. 17-2561, มยผ. 1332-57
English/Intl:  TIS 17-2018, NEC 2023, ACI 318-19, ASCE 7-22

In data:
  standard_ref_th: "วสท. 2001-56 §x.x.x"
  standard_ref_en: "TIS 2001-56 §x.x.x" (or international equivalent)
```

## L.7 Glossary (Critical Terms)

> Maintain `docs/glossary_th_en.md` for consistent translations across team

```
นายท่าน          → Owner / Project Owner
วิศวกร            → Engineer
ผู้รับเหมา         → Contractor
แบบ              → Drawing / Plan
ปริมาณงาน        → Bill of Quantities (BOQ)
หมวดงาน          → Work Category
แรงสมมติ         → Assumed Load
ความสามารถดิน  → Soil Bearing Capacity
ระยะร่น           → Setback
อัตราการไหล      → Flow Rate
แรงดันตก          → Voltage Drop
สายฯ              → Cable / Wire
ค่ากำลังอัด        → Compressive Strength (f'c)
เหล็กเสริม         → Rebar / Reinforcement
... (200+ entries)
```

---

# Section M — Observability & Monitoring

## M.1 The Observability Stack

```
┌─────────────────────────────────────────────────────┐
│                    METRICS                          │
│  Cloudflare Analytics (frontend) + Prometheus (API) │
│  → Grafana dashboards                              │
└─────────────────────────────────────────────────────┘
┌─────────────────────────────────────────────────────┐
│                    LOGS                             │
│  Structured JSON → Cloudflare Logpush → R2 + Sentry │
└─────────────────────────────────────────────────────┘
┌─────────────────────────────────────────────────────┐
│                   TRACES                            │
│  OpenTelemetry → Honeycomb (or self-hosted Jaeger)  │
└─────────────────────────────────────────────────────┘
┌─────────────────────────────────────────────────────┐
│                    EVENTS                           │
│  Mixpanel / PostHog (user behavior)                 │
└─────────────────────────────────────────────────────┘
```

## M.2 Key Metrics Dashboards

### M.2.1 System Health Dashboard

```
┌──────────────────────────────────────────────────────┐
│  System Health · last 24h                            │
├──────────────────────────────────────────────────────┤
│  API Uptime:           99.97%                        │
│  Avg Response (p50):    120ms                        │
│  Slow Response (p99):   2.1s                         │
│  Error Rate:           0.02%                         │
│  Active Users:         145 (peak), 38 (now)          │
│                                                      │
│  Worker Queue Depth:   3 (pending)                   │
│  DB Connections:       12 / 100                      │
│  Redis Memory:         142 MB / 1 GB                 │
└──────────────────────────────────────────────────────┘
```

### M.2.2 AI Cost Dashboard (Critical)

```
┌──────────────────────────────────────────────────────┐
│  AI Cost · this month                                │
├──────────────────────────────────────────────────────┤
│  Total spent:          ฿8,420                        │
│  vs Budget:            ฿15,000  (56% used, 12 days   │
│                                  remaining)          │
│                                                      │
│  By Tier:                                            │
│    Tier 1 (NLP):       ฿340      (4%)               │
│    Tier 2 (CoPilot):   ฿7,820   (93%)              │
│    Tier 3 (RAG):       ฿260      (3%)               │
│                                                      │
│  Top spenders (engineer):                            │
│    1. anan@scaffold     ฿2,100                      │
│    2. somchai@scaffold  ฿1,840                      │
│    3. niran@scaffold    ฿890                        │
│                                                      │
│  Anomaly alerts:                                     │
│    🔴 user-X spent ฿850 in 1 hour (5x normal)        │
└──────────────────────────────────────────────────────┘
```

### M.2.3 Business Dashboard

```
┌──────────────────────────────────────────────────────┐
│  Business Metrics · this month                       │
├──────────────────────────────────────────────────────┤
│  Signups:              42  (eng: 8, owner: 34)       │
│  Engineer Verified:    6 / 8                         │
│  Active Projects:      28                            │
│  LOD 200 reached:      18                            │
│  LOD 300 reached:      4                             │
│  Engineer Sign-offs:   2                             │
│  Documents Generated:  340                           │
│  Avg session length:   12 min                        │
└──────────────────────────────────────────────────────┘
```

## M.3 Application Performance Monitoring (APM)

### M.3.1 Key Performance Indicators (KPIs)

| Metric | Target | Alert Threshold |
|---|---|---|
| API p50 response | < 200ms | > 500ms |
| API p99 response | < 2s | > 5s |
| Brief Mode generation | < 30s | > 60s |
| Document generation (BOQ) | < 10s | > 30s |
| Document generation (PDF) | < 20s | > 60s |
| Canvas object move | < 100ms | > 500ms |
| AI Q&A response | < 5s | > 15s |
| DB query (avg) | < 50ms | > 200ms |
| DB query (slowest) | < 1s | > 5s |

### M.3.2 Slow Query Detection

```python
# Automatic logging of slow queries
@event.listens_for(engine, "before_cursor_execute")
def receive_before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
    context._query_start_time = time.time()

@event.listens_for(engine, "after_cursor_execute")
def receive_after_cursor_execute(conn, cursor, statement, parameters, context, executemany):
    total = time.time() - context._query_start_time
    if total > 1.0:  # 1 second threshold
        logger.warning("slow_query", extra={
            'duration_s': total,
            'statement': statement[:500],
            'parameters': str(parameters)[:200],
        })
```

## M.4 User Behavior Analytics

### M.4.1 Events to Track

```
# Engagement
session_started
session_ended
page_viewed (page name)
feature_used (feature name)

# Funnel
brief_started
brief_question_answered
brief_completed
canvas_first_edit
document_first_generated
engineer_invited
engineer_signed_off

# Cost-relevant
ai_question_asked (tier, tokens, cost)
quota_warning_shown
quota_exhausted_blocked
governance_throttled

# Quality
error_displayed (code)
conflict_resolved (resolution)
document_regenerated (reason)
```

### M.4.2 Funnel Analysis

```
Signup → Brief Mode Started → Brief Completed → Canvas Open → 
First Edit → Document Generated → Engineer Invited → Sign-off

Track drop-off at each step → identify UX problems
```

## M.5 Health Check Endpoints

```python
@router.get("/health")
async def health():
    return {"status": "ok", "version": APP_VERSION}

@router.get("/health/deep")
async def health_deep():
    """For uptime monitoring services"""
    checks = {
        'db': await check_db_connection(),
        'redis': await check_redis(),
        'r2': await check_r2(),
        'ai_provider': await check_ai_endpoint(),
    }
    all_ok = all(c.ok for c in checks.values())
    return {
        'status': 'ok' if all_ok else 'degraded',
        'checks': {k: v.dict() for k, v in checks.items()},
    }, (200 if all_ok else 503)
```

## M.6 A/B Testing Framework

For UX experiments (e.g., 3 questions vs 5 questions in Brief Mode):

```python
class FeatureFlag:
    """
    Server-side feature flags + A/B test buckets
    Stored in admin.feature_flags
    """
    
    async def variant(self, user_id: UUID, experiment: str) -> str:
        # Deterministic bucketing by user_id
        bucket_hash = hash(f"{user_id}:{experiment}") % 100
        config = await self.get_experiment(experiment)
        for variant_name, threshold in config.variants:
            if bucket_hash < threshold:
                await self.log_exposure(user_id, experiment, variant_name)
                return variant_name
        return 'control'
```

## M.7 Uptime SLA (Future Public Commitment)

```
Pre-launch (now):     no SLA
Beta (1-50 users):    99% target (7.2 hr downtime/month)
GA (50+ users):       99.5% target (3.6 hr downtime/month)
Enterprise (later):   99.9% commitment + credits
```

---

# Section N — Legal, Compliance & Liability

## N.1 PDPA Compliance (พ.ร.บ. คุ้มครองข้อมูลส่วนบุคคล)

### N.1.1 Data Categories

| Category | Examples | PDPA Treatment |
|---|---|---|
| **Personal Data** | name, email, phone | Standard PDPA |
| **Sensitive Personal Data** | engineer license, location | Stricter PDPA |
| **Project Data** | designs, BOQ | Confidentiality (NDA implied) |
| **Audit Data** | who did what when | Legal retention required |

### N.1.2 PDPA Requirements

```
☐ Privacy Policy (Thai + English) — link in footer
☐ Consent capture (signup checkbox + consent log)
☐ Data subject rights:
    ☐ Right to access (export own data)
    ☐ Right to rectification (edit profile)
    ☐ Right to erasure ("delete my account")
    ☐ Right to data portability (JSON export)
    ☐ Right to object (opt out of analytics)
☐ Data Protection Officer (DPO) — assigned person
☐ Breach notification process (72hr to PDPC)
☐ Cross-border transfer safeguards (if any)
☐ Retention schedule documented
```

### N.1.3 admin.user_consents Schema

```
admin.user_consents
  id UUID PK
  user_id UUID FK → admin.users
  consent_type TEXT      -- 'tos' | 'privacy' | 'marketing' | 'analytics'
  consent_version TEXT   -- 'v1.0' | 'v1.1' | etc.
  granted BOOLEAN
  granted_at TIMESTAMPTZ
  revoked_at TIMESTAMPTZ
  ip_address TEXT
  user_agent TEXT
  metadata JSONB
```

## N.2 Engineer Liability Framework

### N.2.1 The Core Principle

> SCAFFOLD เป็น **เครื่องมือช่วยออกแบบ** — ไม่ใช่ผู้ออกแบบ
> ความรับผิดชอบทาง engineering ตกอยู่กับ **วิศวกรที่ sign-off** เท่านั้น

### N.2.2 Required Disclaimers

**Every document generated:**
```
─────────────────────────────────────────────────────────
DISCLAIMER (ภาษาไทย)
เอกสารนี้สร้างโดยซอฟต์แวร์ SCAFFOLD เป็นแบบเบื้องต้น
(PRELIMINARY) เพื่อประกอบการพิจารณาเท่านั้น

การก่อสร้างจริงต้องผ่านการตรวจสอบและรับรองจาก
วิศวกรที่มีใบอนุญาต ก.ว. ตามกฎหมาย

SCAFFOLD ไม่รับผิดชอบต่อความเสียหายใดๆ ที่เกิดจาก
การใช้เอกสารนี้โดยปราศจากการรับรองจากวิศวกร

ผู้ใช้ยอมรับว่าซอฟต์แวร์นี้ใช้ AI ในการช่วยประมวลผล
ซึ่งอาจมีข้อผิดพลาด ผู้ใช้ต้องตรวจสอบอย่างรอบคอบ

DISCLAIMER (English)
This document is generated by SCAFFOLD software as a
PRELIMINARY draft for consideration only.

Actual construction requires verification and certification
by a licensed engineer per Thai law.

SCAFFOLD assumes no responsibility for damages arising
from use of this document without engineer certification.

User acknowledges this software uses AI processing which
may contain errors. User must verify all outputs carefully.
─────────────────────────────────────────────────────────
[QR: SCAFFOLD-RUN:project-id:version:doc-id]
[Generated: 2026-05-02 10:30 ICT]
[Software: SCAFFOLD v1.0.0]
```

### N.2.3 Engineer Sign-Off Liability Transfer

```
When engineer signs off:
  ↓
audit.liability_events INSERT
  event_type = 'engineer.signoff'
  user_id = engineer's
  project_id = ...
  design_run_id = ...
  disclaimer_version = 'v1.0'
  content_snapshot = {
    'discipline': 'civil',
    'spec_version': 5,
    'all_engineer_props_filled': true,
    'all_validation_critical_resolved': true,
    'engineer_license_verified_at': '...',
    'engineer_acknowledgment_text': 'I acknowledge full
       engineering responsibility for this design...',
  }
  accepted_at = now()
  ip_address = request.ip
  user_agent = request.user_agent

Once signed:
  - Object becomes hard-locked
  - Liability transfers to engineer
  - SCAFFOLD's role: tool provider only
```

## N.3 Terms of Service Skeleton

```
1. Service Description
   - Tool, not professional service
   - AI-assisted, deterministic where matters

2. User Eligibility
   - Owner: anyone (with valid email)
   - Engineer: must have valid ก.ว. license
   - Contractor: invited only

3. Acceptable Use
   - No reverse engineering
   - No competing service development from outputs
   - No fraudulent license claims

4. Intellectual Property
   - Designs created: belong to user (Owner unless contracted otherwise)
   - SCAFFOLD's software: belongs to provider
   - User grants license to display/process designs
   - Aggregated anonymous data may be used for product improvement

5. Liability Limitation
   - Maximum liability: fees paid in last 12 months
   - No consequential damages
   - Engineer liability: per Thai engineer law

6. Service Availability
   - No specific uptime commitment (initial)
   - Best effort during pre-launch
   - SLA may be added for paid plans

7. Termination
   - User may delete account anytime
   - Data export available 30 days post-deletion
   - Audit log retained per legal requirements

8. Governing Law
   - Thailand law
   - Bangkok jurisdiction
```

## N.4 IP Ownership

| Asset | Owner | Notes |
|---|---|---|
| Design (model, BOQ) | User (Owner role) | Per project |
| User-uploaded files | User | Private to project |
| Comments/discussions | User | Private to project |
| SCAFFOLD code | Provider | Closed-source |
| Standard profiles | Provider | Reference data |
| Catalog data | Provider | Curated database |
| AI training data | Provider | Anonymized aggregates only |
| Anonymous usage stats | Provider | For product improvement |

## N.5 Insurance Recommendations (Future)

```
For SCAFFOLD as a company:
  ☐ Tech E&O Insurance       (~฿80K-150K/year)
  ☐ Cyber Liability           (~฿50K-100K/year)
  ☐ General Commercial        (standard)

For engineers using SCAFFOLD:
  ☐ Professional Indemnity (already required by ก.ว.)
  ☐ Recommend coverage > project value
  
Not engineer's responsibility:
  ☐ SCAFFOLD's bugs/downtime → SCAFFOLD's E&O
  ☐ Data loss → SCAFFOLD's Cyber Liability
```

## N.6 Export Control / Foreign Clients

For future ASEAN expansion:

```
☐ Check if BIM software counts as "dual-use technology"
   (probably not, but verify)
☐ Restrict accounts from sanctioned countries
☐ GDPR compliance if any EU user (data residency)
☐ Currency handling for foreign payments
☐ Tax compliance per country
```

## N.7 Pre-Launch Legal Checklist

```
T-90 days:
  ☐ Hire/consult Thai tech lawyer
  ☐ Draft Privacy Policy + ToS
  ☐ Identify DPO

T-60 days:
  ☐ Finalize Privacy Policy + ToS
  ☐ Engineer sign-off acknowledgment text reviewed
  ☐ All disclaimer text reviewed by lawyer

T-30 days:
  ☐ PDPA breach notification process documented
  ☐ Insurance quotes obtained
  ☐ Beta tester NDA template

T-7 days:
  ☐ Insurance active
  ☐ All consent flows live
  ☐ DPO contact in footer

Day 0:
  ☐ Privacy Policy + ToS in production
  ☐ All disclaimers in all generated docs
  ☐ Engineer license verification active
```

---

# Section O — Update to Critical Path

## O.1 Revised Wave Plan (Incorporating v2.1)

```
Wave 0: Foundation (1 month)
  + Section I: Auth/Onboarding minimum (email/password + verify)
  + Section K: Error code framework
  + Section L: i18n framework (Thai-only data, but framework ready)
  + Section M: Health checks + basic logging

Wave 1: Spec Compiler (2 months)
  + Section J: Optimistic locking on writes
  + Section J: Comments table
  + Section M: APM + slow query logging
  + Section L: i18n on error messages

Wave 2: Discipline Runtime (2 months)
  + Section J: Lock + presence service
  + Section M: AI cost dashboard

Wave 3: Run/Results/BOQ (1.5 months)
  + Section N: Engineer liability disclaimers in all docs
  + Section J: Engineer sign-off lock

Wave 4: Drawing/Export/RAG (1.5 months)
  + Section L: Bilingual document support
  + Section M: User analytics

Wave 5: AI Governance (1 month)
  (existing Wave 5 from v2)

Wave 6: UI Polish (1.5 months)
  + Section J: Real-time presence UI
  + Section J: Comment threads UI

Wave 7: Pre-Launch Hardening (1 month)
  + Section H: DR plan activation (per H.6 checklist)
  + Section N: Legal compliance final check
  + Section M: Full observability stack

Total: ~11.5 months from Wave 0 to MVP launch
```

## O.2 Critical Path Dependencies

```
Wave 0 (Auth) ─────────────────────────────────────┐
                                                    │
Wave 1 (Locking, Comments) ─────────────────────────┤
                                                    │
Wave 2 (Presence, AI Cost) ─────────────────────────┤
                                                    │
Wave 3 (Liability) ─────────────────────────────────┤
                                                    │
Wave 4 (Bilingual) ─────────────────────────────────┤
                                                    │
Wave 5 (Governance) ────────────────────────────────┤
                                                    │
Wave 6 (Collab UI) ─────────────────────────────────┤
                                                    │
Wave 7 (DR + Legal) ────────────────────────────────┤
                                                    ▼
                                         Public Launch
```

---

# Section P — Updated Open Decisions

These additional decisions arise from v2.1 sections:

| # | Decision | Recommended | Choices |
|---|---|---|---|
| O13 | License verification method | Manual review until ก.ว. API exists | ☐ Manual ☐ API ☐ Hybrid |
| O14 | 2FA library | pyotp (TOTP) | ☐ pyotp ☐ Auth0 SDK ☐ Other |
| O15 | Concurrency model default | Optimistic locking | ☐ Optimistic ☐ Pessimistic ☐ Hybrid |
| O16 | Comment threading depth | Max 3 levels | ☐ 2 ☐ 3 ☐ Unlimited |
| O17 | Read-only sharing TTL | 7 days | ☐ 24hr ☐ 7d ☐ 30d ☐ Custom |
| O18 | Session length policy | 7d refresh, 15min access | ☐ As-is ☐ Shorter ☐ Longer |
| O19 | i18n framework | react-i18next + Python i18n | ☐ Confirm ☐ Other |
| O20 | Currency display default | THB | ☐ THB only ☐ Multi-currency |
| O21 | APM provider | Honeycomb (free tier) | ☐ Honeycomb ☐ Datadog ☐ Self-host |
| O22 | Error tracking | Sentry (free tier) | ☐ Sentry ☐ Bugsnag ☐ Self-host |
| O23 | Analytics provider | PostHog (open source) | ☐ PostHog ☐ Mixpanel ☐ None |
| O24 | DPO assignment | Defer until users exist | ☐ Now ☐ Pre-launch ☐ Defer |
| O25 | DR activation timing | Trigger-based (H.2) | ☐ Now ☐ Pre-launch ☐ Trigger |

---

# Section Q — Final Document Inventory

After v2.1, the SCAFFOLD documentation suite is:

| Document | Lines | Purpose | Status |
|---|---|---|---|
| `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` | 1,529 | Core architecture + 5 constraints | ✅ Complete |
| `SCAFFOLD_BIM_NATIVE_APPENDIX_v2.md` | 1,394 | Code examples + Catalog + Agentic RAG + Test | ✅ Complete |
| `SCAFFOLD_BIM_NATIVE_APPENDIX_v2_1.md` | (this) | Operational concerns (7 sections) | ✅ Complete |
| `SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md` | 1,353 | DB schema + Wave 0 detail | ✅ External (deepseek) |

**Total:** ~5,500 lines of definitive documentation

---

## 🏁 v2.1 End

**Status:** Production-ready blueprint.
**Pending:** Owner decisions on Open Decisions (Part I in v2 + Part P here).
**Next:** SQL discussion → Wave 0 implementation start.

---

*Document: SCAFFOLD_BIM_NATIVE_APPENDIX_v2_1.md*
*Author: Omnia (Claude Opus 4.7)*
*Date: 2026-05-02*
*Companion to: HANDOFF_v2.md + APPENDIX_v2.md + DB_HANDOFF.md*
*For: นายท่าน → Cipher → Implementer*
*Project: SCAFFOLD — Thai Residential BIM Platform*
