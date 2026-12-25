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

function pctOf(value: number, total: number): number {
  if (total <= 0 || value <= 0) return 0;
  return Math.max(4, Math.min(100, Math.round((value / total) * 100)));
}

function formatCost(usd: number): string {
  if (usd > 0 && usd < 0.001) return `$${usd.toFixed(6)}`;
  return `$${usd.toFixed(4)}`;
}

export function PipelineFunnelCard({ metrics }: { metrics: FunnelMetrics }) {
  const total = metrics.total_sampled_frames;
  const skipPct = total > 0 ? Math.round((metrics.motion_skipped_frames / total) * 100) : 0;

  const stages = [
    {
      label: "Sampled Frames",
      value: metrics.total_sampled_frames,
      icon: Layers,
      barPct: pctOf(metrics.total_sampled_frames, total),
      color: "bg-slate-400",
    },
    {
      label: "Motion-Passed Frames",
      value: metrics.motion_passed_frames,
      icon: Filter,
      barPct: pctOf(metrics.motion_passed_frames, total),
      color: "bg-accent",
    },
    {
      label: "Raw Rule Hits",
      value: metrics.candidate_events_raw,
      icon: Cpu,
      barPct: pctOf(metrics.candidate_events_raw, total),
      color: "bg-severity-medium",
    },
    {
      label: "Deduped Incidents",
      value: metrics.incidents_after_dedupe,
      icon: CheckCircle2,
      barPct: pctOf(metrics.incidents_after_dedupe, total),
      color: "bg-ok",
    },
    {
      label: "AI Analysis Calls",
      value: metrics.vlm_calls,
      icon: Sparkles,
      barPct: pctOf(metrics.vlm_calls, total),
      color: "bg-purple-400",
    },
  ];

  return (
    <div className="card-surface p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-inkMuted">
          Cascade Efficiency
        </h3>
        <span className="rounded-full border border-ok/30 bg-ok/10 px-2 py-0.5 font-mono text-[11px] text-ok">
          {skipPct}% skipped
        </span>
      </div>

      <div className="mt-4 space-y-3">
        {stages.map(({ label, value, icon: Icon, barPct, color }) => (
          <div key={label}>
            <div className="flex items-center justify-between text-xs">
              <span className="flex items-center gap-1.5 text-inkMuted">
                <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                {label}
              </span>
              <span className="font-mono font-medium text-ink">{value}</span>
            </div>
            <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-surfaceAlt">
              <div
                className={`h-full rounded-full transition-all ${color}`}
                style={{ width: `${barPct}%` }}
              />
            </div>
          </div>
        ))}
      </div>

      <div className="mt-4 flex items-center justify-between border-t border-border pt-3 text-xs">
        <span className="text-inkMuted">Estimated AI cost</span>
        <span className="font-mono font-semibold text-ink">
          {formatCost(metrics.estimated_cost_usd)}
        </span>
      </div>
    </div>
  );
}
