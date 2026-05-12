# DEPLOY_NOTES.md — One-Time Setup & Operational Runbook

> ไฟล์นี้รวบรวมขั้นตอนที่ต้องทำด้วยมือ (one-time) ก่อน CD pipeline จะรันได้สมบูรณ์

---

## 1. GCS Frontend Bucket (สร้างครั้งเดียว)

### ทำไมต้องสร้างเอง?
CD pipeline ใช้ Service Account `github-deploy@...` ซึ่ง **ไม่มีสิทธิ์สร้าง bucket** (least privilege)
SA มีสิทธิ์แค่อัปโหลด/ลบไฟล์ใน bucket ที่มีอยู่แล้ว

### สร้าง bucket

```bash
# ตั้งค่า project ก่อน
gcloud config set project gen-lang-client-0658701327

# สร้าง bucket
gsutil mb -l asia-southeast1 gs://scaffold-frontend-gen-lang-client-0658701327/

# ตั้งค่า static website hosting (SPA 404→index.html)
gsutil web set -m index.html -e index.html gs://scaffold-frontend-gen-lang-client-0658701327/

# ให้สิทธิ์ SA อัปโหลดไฟล์ (ถ้ายังไม่มี)
gcloud storage buckets add-iam-policy-binding gs://scaffold-frontend-gen-lang-client-0658701327/ \
  --member="serviceAccount:github-deploy@gen-lang-client-0658701327.iam.gserviceaccount.com" \
  --role="roles/storage.objectAdmin"

# ให้สิทธิ์ public read (ทุกคนเข้าดูเว็บได้)
gsutil iam ch allUsers:objectViewer gs://scaffold-frontend-gen-lang-client-0658701327/
```

### ผลลัพธ์
- Frontend URL: `http://scaffold-frontend-gen-lang-client-0658701327.storage.googleapis.com`
- หลังสร้าง bucket แล้ว CD pipeline จะอัปโหลดไฟล์ได้ทุกรอบโดยอัตโนมัติ

### ถ้าเจอ error "bucket does not exist"
```
::error::Bucket gs://scaffold-frontend-xxx/ does not exist.
```
→ รันคำสั่งสร้าง bucket ด้านบน

---

## 2. Cloud Run Secrets (ตั้งค่าครั้งเดียว)

Secrets เหล่านี้ตั้งผ่าน Cloud Console หรือ gcloud CLI:

```bash
# Database URL
gcloud run services update scaffold-gateway \
  --region=asia-southeast1 \
  --update-secrets=DATABASE_URL=scaffold-database-url:latest

# JWT Secret
gcloud run services update scaffold-gateway \
  --region=asia-southeast1 \
  --update-secrets=JWT_SECRET=scaffold-jwt-secret:latest
```

---

## 3. Service Account Permissions

SA: `github-deploy@gen-lang-client-0658701327.iam.gserviceaccount.com`

| Role | ใช้ทำอะไร | ตั้งค่าแล้ว? |
|------|-----------|-------------|
| `roles/run.admin` | Deploy Cloud Run services | ✅ |
| `roles/iam.serviceAccountUser` | Act as Cloud Run runtime SA | ✅ |
| `roles/storage.objectAdmin` | อัปโหลด frontend ไป GCS bucket | ⬜ ต้องเพิ่ม |
| `roles/artifactregistry.writer` | Push Docker images | ✅ |

---

## 4. สถาปัตยกรรมปัจจุบัน

```
┌─────────────────────────────────┐
│  Cloud Storage Bucket            │
│  scaffold-frontend-xxx           │
│  (React SPA static files)        │
│  http://xxx.storage.googleapis.com│
└────────────┬────────────────────┘
             │ fetch /api/v1/*
             ▼
┌─────────────────────────────────┐
│  Cloud Run — scaffold-gateway    │
│  (FastAPI, Python 3.12)          │
│  CORS: comma-separated origins   │
│  Auth: JWT Bearer (no cookies)   │
└─────────────────────────────────┘

┌─────────────────────────────────┐
│  Cloud Run — scaffold-rag        │
│  (RAG service, pythainlp here)   │
└─────────────────────────────────┘
```

### การเชื่อมต่อ
- Frontend → Gateway: `VITE_SCAFFOLD_API_BASE_URL` = Cloud Run gateway URL
- Gateway → Neon PostgreSQL: `DATABASE_URL` (secret reference)
- Gateway → RAG: internal call

---

*Last updated: 2026-05-12 — PR #17, #18*
