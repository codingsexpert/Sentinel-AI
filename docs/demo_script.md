# SentinelAI — 60–90 Second Recruiter Demo Script

Use this script when recording your GitHub README GIF/video walkthrough:

1. **0:00–0:10 — Home Page (`/`):**
   Show the crisp tagline and the 3 pillars: *3-Stage Cascade*, *Hybrid Search RAG*, and *Deterministic Grounding*. Click **Try Demo Mode**.
2. **0:10–0:30 — Demo Incident (`/demo`):**
   - Point out the explicit **`DEMO DATA · is_demo=true`** badge.
   - Scrub the **Event Timeline Scrubber** across `E1 → E2 → E3 → E4` and toggle the **Overlay** on/off to show the footpoint dot inside the polygon.
   - Highlight the **3-Stage Cascade Funnel Card** (frames skipped, deduped incidents, 1 VLM call, estimated cost).
3. **0:30–0:50 — Interactive Zone Drawer (`/cameras`):**
   - Switch between **Polygon Zone** and **Virtual Tripwire**, draw a zone on the canvas, show live normalized `0..1` JSON coordinates.
   - Mention client + server **magic-byte validation** (`ftyp`/`EBML`).
4. **0:50–1:05 — Hybrid RAG Playground (`/policies`):**
   - Search `SOP-104 restricted zone 22:00` and toggle `Vector` vs `Full-text` vs `Hybrid (RRF k=60)`.
5. **1:05–1:25 — Reproducible Benchmarks (`/benchmarks`):**
   - Show the **CV Cascade**, **Hybrid RAG**, and **VLM Grounding Verifier** tables generated directly by `eval/run_*.py` (honestly noting `synthetic-v1`).
6. **1:25–1:30 — Human Review & Audit Trail:**
   - Click **Dismiss** with a reason (`shadow_glare`) or **Confirm** in `/demo` and show the timestamped audit entry appended immediately.
