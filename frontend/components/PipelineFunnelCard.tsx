import { Filter, Layers, Cpu, CheckCircle2, Sparkles } from "lucide-react";

export interface FunnelMetrics {
  total_sampled_frames: number;
  motion_passed_frames: number;
  motion_skipped_frames: number;
  cv_inferred_frames: number;
  candidate_events_raw: number;
  incidents_after_dedupe: number;
  vlm_calls: number;
  estimated_cost_usd: number;
}

export function PipelineFunnelCard({ metrics }: { metrics: FunnelMetrics }) {
  const skipPct =
    metrics.total_sampled_frames > 0
      ? Math.round((metrics.motion_skipped_frames / metrics.total_sampled_frames) * 100)
      : 0;

  const stages = [
    {
      label: "Sampled Frames",
      value: metrics.total_sampled_frames,
      icon: Layers,
      barPct: 100,
      color: "bg-slate-400",
    },
    {
      label: "Motion-Passed (YOLO)",
      value: metrics.motion_passed_frames,
      icon: Filter,
      barPct:
        metrics.total_sampled_frames > 0
          ? Math.max(8, Math.round((metrics.motion_passed_frames / metrics.total_sampled_frames) * 100))
          : 0,
      color: "bg-accent",
    },
    {
      label: "Raw Frame Hits",
      value: metrics.candidate_events_raw,
      icon: Cpu,
      barPct:
        metrics.total_sampled_frames > 0
          ? Math.max(6, Math.round((metrics.candidate_events_raw / metrics.total_sampled_frames) * 100))
          : 0,
      color: "bg-severity-medium",
    },
    {
      label: "Deduped Incidents",
      value: metrics.incidents_after_dedupe,
      icon: CheckCircle2,
      barPct: 10,
      color: "bg-ok",
    },
    {
      label: "VLM Storyboard Calls",
      value: metrics.vlm_calls,
      icon: Sparkles,
      barPct: 6,
      color: "bg-purple-400",
    },
  ];

  return (
    <div className="rounded-lg border border-border bg-surface p-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-inkMuted">
          3-Stage Cascade Funnel
        </h3>
        <span className="rounded-full border border-ok/30 bg-ok/10 px-2 py-0.5 font-mono text-[11px] text-ok">
          {skipPct}% static frames skipped
        </span>
      </div>

      <div className="mt-4 space-y-3">
        {stages.map(({ label, value, icon: Icon, barPct, color }) => (
          <div key={label}>
            <div className="flex items-center justify-between text-xs">
              <span className="flex items-center gap-1.5 text-inkMuted">
                <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                {label}
              </span>
              <span className="font-mono font-medium text-ink">{value}</span>
            </div>
            <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-surfaceAlt">
              <div className={`h-full rounded-full ${color}`} style={{ width: `${barPct}%` }} />
            </div>
          </div>
        ))}
      </div>

      <div className="mt-4 flex items-center justify-between border-t border-border pt-3 text-xs">
        <span className="text-inkMuted">Estimated VLM cost</span>
        <span className="font-mono font-semibold text-ink">
          ${metrics.estimated_cost_usd.toFixed(4)}
        </span>
      </div>
    </div>
  );
}
