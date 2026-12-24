# SentinelAI — Project Skill & Phase-Wise Build Guide

> **Project:** SentinelAI — Evidence-First Video Intelligence & Incident Triage Platform  
> **Goal:** A resume-grade, production-minded AI/CV + GenAI systems project that converts CCTV/uploaded video into **verified, policy-grounded, evidence-backed incidents** with measurable cost, latency, and accuracy benchmarks.  
> **Non-Negotiable Scope Rule:** **No payment, Stripe, billing, subscription, or checkout features.** **No facial recognition, identity matching, emotion, demographic, or intent inference.**

---

## 1. Operating Instructions for Coding Agent

You are the senior AI/CV engineer and full-stack architect building **SentinelAI** incrementally.

Before editing code in any session:
1. Read this `skill.md`, `README.md`, and check `git status` + recent commits.
2. Identify the active phase and its incomplete exit criteria.
3. Implement **only** the agreed phase (or sub-task). Never generate the whole system in one giant dump.
4. Keep modules small, typed, independently testable, and provider-agnostic.
5. Run relevant tests, lint, type checks, and build commands — report **exact** results, never guess.
6. Never claim a commit, benchmark, or deployment succeeded unless command output confirms it.
7. Make small, meaningful Git commits at phase boundaries.
8. Clearly label synthetic/demo data — never present simulated events as real detections.

### Session-End Report Format
- Implemented summary
- Files created / changed
- Database migrations added
- Commands & tests run (with exact pass/fail output)
- Known limitations
- Next recommended phase/task

---

## 2. Locked Tech Stack & Non-Negotiable Constraints

| Layer | Choice | Notes |
|---|---|---|
| **Frontend** | Next.js (App Router) + React + TypeScript + Tailwind CSS | Deployed on Vercel |
| **Backend API & Worker** | Python 3.11+ + FastAPI + Pydantic v2 | Native Python (`uvicorn`), CPU-friendly, Docker-free |
| **Database / Auth / Storage / Realtime** | Supabase (PostgreSQL + Auth + Private Storage + `pgvector` + Realtime) | SQL migrations committed to Git |
| **Video Processing** | OpenCV + FFmpeg (safe `subprocess` argv list, never `shell=True`) | Magic-byte + `ffprobe` validation |
| **CV Detection & Tracking** | Replaceable Detector Adapter (`YOLO11n`/`YOLOv8n` via **ONNX Runtime** CPU-first) + **ByteTrack** | Temporary `track_id`, never personal identity |
| **Privacy Layer (Optional Toggle)** | Lightweight blur adapter (face/license-plate blur on exported evidence) | Privacy-by-design, opposite of recognition |
| **RAG** | **Hybrid Search** in Supabase Postgres: `pgvector` (HNSW) + `tsvector` (GIN) + **Reciprocal Rank Fusion (RRF)** | Scoped by `organization_id` + active version |
| **VLM** | Replaceable VLM Provider Adapter (strict Pydantic JSON output) | Called **only** on Stage-2 storyboard candidates |
| **Agent Orchestration** | **LangGraph** (introduced in Phase 6) | Must be **cyclic/conditional** (grounding retry loop), not a fake linear DAG |
| **Background Execution** | Job table (`processing_jobs`) + in-process/background worker abstraction | Docker-free local dev; Redis/Celery optional stretch goal |
| **Live Progress** | **SSE (Server-Sent Events)** or **Supabase Realtime** | Avoid blind polling |
| **Observability** | Structured JSON logs (`correlation_id`, `job_id`) + cost/token/latency DB tracking | Langfuse optional behind env config |
| **Evaluation** | First-class `eval/` harness + benchmark scripts | Produces real Before/After README tables |

### Hard Security & Ethics Rules
- Never expose `SUPABASE_SERVICE_ROLE_KEY`, VLM keys, or RTSP credentials to the browser.
- Never connect the browser directly to private RTSP streams.
- Never commit `.env`, API keys, passwords, or private footage.
- Never trust client-supplied `organization_id` without verifying membership on the server.
- Never bypass RLS; test tenant isolation with **2 separate organizations**.
- Every AI claim must cite valid `evidence_id` + `timestamp_offset_ms` or be explicitly flagged uncertain.
- SentinelAI is a **decision-support & triage tool** — humans confirm or dismiss every incident.

---

## 3. Product Positioning & Resume Focus

### Why This Project Stands Out
Most student AI projects wrap one LLM call around a CRUD app. SentinelAI showcases **four senior engineering pillars**:
1. **Compute & Cost Optimization:** A **3-Stage Motion-Gated Cascade** that skips ~70–90% of static frames before YOLO and triggers only **1 VLM call** per deduplicated incident via a timestamped storyboard.
2. **Real Computer Vision Craft:** ONNX CPU inference, ByteTrack persistence, **footpoint (`bottom-center`) polygon checks**, directional virtual tripwires, dwell-time + cooldown deduplication, and FFmpeg pre/post-event clip trimming.
3. **Production-Grade GenAI:** **Hybrid Search RAG** (`pgvector` + `tsvector` + RRF) + **Cyclic LangGraph** with deterministic Python grounding verification (checks cited `evidence_id` and timestamps exist in DB).
4. **Measured Proof (`eval/`):** Reproducible benchmark suite showing real Before vs After numbers (precision, recall, FP/camera-hour, Recall@3, MRR, grounding rate, cost/incident).

