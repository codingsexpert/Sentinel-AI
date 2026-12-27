import { AlertTriangle, BarChart3 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import cvReport from "../../../eval/reports/cv_rules_report.json";
import ragReport from "../../../eval/reports/rag_eval_report.json";
import vlmReport from "../../../eval/reports/vlm_grounding_report.json";

const CONFIG_LABELS: Record<string, string> = {
  baseline_center_no_gate_no_dwell: "Baseline (Center Point, No Gate)",
  sentinelai_cascade_footpoint_dwell_cooldown: "SentinelAI Cascade (Gate + Footpoint + Dwell)",
};

const MODE_LABELS: Record<string, string> = {
  vector: "Vector Only",
  fts: "Full-Text (BM25 / GIN)",
  hybrid: "Hybrid (RRF)",
};

export default function BenchmarksPage() {
  return (
    <AppShell
      title="Evaluation Benchmarks"
      subtitle="Controlled comparison across detection rules, policy retrieval, and grounding checks"
    >
      <div className="mb-5 flex items-start gap-2.5 rounded-lg border border-severity-medium/30 bg-severity-medium/10 px-4 py-3 text-xs text-severity-medium">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
        <span>
          <strong>Synthetic Regression Dataset:</strong> Results below were measured on a
          reproducible synthetic test suite, not live customer CCTV footage.
        </span>
      </div>

      <div className="space-y-6">
        <section className="card-surface min-w-0 p-4 sm:p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-sm font-semibold">
              <BarChart3 className="h-4 w-4 text-accent" aria-hidden="true" />
              1. CV Cascade &amp; Rule Accuracy
            </h2>
            <span className="text-[10px] text-inkMuted sm:hidden">Swipe table →</span>
          </div>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[700px] text-left text-xs">
              <thead className="border-b border-border text-inkMuted">
                <tr>
                  <th className="py-2.5 pr-4 font-medium">Configuration</th>
                  <th className="py-2.5 pr-4 font-medium">Precision</th>
                  <th className="py-2.5 pr-4 font-medium">Recall</th>
                  <th className="py-2.5 pr-4 font-medium">F1 Score</th>
                  <th className="py-2.5 pr-4 font-medium">FP</th>
                  <th className="py-2.5 pr-4 font-medium">Inferred</th>
                  <th className="py-2.5 font-medium">Motion Skip %</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/70 font-mono tabular-nums">
                {cvReport.results.map((r) => (
                  <tr key={r.config} className="hover:bg-surfaceAlt/40">
                    <td className="py-3.5 pr-4 font-sans font-medium text-ink">
                      {CONFIG_LABELS[r.config] ?? r.config}
                    </td>
                    <td className="py-3.5 pr-4">{(r.precision * 100).toFixed(1)}%</td>
                    <td className="py-3.5 pr-4">{(r.recall * 100).toFixed(1)}%</td>
                    <td className="py-3.5 pr-4">
                      <div className="flex items-center gap-2">
                        <span className={r.f1 >= 0.9 ? "text-ok" : "text-severity-medium"}>
                          {(r.f1 * 100).toFixed(1)}%
                        </span>
                        <div className="h-1.5 w-16 overflow-hidden rounded-full bg-surfaceAlt">
                          <div
                            className={`h-full rounded-full ${r.f1 >= 0.9 ? "bg-ok" : "bg-severity-medium"}`}
                            style={{ width: `${Math.round(r.f1 * 100)}%` }}
                          />
                        </div>
                      </div>
                    </td>
                    <td className="py-3.5 pr-4">{r.fp}</td>
                    <td className="py-3.5 pr-4">
                      {r.cv_inferred_frames} / {r.total_frames}
                    </td>
                    <td className="py-3.5">
                      <div className="flex items-center gap-2">
                        <span className={r.motion_skip_rate_pct > 0 ? "text-ok" : "text-inkMuted"}>
                          {r.motion_skip_rate_pct.toFixed(1)}%
                        </span>
                        <div className="h-1.5 w-16 overflow-hidden rounded-full bg-surfaceAlt">
                          <div
                            className="h-full rounded-full bg-accent"
                            style={{ width: `${Math.round(r.motion_skip_rate_pct)}%` }}
                          />
                        </div>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <div className="grid min-w-0 items-stretch gap-6 lg:grid-cols-2">
          <section className="card-surface flex min-w-0 flex-col p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold">2. Hybrid Policy Retrieval</h2>
              <span className="text-[10px] text-inkMuted sm:hidden">Swipe →</span>
            </div>
            <div className="mt-4 flex-1 overflow-x-auto">
              <table className="w-full min-w-[360px] text-left text-xs">
                <thead className="border-b border-border text-inkMuted">
                  <tr>
                    <th className="py-2 pr-3 font-medium">Mode</th>
                    <th className="py-2 pr-3 font-medium">Recall@3</th>
                    <th className="py-2 pr-3 font-medium">MRR</th>
                    <th className="py-2 font-medium">Cross-Org Leaks</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/70 font-mono tabular-nums">
                  {ragReport.results.map((r) => (
                    <tr key={r.mode} className="hover:bg-surfaceAlt/40">
                      <td className="py-3 pr-3 font-sans font-medium text-ink">
                        {MODE_LABELS[r.mode] ?? r.mode}
                      </td>
                      <td className="py-3 pr-3">{(r.recall_at_3 * 100).toFixed(1)}%</td>
                      <td className="py-3 pr-3">{r.mrr.toFixed(2)}</td>
                      <td className="py-3 text-ok">{r.cross_org_leakage_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="card-surface flex min-w-0 flex-col p-4 sm:p-5">
            <h2 className="text-sm font-semibold">3. Grounding Verification Guardrails</h2>
            <dl className="mt-4 grid flex-1 grid-cols-1 gap-3 text-xs sm:grid-cols-2">
              <div className="rounded-lg border border-severity-critical/20 bg-canvas p-3.5">
                <dt className="text-inkMuted">Baseline Leak Rate</dt>
                <dd className="mt-1.5 font-mono text-xl font-semibold tabular-nums text-severity-critical">
                  {(vlmReport.baseline_unsupported_leak_rate * 100).toFixed(1)}%
                </dd>
                <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-surfaceAlt">
                  <div
                    className="h-full rounded-full bg-severity-critical"
                    style={{ width: `${Math.round(vlmReport.baseline_unsupported_leak_rate * 100)}%` }}
                  />
                </div>
              </div>
              <div className="rounded-lg border border-ok/20 bg-canvas p-3.5">
                <dt className="text-inkMuted">SentinelAI Leak Rate</dt>
                <dd className="mt-1.5 font-mono text-xl font-semibold tabular-nums text-ok">
                  {(vlmReport.sentinelai_unsupported_leak_rate * 100).toFixed(1)}%
                </dd>
                <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-surfaceAlt">
                  <div
                    className="h-full rounded-full bg-ok"
                    style={{ width: `${Math.round(vlmReport.sentinelai_unsupported_leak_rate * 100)}%` }}
                  />
                </div>
              </div>
              <div className="rounded-lg border border-border bg-canvas p-3.5">
                <dt className="text-inkMuted">Verified Grounded Rate</dt>
                <dd className="mt-1.5 font-mono text-xl font-semibold tabular-nums">
                  {(vlmReport.sentinelai_verified_rate * 100).toFixed(1)}%
                </dd>
              </div>
              <div className="rounded-lg border border-border bg-canvas p-3.5">
                <dt className="text-inkMuted">Bounded Retries Used</dt>
                <dd className="mt-1.5 font-mono text-xl font-semibold tabular-nums">
                  {vlmReport.total_retries_triggered}
                </dd>
              </div>
            </dl>
          </section>
        </div>
      </div>
    </AppShell>
  );
}
