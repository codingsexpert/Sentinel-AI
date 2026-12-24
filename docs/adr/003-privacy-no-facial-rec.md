# ADR 003: Privacy-by-Design — No Facial Recognition or Intent Inference

- **Status:** Accepted
- **Date:** 2026-12-24

## Context
Security video frequently contains sensitive personal information. Misusing AI to infer identity, demographics, emotion, or criminal intent creates severe ethical, legal, and reliability risks.

## Decision
- Explicitly forbid facial recognition, identity matching, emotion/demographic profiling, and automated enforcement actions.
- Use **temporary anonymous `track_id`s** within a clip (technical IDs, never personal identities) and **footpoint (`bottom-center`)** bounding-box coordinates for zone checks.
- Provide an optional **privacy auto-blur** step for stored snapshots/clips.
- Require every VLM output to describe only **directly visible evidence**, flag uncertainties, pass deterministic `evidence_id`/timestamp verification, and route to **human review**.

## Consequences
- **Positive:** Aligns with responsible AI standards, reduces liability, and keeps the system honest about what computer vision and VLMs can actually establish.
- **Trade-off:** SentinelAI functions strictly as an evidence-backed decision-support and incident-triage system rather than an autonomous identity or enforcement tool.