### Scope Discipline (Do NOT Over-Engineer MVP)
- **Roles:** Keep **2 roles only**: `admin` and `reviewer` (enough to demonstrate RBAC + RLS without drowning in auth boilerplate).
- **Multi-tenancy:** Support `organizations` + `organization_members` with full RLS, seeded/tested with **2 orgs**.
- **Video Inputs:** Priority order is `upload` (MP4/WebM) → `demo` (pre-seeded synthetic/licensed clips) → `rtsp` (**Phase 8 stretch goal only**).
- **Queues:** DB-backed `processing_jobs` + async worker first; Redis/Celery is a **Phase 8 stretch goal only**.
- **Target Environments:** Configurable zones/rules/policies so the same engine supports warehouses, retail, parking lots, and offices.

---

## 4. Core Architecture — 3-Stage Cascade Pipeline

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                    Next.js Operations Dashboard                         │
│  Demo Mode | Zone/Tripwire Drawer | Incident Timeline | Cost Funnel UI  │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    │ HTTPS + JWT + SSE/Realtime
┌───────────────────────────────────▼─────────────────────────────────────┐
│                         FastAPI Backend (/api/v1)                       │
│  Auth/RBAC | Upload Validation | Job Dispatch | Signed URLs | Audit Log │
└──────────────────┬───────────────────────────────────┬──────────────────┘
                   │                                   │
┌──────────────────▼───────────────┐     ┌─────────────▼──────────────────┐
│            Supabase              │     │      Processing Pipeline       │
│ Postgres + RLS + pgvector + GIN  │     │  (Docker-free local / Worker)  │
│ Auth | Private Storage | Realtime│     └─────────────┬──────────────────┘
└──────────────────────────────────┘                   │
                                                       ▼
                           ┌──────────────────────────────────────────────┐
                           │ STAGE 0: Motion Gate (OpenCV)                │
                           │ MOG2 / frame-diff skips static frames        │
                           │ Records: total_frames, motion_passed_frames  │
                           └───────────────────────────┬──────────────────┘
                                                       ▼
                           ┌──────────────────────────────────────────────┐
                           │ STAGE 1: CV + Tracking + Rules (ONNX/CPU)    │
                           │ YOLO11n + ByteTrack (temp track_id)          │
                           │ Footpoint (bottom-center) polygon check      │
                           │ Virtual tripwire direction (enter / exit)    │
                           │ Dwell-time + Hysteresis + Cooldown dedupe    │
                           └───────────────────────────┬──────────────────┘
                                                       │ (Candidate Only)
                                                       ▼
                           ┌──────────────────────────────────────────────┐
                           │ Evidence Builder (FFmpeg + Optional Blur)    │
                           │ Pre-event (-5s) + Post-event (+5s) clip      │
                           │ Annotated snapshots + Timestamped Storyboard │
                           └───────────────────────────┬──────────────────┘
                                                       ▼
                           ┌──────────────────────────────────────────────┐
                           │ STAGE 2: Cyclic LangGraph Investigation      │
                           │ Hybrid RAG (pgvector + tsvector + RRF)       │
                           │ VLM Storyboard Analysis (strict JSON)        │
                           │ Deterministic Grounding Verifier (DB checks) │
                           │ Conditional Retry (max 2) → Uncertainty Gate │
                           └───────────────────────────┬──────────────────┘
                                                       ▼
                           ┌──────────────────────────────────────────────┐
                           │ Incident + Cost Funnel + Human Review        │
                           │ Confirm / Dismiss (+ FP reason) + Audit Log  │
                           └──────────────────────────────────────────────┘
```

### Key CV & Video Engineering Rules
1. **Footpoint Check:** For restricted zones, test the bbox **bottom-center point** `((x1 + x2) / 2, y2)` inside the polygon — not the center `(cx, cy)`. Prevents false positives from overlapping heads/arms/shadows.
2. **Virtual Tripwire:** Directed line segment `(p1 -> p2)` using cross-product sign change across consecutive track footpoints to classify `entered` vs `exited`.
3. **Dwell-Time & Cooldown Deduplication:**
   - Trigger only if track stays inside zone ≥ `min_dwell_seconds` (configurable, e.g., `1.5s`).
   - Suppress duplicate incidents matching `(camera_id, rule_id, zone_id)` within `cooldown_seconds` (e.g., `30s`) using a deterministic `dedupe_key`.
4. **Hysteresis:** Require `k` consecutive missed frames before exiting a zone state to avoid bbox flicker splitting one event into two.
5. **Storyboard Construction:** Instead of sending raw video or 20 separate images to a VLM, stitch 4–6 annotated keyframes (`pre`, `entry`, `peak/dwell`, `exit/post`) into a clean grid with burned-in `mm:ss.s` timestamps and `E1..E6` evidence labels.
6. **Funnel Telemetry:** Every `video_asset` and `incident` records:
   - `total_sampled_frames`
   - `motion_passed_frames`
   - `cv_inferred_frames`
   - `detections_count`
   - `candidate_events_raw`
   - `incidents_after_dedupe`
   - `vlm_calls`
   - `estimated_cost_usd`
   - `processing_duration_ms`

---

## 5. Hybrid RAG & Cyclic LangGraph Specification

### Hybrid Search (Supabase Postgres RPC)
Combine semantic and lexical retrieval inside **one** Postgres function scoped strictly by `organization_id` and `is_active = true`:
- **Vector Search:** `pgvector` cosine distance (`embedding <=> query_embedding`) with **HNSW** index.
- **Full-Text Search:** Postgres generated `tsv` column (`to_tsvector('english', content)`) with **GIN** index — catches exact codes like `SOP-104`, `Zone B`, `22:00-06:00`.
- **Fusion:** **Reciprocal Rank Fusion (RRF)**:  
  `rrf_score = 1 / (k + rank_vector) + 1 / (k + rank_fts)` (default `k = 60`).
- **No-Match Threshold:** If best similarity/score fails threshold, explicitly return empty policy matches and instruct the report to state *"No matching organization policy was retrieved."*

### Cyclic LangGraph Workflow (Phase 6)
```text
START
  │
  ▼
