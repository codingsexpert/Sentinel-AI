"use client";

import { useState } from "react";
import { CheckCircle2, XCircle, AlertTriangle, FileText } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { PipelineFunnelCard } from "@/components/PipelineFunnelCard";
import { IncidentScrubber, type ScrubberMarker } from "@/components/video/IncidentScrubber";

const DEMO_MARKERS: ScrubberMarker[] = [
  { id: "e1", label: "E1 pre_event", timeMs: 6000, severity: "low" },
  { id: "e2", label: "E2 entry", timeMs: 8200, severity: "medium" },
  { id: "e3", label: "E3 peak_dwell", timeMs: 11400, severity: "high" },
  { id: "e4", label: "E4 post_event", timeMs: 15000, severity: "low" },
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

export default function DemoPage() {
  const [seekMs, setSeekMs] = useState(11400);
  const [decision, setDecision] = useState<"pending" | "confirmed" | "dismissed">("pending");
  const [dismissReason, setDismissReason] = useState("shadow_glare");
  const [audit, setAudit] = useState<string[]>([
    "00:08.2 — Candidate emitted (track_id=1, footpoint inside Restricted Bay A, dwell=3.2s)",
    "00:11.4 — Storyboard E1..E4 generated (1 VLM call, Hybrid RRF matched SOP-104)",
  ]);

  function handleDecision(next: "confirmed" | "dismissed") {
    setDecision(next);
    const label =
      next === "confirmed"
        ? "Human reviewer CONFIRMED incident."
        : `Human reviewer DISMISSED incident (reason: ${dismissReason}).`;
    setAudit((prev) => [...prev, `${new Date().toISOString().slice(11, 19)}Z — ${label}`]);
  }

  return (
    <AppShell
      title="Interactive Demo Walkthrough"
      subtitle="Zero-login recruiter preview using explicitly labeled synthetic scenario data"
    >
      <div className="mb-5 flex flex-wrap items-center gap-2 rounded-lg border border-severity-medium/40 bg-severity-medium/10 px-4 py-2.5 text-xs text-severity-medium">
        <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
        <span>
          <strong>SYNTHETIC DEMO MODE (`is_demo=true`):</strong> Illustrative warehouse scenario
          demonstrating SentinelAI&apos;s timeline scrubber, cost funnel, grounding citations, and
          human review flow. Not a live CCTV detection.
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
                Grounded Investigation Summary (Sample)
              </h2>
              <span className="rounded-full border border-ok/30 bg-ok/10 px-2.5 py-0.5 font-mono text-[11px] text-ok">
                grounding_status: verified
              </span>
            </div>

            <p className="mt-3 text-sm leading-relaxed text-ink">
              A tracked person (anonymous{" "}
              <code className="rounded bg-surfaceAlt px-1 py-0.5 font-mono text-xs">track_id=1</code>
              ) crossed into <strong>Restricted Bay A</strong> and remained inside for 3.2s during
              configured closed hours. No identity or intent is inferred.
            </p>

            <div className="mt-4 flex flex-wrap gap-2">
              {DEMO_MARKERS.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setSeekMs(m.timeMs)}
                  className="rounded border border-accent/40 bg-accent/10 px-2 py-1 font-mono text-[11px] text-blue-300 hover:bg-accent/20"
                >
                  Jump {m.label}
                </button>
              ))}
            </div>

            <div className="mt-4 rounded-md border border-border bg-canvas p-3 text-xs">
              <p className="font-mono text-[11px] text-inkMuted">MATCHED POLICY (Hybrid RRF)</p>
              <p className="mt-1 font-medium">SOP-104 · After-Hours Restricted Area Protocol</p>
              <p className="mt-0.5 text-inkMuted">
                Zone A is marked restricted between 22:00–06:00 UTC. Escalate candidate events to a
                human reviewer before taking action.
              </p>
            </div>
          </div>
        </div>

        <aside className="space-y-4">
          <PipelineFunnelCard metrics={DEMO_FUNNEL} />

          <div className="rounded-lg border border-border bg-surface p-4">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-inkMuted">
              Human Review Decision
            </h3>
            <p className="mt-1 text-xs text-inkMuted">
              Current status:{" "}
              <strong className="font-mono text-ink">{decision}</strong>
            </p>

            <div className="mt-3">
              <label className="block text-[11px] text-inkMuted" htmlFor="dismiss-reason">
                Dismiss reason (used for FP tuning hints)
              </label>
              <select
                id="dismiss-reason"
                value={dismissReason}
                onChange={(e) => setDismissReason(e.target.value)}
                className="mt-1 w-full rounded-md border border-border bg-canvas px-2.5 py-1.5 text-xs outline-none focus:border-accent"
              >
                <option value="shadow_glare">shadow_glare</option>
                <option value="authorized_person">authorized_person</option>
                <option value="wrong_zone">wrong_zone</option>
                <option value="low_confidence">low_confidence</option>
                <option value="duplicate">duplicate</option>
              </select>
            </div>

            <div className="mt-3 flex gap-2">
              <button
                type="button"
                onClick={() => handleDecision("confirmed")}
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-md bg-ok/90 px-3 py-2 text-xs font-medium text-canvas hover:bg-ok"
              >
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                Confirm
              </button>
              <button
                type="button"
                onClick={() => handleDecision("dismissed")}
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-md border border-severity-critical/40 bg-severity-critical/10 px-3 py-2 text-xs font-medium text-severity-critical hover:bg-severity-critical/20"
              >
                <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                Dismiss
              </button>
            </div>
          </div>

          <div className="rounded-lg border border-border bg-surface p-4">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-inkMuted">
              Immutable Audit Trail
            </h3>
            <ul className="mt-2 space-y-2 font-mono text-[11px] text-inkMuted">
              {audit.map((entry, idx) => (
                <li key={idx} className="rounded bg-canvas px-2.5 py-1.5 leading-relaxed">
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
