"use client";

import { useState } from "react";
import { CheckCircle2, XCircle, AlertTriangle, FileText } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { PipelineFunnelCard } from "@/components/PipelineFunnelCard";
import { IncidentScrubber, type ScrubberMarker } from "@/components/video/IncidentScrubber";

const DEMO_MARKERS: ScrubberMarker[] = [
  { id: "e1", label: "Pre-Event", timeMs: 6000, severity: "low" },
  { id: "e2", label: "Entry", timeMs: 8200, severity: "medium" },
  { id: "e3", label: "Peak Dwell", timeMs: 11400, severity: "high" },
  { id: "e4", label: "Post-Event", timeMs: 15000, severity: "low" },
];

const DEMO_FUNNEL = {
  total_sampled_frames: 60,
  motion_passed_frames: 14,
  motion_skipped_frames: 46,
  cv_inferred_frames: 14,
  candidate_events_raw: 9,
  incidents_after_dedupe: 1,
  vlm_calls: 1,
  estimated_cost_usd: 0.0018,
};

const DISMISS_REASONS = [
  { value: "shadow_glare", label: "Shadow / Glare" },
  { value: "authorized_person", label: "Authorized Person" },
  { value: "wrong_zone", label: "Wrong Zone Alignment" },
  { value: "low_confidence", label: "Low Confidence" },
  { value: "duplicate", label: "Duplicate Event" },
];

const STATUS_BADGE: Record<"pending" | "confirmed" | "dismissed", { label: string; cls: string }> = {
  pending: {
    label: "Pending Review",
    cls: "border-severity-medium/40 bg-severity-medium/10 text-severity-medium",
  },
  confirmed: {
    label: "Confirmed",
    cls: "border-ok/40 bg-ok/10 text-ok",
  },
  dismissed: {
    label: "Dismissed",
    cls: "border-severity-critical/40 bg-severity-critical/10 text-severity-critical",
  },
};