load_incident ──► validate_evidence ──► retrieve_policy (Hybrid RRF)
                                               │
                                               ▼
                                      analyze_storyboard (VLM)
                                               │
                                               ▼
                                   verify_grounding (Deterministic)
                                   - Every evidence_id exists in DB?
                                   - Timestamps within clip bounds?
                                   - Cited policy_id in retrieved set?
                                   - No forbidden claims (intent/identity)?
                                               │
                         ┌─────────────────────┴─────────────────────┐
                         │ PASS / retries >= 2                       │ FAIL & retries < 2
                         ▼                                           ▼
                  finalize_report                         refine_context_and_retry
                  (if still invalid:                      - Narrow strict prompt OR
                   strip bad claims +                     - Pull extra nearby frames
                   flag uncertain)                        - Increment retry_count
                         │                                           │
                         ▼                                           └──► analyze_storyboard
                    save_result
                         │
                         ▼
                human_review_queue ──► END
```

### Strict Investigation JSON Schema
```json
{
  "event_summary": "One person entered the configured restricted zone during closed hours.",
  "observations": [
    {
      "timestamp_offset_ms": 12400,
      "description": "A person's bounding box footpoint crossed into Zone A from the north side.",
      "evidence_ids": ["evidence-uuid-1"]
    }
  ],
  "policy_matches": [
    {
      "policy_id": "policy-uuid-1",
      "policy_title": "SOP-104 After-Hours Restricted Area",
      "chunk_id": "chunk-uuid-3",
      "reason": "Rule schedule marks Zone A restricted between 22:00 and 06:00."
    }
  ],
  "uncertainties": [
    "Sampled storyboard covers only 10 seconds around the event; prior authorization cannot be determined from video."
  ],
  "grounding_status": "verified",
  "recommended_review": "human_review_required"
}
```
> Keep binary images/video **out** of LangGraph state. Pass only UUIDs, storage references, timestamps, and compact metadata.

---

## 6. Database Design — Supabase PostgreSQL

All tables use UUID PKs, UTC `timestamptz` (`created_at`, `updated_at`), explicit FKs, indexes on query columns, and **Row Level Security (RLS)** on every organization-owned table.

| Table | Purpose & Key Columns |
|---|---|
| `profiles` | `id` (FK `auth.users`), `full_name`, `avatar_url` |
| `organizations` | `id`, `name`, `slug` (unique), `retention_days` (default 30), `created_by` |
| `organization_members` | `id`, `organization_id`, `user_id`, `role` (`admin` \| `reviewer`), unique `(organization_id, user_id)` |
| `cameras` | `id`, `organization_id`, `name`, `location_label`, `source_type` (`upload` \| `demo` \| `rtsp`), `status`, `is_demo`, `credential_reference` (nullable, never plaintext) |
| `camera_zones` | `id`, `camera_id`, `organization_id`, `name`, `shape_type` (`polygon` \| `tripwire`), `coordinates` (JSONB normalized 0–1 points), `zone_type` (`restricted` \| `loading` \| `entrance`) |
| `camera_rules` | `id`, `organization_id`, `camera_id`, `zone_id` (nullable), `name`, `rule_type` (`restricted_zone_entry` \| `after_hours_presence` \| `line_crossing` \| `dwell_loitering`), `configuration` (JSONB: `min_dwell_seconds`, `cooldown_seconds`, `confidence_threshold`, `schedule_utc`, `direction`, `target_classes`), `enabled` |
| `video_assets` | `id`, `organization_id`, `camera_id`, `storage_path`, `media_type`, `file_size_bytes`, `duration_seconds`, `fps`, `width`, `height`, `is_demo`, `status` (`uploaded` \| `queued` \| `processing` \| `completed` \| `failed`), `funnel_metrics` (JSONB), `created_by` |
| **`processing_jobs`** | `id`, `organization_id`, `video_asset_id`, `job_type` (`analyze_video` \| `investigate_incident` \| `index_policy`), `status` (`queued` \| `running` \| `completed` \| `failed` \| `cancelled`), `stage` (`validating` \| `motion_gate` \| `cv_tracking` \| `rules` \| `evidence` \| `rag` \| `vlm` \| `verifying` \| `done`), `progress_pct`, `idempotency_key` (unique), `correlation_id`, `attempt_count`, `error_message`, `started_at`, `completed_at` |
| `incidents` | `id`, `organization_id`, `camera_id`, `video_asset_id`, `rule_id`, `zone_id`, `incident_type`, `severity` (`low` \| `medium` \| `high` \| `critical`), `status` (`new` \| `investigating` \| `needs_review` \| `confirmed` \| `dismissed` \| `resolved`), `dedupe_key`, `track_id`, `started_at_ms`, `ended_at_ms`, `started_at`, `ended_at`, `summary`, `confidence`, `funnel_metrics` (JSONB), `is_demo` |
| `incident_evidence` | `id`, `incident_id`, `organization_id`, `evidence_type` (`snapshot` \| `clip` \| `storyboard` \| `frame_sequence`), `storage_path`, `timestamp_offset_ms`, `is_blurred`, `metadata` (JSONB: bboxes, track_id, label) |
| `investigations` | `id`, `incident_id`, `organization_id`, `status`, `model_provider`, `model_name`, `prompt_version`, `result` (JSONB), `uncertainties` (JSONB), `grounding_status` (`verified` \| `partial` \| `failed`), `retry_count`, `input_tokens`, `output_tokens`, `latency_ms`, `estimated_cost_usd`, `started_at`, `completed_at` |
| `security_policies` | `id`, `organization_id`, `title`, `policy_code`, `content`, `version`, `is_active`, `indexing_status` |
| `policy_chunks` | `id`, `policy_id`, `organization_id`, `content`, `embedding` (`vector(N)`), `tsv` (`tsvector` generated), `chunk_index`, `metadata` (JSONB) — **HNSW** index on `embedding`, **GIN** index on `tsv` |
| `incident_reviews` | `id`, `incident_id`, `organization_id`, `reviewer_id`, `decision` (`confirmed` \| `dismissed` \| `needs_more_information`), `dismiss_reason` (nullable: `shadow_glare` \| `authorized_person` \| `wrong_zone` \| `low_confidence` \| `duplicate` \| `other`), `notes` |
| `agent_runs` | `id`, `incident_id`, `organization_id`, `workflow_name`, `status`, `node_trace` (JSONB), `input_summary` (JSONB), `output_summary` (JSONB), `retry_count`, `total_latency_ms`, `estimated_cost_usd`, `error_message`, `started_at`, `completed_at` |
| **`notifications`** | `id`, `organization_id`, `user_id` (nullable = org-wide), `incident_id`, `title`, `message`, `is_read`, `created_at` (never contains signed URLs or footage) |
| `audit_logs` | `id`, `organization_id`, `actor_user_id`, `action`, `resource_type`, `resource_id`, `metadata` (JSONB), `created_at` |
| **`eval_runs`** | `id`, `eval_type` (`cv_rules` \| `rag` \| `vlm_grounding`), `dataset_version`, `config_label`, `metrics` (JSONB), `notes`, `created_at` |

### RLS Policy Baseline
- `SELECT`: authenticated user must exist in `organization_members` for `row.organization_id`.
- `INSERT / UPDATE / DELETE` on cameras, zones, rules, policies, uploads: role = `admin`.
- `INSERT` on `incident_reviews` + status update on `incidents`: role in (`admin`, `reviewer`).
- Public demo access (if enabled): strictly read-only on rows flagged `is_demo = true` inside a dedicated Demo Organization, never mixing with real orgs.

---

## 7. Recommended Repository Structure

```text
Sentinel-AI/
├── frontend/
│   ├── app/
│   │   ├── (auth)/login/ signup/
│   │   ├── demo/                     # One-click recruiter demo (no login wall)
│   │   ├── dashboard/                # KPIs, camera health, active jobs, FP trends
│   │   ├── cameras/                  # List, detail, upload, Zone/Tripwire Canvas Drawer
│   │   ├── incidents/                # Filter list, Timeline Scrubber, Cost Funnel, Review
│   │   ├── policies/                 # CRUD, versioning, Hybrid RAG Playground
│   │   ├── benchmarks/               # Renders real eval_runs / JSON benchmark tables
│   │   └── settings/                 # Org details, members, retention, provider info
│   ├── components/
│   │   ├── canvas/                   # Interactive Polygon/Tripwire Drawer & BBox overlay
│   │   ├── video/                    # Scrubber player with incident markers
│   │   └── ui/                       # Clean reusable components
│   ├── lib/
│   │   ├── supabase/
│   │   └── api/
│   └── types/
├── backend/
│   ├── app/
│   │   ├── api/routes/               # /api/v1/{health,auth,orgs,cameras,videos,jobs,incidents,policies,eval}
│   │   ├── core/                     # config, auth, security, logging, rate_limit
│   │   ├── db/                       # Supabase client, repositories
│   │   ├── schemas/                  # Pydantic v2 contracts
│   │   ├── video/                    # probe, magic-byte validator, motion_gate, ffmpeg_clipper, storyboard
│   │   ├── vision/                   # detector base, onnx_yolo_adapter, bytetrack_adapter, privacy_blur
│   │   ├── rules/                    # footpoint, tripwire, schedule, dwell, cooldown_dedupe
│   │   ├── rag/                      # chunker, embeddings, hybrid_retriever
│   │   ├── vlm/                      # provider base, gemini/openai/mock adapters, prompts
│   │   ├── agents/                   # LangGraph state, nodes, grounding_verifier, graph
│   │   ├── services/                 # incident, notification, audit, cost_estimator
│   │   ├── workers/                  # job runner + SSE/Realtime progress emitter
│   │   └── main.py
│   ├── tests/
│   ├── Procfile                      # Native Python deployment (Docker-free)
│   ├── requirements.txt              # Buildpack dependencies for Render/Railway
│   └── pyproject.toml
├── supabase/
│   └── migrations/                   # Versioned SQL migrations + hybrid_search RPC + RLS
├── eval/
│   ├── datasets/                     # Manifests & policy QA JSON (no huge binaries in Git)
│   ├── run_cv_eval.py
│   ├── run_rag_eval.py
│   ├── run_vlm_eval.py
│   └── reports/                      # Generated markdown/JSON benchmark outputs
├── sample_data/                      # Small licensed/synthetic demo clips + sample SOPs
├── docs/
│   ├── adr/                          # Architecture Decision Records
│   ├── architecture.md
│   └── demo_script.md
├── .env.example
├── .gitignore
├── README.md
└── skill.md
```

---

## 8. Backend API Surface (`/api/v1`)

- **System:** `GET /health`, `GET /me`
- **Organizations:** `GET /organizations`, `POST /organizations`, `GET /organizations/{org_id}/members`
- **Cameras, Zones & Rules:**
  - `GET|POST /cameras`, `GET|PATCH|DELETE /cameras/{camera_id}`
  - `GET|POST /cameras/{camera_id}/zones`, `DELETE /cameras/{camera_id}/zones/{zone_id}`
  - `GET|POST /cameras/{camera_id}/rules`, `PATCH|DELETE /cameras/{camera_id}/rules/{rule_id}`
- **Videos & Jobs:**
  - `POST /videos/upload-url`, `POST /videos/{video_id}/complete`
  - `POST /videos/{video_id}/analyze` (supports `Idempotency-Key` header)
  - `GET /videos/{video_id}`, `GET /jobs/{job_id}`
  - `GET /jobs/{job_id}/stream` (**SSE** live stage updates)
  - `POST /jobs/{job_id}/cancel`
- **Incidents & Reviews:**
  - `GET /incidents` (filters: status, severity, camera, rule, date, demo; paginated)
  - `GET /incidents/{incident_id}`, `GET /incidents/{incident_id}/evidence` (short-lived signed URLs)
  - `POST /incidents/{incident_id}/investigate`
  - `POST /incidents/{incident_id}/review` (confirm/dismiss + `dismiss_reason`)
  - `GET /analytics/false-positives` (summary + rule-tuning suggestions)
- **Policies & RAG:**
  - `GET|POST /policies`, `GET|PATCH /policies/{policy_id}`
  - `POST /policies/{policy_id}/index`
  - `POST /policies/search-test` (debug/playground comparing vector vs FTS vs RRF scores)
- **Notifications & Benchmarks:**
  - `GET /notifications`, `POST /notifications/{id}/read`
  - `GET /eval/runs` (latest benchmark results for UI)

---

## 9. Phase-Wise Implementation Roadmap

> **Golden Rule:** Never start Phase `N+1` until Phase `N` Exit Criteria pass and are committed to Git.

### Phase 0 — Repo Audit, Architecture & Tooling Setup
**Objective:** Establish clean folder structure, docs, env templates, and confirm local Docker-free setup.
- **Deliverables:**
  - Create monorepo skeleton (`frontend/`, `backend/`, `supabase/migrations/`, `eval/`, `sample_data/`, `docs/adr/`).
  - Write `.env.example` (frontend + backend), `.gitignore`, and starter `README.md`.
  - Write 3 short ADRs in `docs/adr/`:
    1. `001-cascade-pipeline.md` (why motion gate + ONNX + storyboard VLM)
    2. `002-hybrid-rag.md` (why `pgvector` + `tsvector` + RRF over vector-only)
    3. `003-privacy-no-facial-rec.md` (why footpoint/track_id + optional blur)
- **Exit Criteria:** Clean repo tree committed; Python venv & Node versions confirmed; no secrets committed.
- **Commit:** `chore: scaffold SentinelAI structure, env templates, and ADRs`

---

### Phase 1 — Foundation: FastAPI, Next.js, Supabase Auth & RLS
**Objective:** Working authenticated shell with proven 2-organization RLS isolation.
- **DB Migration (`001_foundation.sql`):** `profiles`, `organizations`, `organization_members` (`admin`/`reviewer`), `audit_logs`, triggers, and RLS policies.
- **Backend:**
  - Config validation via Pydantic Settings (fail loudly on missing required env vars).
  - Structured JSON logger with `correlation_id` middleware.
  - Supabase JWT verification dependency + `require_org_role()` helper.
  - `GET /api/v1/health`, `GET /api/v1/me`, `GET|POST /api/v1/organizations`.
- **Frontend:**
  - Next.js App Router + Tailwind shell, navigation sidebar (Dashboard, Cameras, Incidents, Policies, Benchmarks, Settings).
  - Supabase Auth sign-up/sign-in/sign-out + protected route middleware.
- **Tests:**
  - Auth token validation (valid / missing / expired).
  - RLS cross-org isolation test with **User A (Org A)** and **User B (Org B)** asserting zero cross-read/write.
- **Exit Criteria:** User signs in, creates/views only their own org; cross-org test fails closed; frontend builds cleanly.
- **Commit:** `feat(phase-1): add auth, org model, RLS isolation, and app shell`
- **Resume Hook:** Multi-tenant RBAC + verified PostgreSQL Row Level Security.

---

### Phase 2 — Cameras, Secure Video Upload & Job Tracker
**Objective:** Register cameras, securely upload MP4/WebM clips to private storage, validate metadata, and track jobs live.
- **DB Migration (`002_cameras_videos_jobs.sql`):** `cameras`, `camera_zones`, `camera_rules`, `video_assets`, `processing_jobs` (with `idempotency_key`, `stage`, `progress_pct`).
- **Backend:**
  - Camera, Zone, and Rule CRUD endpoints with org/role authorization.
  - Private bucket `incident-evidence` signed upload URL + `complete` endpoint.
  - **Upload Security:** validate file extension, **magic bytes**, max file size, max duration, and extract `fps`/`width`/`height`/`duration` via `ffprobe` safely.
  - Basic rate limiter on upload/analyze endpoints.
  - `GET /api/v1/jobs/{job_id}/stream` (SSE endpoint emitting stage updates).
- **Frontend:**
  - Cameras list & detail page + upload clip UI with progress/error/retry states.
  - **Interactive Polygon Zone & Virtual Tripwire Drawer** (HTML5 Canvas over extracted video thumbnail frame; saves normalized `0..1` coordinates).
- **Tests:**
  - Invalid file type / fake `.mp4` magic bytes rejected.
  - Cross-org camera/zone access denied.
  - Duplicate `Idempotency-Key` returns existing job instead of creating duplicate.
- **Exit Criteria:** Admin uploads a real sample clip, draws a restricted polygon zone on its frame, saves a rule, and sees validated metadata + live job status.
- **Commit:** `feat(phase-2): camera CRUD, secure upload, job tracking, and zone drawer`
- **Resume Hook:** Secure media ingestion pipeline with interactive canvas zone authoring and SSE progress streaming.

---

### Phase 3 — 3-Stage CV Pipeline (Stage 0 + Stage 1 + Evidence Builder)
**Objective:** Turn an uploaded clip into reproducible, deduplicated incidents with timestamped evidence and funnel metrics.
- **DB Migration (`003_incidents_evidence.sql`):** `incidents` (with `dedupe_key`, `funnel_metrics`, `is_demo`), `incident_evidence`, `notifications`.
- **Backend (`video/`, `vision/`, `rules/`):**
  - **Stage 0 — Motion Gate (`video/motion_gate.py`):** OpenCV MOG2/frame-diff filter preserving frame timestamp offsets; counts `total_sampled_frames` vs `motion_passed_frames`.
  - **Stage 1 — Detector Adapter (`vision/`):** Abstract `BaseDetector` + **ONNX Runtime YOLO11n/YOLOv8n** CPU adapter (plus a clearly labeled deterministic mock adapter for fast CI unit tests).
  - **Tracking (`vision/bytetrack_adapter.py`):** Lightweight ByteTrack adapter assigning temporary `track_id` across frames.
  - **Rule Engine (`rules/`):**
    - **Footpoint (`bottom-center`)** polygon containment.
    - **Virtual Tripwire** cross-product direction (`entered` / `exited`).
    - UTC schedule/after-hours check.
    - **Dwell-time + Hysteresis + Cooldown deduplication** (`dedupe_key`).
  - **Evidence Builder (`video/ffmpeg_clipper.py`, `video/storyboard.py`):**
    - Extract pre-event (`-5s`) to post-event (`+5s`) MP4 clip via safe FFmpeg subprocess args.
    - Generate annotated snapshot(s) + **labeled storyboard grid** (`E1..E6`, burned-in `mm:ss.s` timestamps).
    - Optional **privacy auto-blur** hook (`vision/privacy_blur.py`) configurable per org/camera.
    - Upload private evidence artifacts & insert `incident_evidence` + in-app `notifications`.
  - Save full `funnel_metrics` onto both `video_assets` and `incidents`.
- **Tests:**
  - Footpoint vs center edge-case unit test.
  - Tripwire direction test (`in` vs `out`).
  - Cooldown/dwell deduplication test (one walking track → 1 incident, not 20).
  - Motion gate skips static video frames accurately.
  - Storyboard image dimensions/timestamp labels generated properly.
- **Exit Criteria:** Running analysis on a sample clip in `sample_data/` produces **1 deduplicated incident**, annotated snapshot, trimmed clip, storyboard, and real funnel metrics.
- **Commit:** `feat(phase-3): 3-stage motion-gated CV pipeline with ByteTrack and evidence builder`
- **Resume Hook:** Built motion-gated ONNX+ByteTrack cascade pipeline with footpoint/tripwire rules and cooldown deduplication, cutting CV inference calls by X%.

---

### Phase 4 — Operations Dashboard, Timeline Scrubber & Human Review
**Objective:** Complete the end-to-end upload-to-human-review workflow with recruiter-grade UX.
- **DB Migration (`004_reviews.sql`):** `incident_reviews` (with structured `dismiss_reason`).
- **Backend:**
  - `GET /incidents` (paginated + filtered), `GET /incidents/{id}`, `GET /incidents/{id}/evidence` (short-lived signed URLs only).
  - `POST /incidents/{id}/review` + `audit_logs` write.
  - `GET /analytics/false-positives` returning precision/dismiss breakdown + simple rule-tuning hint (e.g., *"3 of 4 dismissals were `shadow_glare` below 0.55 confidence — consider raising threshold to 0.65."*).
- **Frontend:**
  - **Incident Detail Page:**
    - **Video Player with Event Timeline Scrubber** (colored incident markers on seekbar + synced bbox overlay toggle).
    - Evidence gallery (snapshot, trimmed clip, storyboard) clearly labeled if blurred or demo.
    - **Pipeline Cost & Funnel Card** (`sampled → motion-skipped → YOLO → deduped → VLM cost`).
    - Human Review panel (Confirm / Dismiss + reason dropdown + notes) + immutable Audit Timeline.
  - **Dashboard Overview:** KPI cards, active job progress, recent incidents, FP trend & tuning hint.
  - **One-Click "Try Demo" (`/demo`):** Read-only showcase pre-seeded with clearly labeled synthetic/demo clips so recruiters experience value in **<15 seconds** with zero login friction.
- **Tests:**
  - Reviewer cannot mutate org/members; viewer/unauth cannot read private signed URLs.
  - Confirm/Dismiss creates `incident_reviews` + `audit_logs` entries.
  - Frontend tests for filters, empty/error states, and review form.
- **Exit Criteria:** Full user flow works E2E from upload → live progress → incident timeline → human confirm/dismiss → audit log; `/demo` works cleanly without login.
- **Commit:** `feat(phase-4): incident dashboard, timeline scrubber, funnel UI, review flow, and demo mode`
- **Resume Hook:** Shipped operations triage UI with interactive timeline scrubber, cost-funnel observability, FP feedback analytics, and zero-login demo mode.

---

### Phase 5 — Hybrid RAG (`pgvector` + `tsvector` + RRF) & VLM Adapter
**Objective:** Ground incident investigations in the organization's real security SOPs and visible storyboard frames.
- **DB Migration (`005_hybrid_rag.sql`):** `security_policies`, `policy_chunks` (`embedding vector(N)`, generated `tsv tsvector`), HNSW + GIN indexes, and Postgres RPC `match_policy_chunks_hybrid(query_text, query_embedding, org_id, match_count, rrf_k)` filtering by `organization_id` and `is_active = true`.
- **Backend:**
  - Policy ingestion, semantic/section-aware chunking, embedding provider adapter, indexing job.
  - `rag/hybrid_retriever.py`: returns ranked chunks with `vector_rank`, `fts_rank`, `rrf_score`, plus comparison endpoint `/policies/search-test`.
  - `vlm/`: replaceable VLM adapter (e.g., Gemini / OpenAI / local Ollama-compatible / deterministic mock for CI) accepting **storyboard image + compact metadata** and returning strict Pydantic JSON.
  - Token usage, latency, `prompt_version`, and `estimated_cost_usd` tracked in `investigations`.
- **Frontend:**
  - Policies page: upload/create SOP, version indicator, indexing status, and **Hybrid Search Playground** showing side-by-side Vector vs Full-Text vs RRF rankings.
- **Tests:**
  - Cross-org policy retrieval returns **0** foreign chunks.
  - Exact keyword SOP code (`SOP-104`) ranks #1 in Hybrid RRF even when vector similarity is weak.
  - Malformed VLM JSON is rejected gracefully without crashing.
  - No-policy scenario explicitly returns `"no matching policy retrieved"`.
- **Exit Criteria:** Calling `POST /incidents/{id}/investigate` persists a structured, policy-referenced, cost-tracked investigation report.
- **Commit:** `feat(phase-5): hybrid pgvector+tsvector RRF RAG and replaceable VLM storyboard adapter`
- **Resume Hook:** Implemented tenant-isolated Hybrid Search RAG (HNSW + GIN + RRF) and cost-tracked structured VLM analysis over keyframe storyboards.

---

### Phase 6 — Cyclic LangGraph Workflow & Deterministic Grounding Verifier
**Objective:** Replace linear investigation call with an observable, self-checking, conditional LangGraph workflow.
- **DB Migration (`006_agent_runs.sql`):** `agent_runs`, update `investigations` (`grounding_status`, `retry_count`).
- **Backend (`agents/`):**
  - Typed `InvestigationState` (UUIDs & compact metadata only — zero raw video bytes).
  - Nodes: `load_incident`, `validate_evidence`, `retrieve_policy`, `analyze_storyboard`, `verify_grounding`, `refine_context_and_retry`, `finalize_report`, `save_result`, `human_review_queue`.
  - **Deterministic Grounding Verifier (`agents/grounding_verifier.py`):**
    - Every cited `evidence_id` exists in `incident_evidence` for this incident.
    - Every `timestamp_offset_ms` is within `[0, duration_ms]`.
    - Every cited `policy_id`/`chunk_id` was actually in `policy_chunks` returned by RAG.
    - Blocks prohibited phrasing (named identification, criminal-intent assertions).
  - **Conditional Edge:** On verification failure and `retry_count < 2`, route to `refine_context_and_retry` (stricter prompt + additional neighboring frame if available). After max retries, strip unsupported claims and downgrade `grounding_status` to `partial`/`failed` with `human_review_required`.
  - Record full `node_trace` + latency + cost into `agent_runs` (optional Langfuse hook behind env config).
- **Frontend:**
  - Investigation Panel on Incident Detail page: shows **Grounded / Partial / Uncertain** badge, clickable cited evidence chips (jumps video scrubber!), matched policy excerpts, explicit uncertainties, and expandable **Agent Execution Trace** (retry count, node latencies).
- **Tests:**
  - Forced hallucinated `evidence_id` triggers retry branch and gets stripped/flagged if persistent.
  - Out-of-bounds timestamp fails deterministic check.
  - Retries strictly cap at `2` (no infinite loop).
  - `agent_runs` persists trace for both success and fallback paths.
- **Exit Criteria:** Investigation workflow is repeatable, bounded, verified deterministically, and visually inspectable.
- **Commit:** `feat(phase-6): cyclic LangGraph investigation workflow with deterministic grounding checks`
- **Resume Hook:** Engineered self-checking cyclic LangGraph pipeline with deterministic evidence/timestamp verification, eliminating ungrounded claims before human review.

---

### Phase 7 — Evaluation Harness (`eval/`) & Benchmarks Dashboard
**Objective:** Generate **honest, reproducible, quantified metrics** that anchor your resume bullets and README.
- **DB Migration (`007_eval_runs.sql`):** `eval_runs`.
- **Evaluation Scripts (`eval/`):**
  1. `run_cv_eval.py`: 15–30 labeled short clips (public/synthetic; store manifests + download/synthetic generator script). Compare:
     - **Baseline:** Naive bbox-center rule (no ByteTrack, no dwell/cooldown)
     - **SentinelAI:** Motion Gate + ONNX YOLO + ByteTrack + Footpoint + Dwell/Cooldown
     - **Metrics:** Precision, Recall, F1, FP/camera-hour, Frames Skipped %, Throughput FPS, p95 Latency.
  2. `run_rag_eval.py`: 15–20 policy QA pairs (mix of conceptual + exact SOP codes/hours). Compare:
     - **Baseline:** Vector-only `pgvector`
     - **SentinelAI:** Hybrid `pgvector` + `tsvector` + RRF
     - **Metrics:** `Recall@3`, `Precision@3`, `MRR`, Cross-org Leakage (`0%`).
  3. `run_vlm_eval.py`: Labeled candidate incidents (including tricky edge cases/adversarial missing-evidence cases). Compare:
     - **Baseline:** Raw single-pass VLM prompt
     - **SentinelAI:** Storyboard + Hybrid RAG + Cyclic LangGraph Grounding Verifier
     - **Metrics:** Citation Grounding Rate %, Unsupported Claim Rate %, Avg Tokens, Avg Cost/Incident ($), Latency.
- **Output:** Export JSON + Markdown tables to `eval/reports/` and optionally sync to `eval_runs` table to display on `/benchmarks` page in Next.js.
- **Exit Criteria:** All 3 eval scripts run cleanly from CLI and produce reproducible tables copied into `README.md` (with exact command + dataset note).
- **Commit:** `feat(phase-7): add reproducible CV, Hybrid RAG, and VLM grounding evaluation suite`
- **Resume Hook:** Quantified benchmark results (zero fabricated numbers!) across CV accuracy, RAG retrieval, grounding rate, and cost savings.

---

### Phase 8 — Split Deployment, Hardening & Portfolio Packaging
**Objective:** Live recruiter-ready URL, security checklist, demo video, and crisp GitHub README.
- **Split Deployment Architecture:**
  - **Frontend (Next.js):** Vercel (`NEXT_PUBLIC_API_BASE_URL` pointing to backend URL).
  - **Backend + Worker (FastAPI + ONNX Runtime):** Native Python buildpack (`backend/Procfile` + `backend/requirements.txt`) deployed on Render / Railway / Koyeb — zero Docker required (with `/api/v1/health` + clear cold-start handling).
  - **Data Layer:** Hosted Supabase (migrations applied, RLS verified, private bucket + demo seed loaded).
- **Security & Hardening Checklist:**
  - Enforce CORS allowlist, HTTPS, rate limits, upload size/duration caps, signed URL TTL (≤15 min).
  - Verify retention deletion script / manual delete removes both DB rows and Storage objects.
  - Run `ruff` / `mypy` / `pytest` / `tsc` / `next build` / dependency audit.
- **Optional Stretch Goals (Only After Deployment Works!):**
  - Live RTSP server-side worker adapter.
  - Redis + Celery distributed worker backend.
  - Langfuse live tracing dashboard screenshot.
- **Portfolio Packaging:**
  - 60–90 sec crisp demo GIF/video at top of `README.md` following `docs/demo_script.md`.
  - Clean Mermaid architecture diagram + Cascade Funnel visual + **Measured Benchmark Table**.
  - **"Try Live Demo"** button linking directly to `/demo`.
  - Final honest **Resume Bullet Template** filled strictly with real outputs from `eval/reports/`.
- **Exit Criteria:** Public live URL works end-to-end (including `/demo` with no login), README is recruiter-ready, and full test suite passes.
- **Commit:** `chore(phase-8): native Python deployment config, security hardening, and portfolio README`

---

## 10. Environment Variables Template

### Frontend (`frontend/.env.local`)
```env
NEXT_PUBLIC_SUPABASE_URL=
NEXT_PUBLIC_SUPABASE_ANON_KEY=
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
NEXT_PUBLIC_DEMO_ORG_SLUG=sentinelai-demo
```

### Backend (`backend/.env`)
```env
APP_ENV=development
API_PREFIX=/api/v1
CORS_ORIGINS=http://localhost:3000

SUPABASE_URL=
SUPABASE_ANON_KEY=
SUPABASE_SERVICE_ROLE_KEY=
SUPABASE_STORAGE_BUCKET=incident-evidence
DATABASE_URL=

# CV & Video
VISION_PROVIDER=onnx_yolo          # onnx_yolo | mock
VISION_MODEL_PATH=./models/yolo11n.onnx
FRAME_SAMPLE_FPS=2.0
MOTION_GATE_ENABLED=true
PRIVACY_BLUR_ENABLED=false
MAX_UPLOAD_MB=50
MAX_VIDEO_DURATION_SEC=180

# VLM & Embeddings (replaceable)
VLM_PROVIDER=gemini                # gemini | openai | mock
VLM_MODEL_NAME=
VLM_API_KEY=
EMBEDDING_PROVIDER=
EMBEDDING_MODEL=
EMBEDDING_API_KEY=

# Optional Observability & Stretch
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_HOST=
REDIS_URL=
```

---

## 11. Definition of Done (Every Feature)

A feature is complete **only** when:
1. End-to-end behavior works with real API + DB state (not static mock UI unless explicitly flagged `is_demo`).
2. Server-side validation, auth, org membership, and role checks exist.
3. SQL migrations + RLS policies are committed to Git.
4. Loading, empty, error, and retry states are handled in UI.
5. Focused automated tests cover success, failure, and authorization paths.
6. Logs include `correlation_id` / `job_id` and expose **zero** secrets, tokens, or private URLs.
7. Exact test/build outputs are reported and documentation is updated.

---

## 12. Resume Bullet Template (Fill ONLY with Real `eval/` Numbers!)

Once Phase 7 finishes, convert measured `eval/reports/` outputs into 3 crisp bullets:

- *Engineered **SentinelAI**, a multi-tenant video intelligence platform (Next.js, FastAPI, Supabase RLS, ONNX YOLO11n, ByteTrack) using a **3-stage motion-gated cascade** that skipped **[X]%** of static frames and reduced VLM calls to **1 per deduplicated incident** (~**\$[Y]** / incident).*
- *Reduced false positives by **[X]%** (from **[A]** to **[B]** FP/camera-hour) on a **[N]**-clip evaluation suite by implementing **footpoint polygon checks, directional tripwires, and dwell-time/cooldown deduplication** with FFmpeg pre/post-event evidence trimming.*
- *Built a **Hybrid Search RAG** engine (`pgvector` HNSW + Postgres `tsvector` GIN + RRF, **Recall@3: [X]%**) and a **cyclic LangGraph** workflow with deterministic grounding verification, raising evidence-citation accuracy from **[A]%** to **[B]%** while enforcing strict tenant isolation.*