export default function DemoPage() {
  const [seekMs, setSeekMs] = useState(11400);
  const [decision, setDecision] = useState<"pending" | "confirmed" | "dismissed">("pending");
  const [dismissReason, setDismissReason] = useState("shadow_glare");
  const [audit, setAudit] = useState<string[]>([
    "00:08.2 — Candidate created (Track #1 inside Restricted Bay A, dwell 3.2s)",
    "00:11.4 — Storyboard generated (1 VLM call, matched SOP-104)",
  ]);

  function handleDecision(next: "confirmed" | "dismissed") {
    setDecision(next);
    const reasonLabel =
      DISMISS_REASONS.find((r) => r.value === dismissReason)?.label ?? dismissReason;
    const label =
      next === "confirmed"
        ? "Reviewer confirmed incident."
        : `Reviewer dismissed incident (${reasonLabel}).`;
    setAudit((prev) => [...prev, `${new Date().toISOString().slice(11, 19)} UTC — ${label}`]);
  }

  const badge = STATUS_BADGE[decision];

  return (
    <AppShell
      title="Interactive Demo"
      subtitle="Illustrative warehouse scenario with timeline scrubber, efficiency funnel, and review workflow"
    >
      <div className="mb-5 flex items-start gap-2.5 rounded-lg border border-severity-medium/40 bg-severity-medium/10 px-4 py-3 text-xs text-severity-medium">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
        <span>
          <strong>Demo Walkthrough:</strong> Sample data demonstrating SentinelAI&apos;s evidence
          timeline, policy citations, and human review flow — not a live CCTV detection.
        </span>
      </div>

      <div className="grid gap-6 xl:grid-cols-[1fr_360px]">
        <div className="space-y-6">
          <IncidentScrubber
            durationMs={24000}
            markers={DEMO_MARKERS}
            selectedMs={seekMs}
            onSeek={setSeekMs}
            isDemo
          />

          <div className="rounded-lg border border-border bg-surface p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="flex items-center gap-2 text-sm font-semibold">
                <FileText className="h-4 w-4 text-accent" aria-hidden="true" />
                Grounded Investigation Summary
              </h2>
              <span className="rounded-full border border-ok/30 bg-ok/10 px-2.5 py-0.5 text-[11px] font-medium text-ok">
                Citations Verified
              </span>
            </div>

            <p className="mt-3 text-sm leading-relaxed text-ink">
              A tracked person (anonymous <strong>Track #1</strong>) crossed into{" "}
              <strong>Restricted Bay A</strong> and remained inside for 3.2 seconds during
              configured closed hours. No identity or intent is inferred.
            </p>

            <div className="mt-4 flex flex-wrap gap-2">
              {DEMO_MARKERS.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setSeekMs(m.timeMs)}
                  className="rounded-md border border-accent/35 bg-accent/10 px-2.5 py-1 text-[11px] font-medium text-blue-300 transition-colors hover:bg-accent/20"
                >
                  Jump to {m.label}
                </button>
              ))}
            </div>

            <div className="mt-4 rounded-md border border-border bg-canvas p-3.5 text-xs">
              <p className="text-[11px] font-medium uppercase tracking-wider text-inkMuted">
                Matched Policy
              </p>
              <p className="mt-1 font-semibold text-ink">
                SOP-104 · After-Hours Restricted Area Protocol
              </p>
              <p className="mt-1 leading-relaxed text-inkMuted">
                Zone A is restricted between 22:00–06:00 UTC. Escalate candidate events to a human
                reviewer before taking action.
              </p>
            </div>
          </div>
        </div>

        <aside className="space-y-4">
          <PipelineFunnelCard metrics={DEMO_FUNNEL} />

          <div className="rounded-lg border border-border bg-surface p-4">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-inkMuted">
                Human Review
              </h3>
              <span className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${badge.cls}`}>
                {badge.label}
              </span>
            </div>

            <div className="mt-3">
              <label className="block text-[11px] text-inkMuted" htmlFor="dismiss-reason">
                Dismiss reason (improves rule tuning)
              </label>
              <select
                id="dismiss-reason"
                value={dismissReason}
                onChange={(e) => setDismissReason(e.target.value)}
                className="mt-1 w-full rounded-md border border-border bg-canvas px-2.5 py-1.5 text-xs outline-none focus:border-accent"
              >
                {DISMISS_REASONS.map((r) => (
                  <option key={r.value} value={r.value}>
                    {r.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="mt-3 flex gap-2">
              <button
                type="button"
                onClick={() => handleDecision("confirmed")}
                className={`inline-flex flex-1 items-center justify-center gap-1.5 rounded-md px-3 py-2 text-xs font-semibold transition-opacity ${
                  decision === "confirmed"
                    ? "bg-ok text-canvas ring-2 ring-ok/40"
                    : "bg-ok/90 text-canvas hover:opacity-90"
                }`}
              >
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                Confirm
              </button>
              <button
                type="button"
                onClick={() => handleDecision("dismissed")}
                className={`inline-flex flex-1 items-center justify-center gap-1.5 rounded-md border px-3 py-2 text-xs font-semibold transition-colors ${
                  decision === "dismissed"
                    ? "border-severity-critical bg-severity-critical/25 text-severity-critical"
                    : "border-severity-critical/40 bg-severity-critical/10 text-severity-critical hover:bg-severity-critical/20"
                }`}
              >
                <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                Dismiss
              </button>
            </div>
          </div>

          <div className="rounded-lg border border-border bg-surface p-4">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-inkMuted">
              Audit Trail
            </h3>
            <ul className="mt-2.5 space-y-2 font-mono text-[11px] text-inkMuted">
              {audit.map((entry, idx) => (
                <li key={idx} className="rounded-md border border-border/60 bg-canvas px-2.5 py-2 leading-relaxed">
                  {entry}
                </li>
              ))}
            </ul>
          </div>
        </aside>
      </div>
    </AppShell>
  );
}
