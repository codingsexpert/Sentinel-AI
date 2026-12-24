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
      <div className="mb-5 flex items-start gap-2.5 rounded-lg border border-severity-medium/40 bg-severity-medium/10 px-4 py-3 text-xs text-severity-medium">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
        <span>
          <strong>Synthetic Regression Dataset:</strong> Results below were measured on a
          reproducible synthetic test suite, not live customer CCTV footage.
        </span>
      </div>

      <div className="space-y-6">
        <section className="rounded-lg border border-border bg-surface p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold">
            <BarChart3 className="h-4 w-4 text-accent" aria-hidden="true" />
            1. CV Cascade &amp; Rule Accuracy
          </h2>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[640px] text-left text-xs">
              <thead className="border-b border-border text-inkMuted">
                <tr>
                  <th className="py-2 pr-4 font-medium">Configuration</th>
                  <th className="py-2 pr-4 font-medium">Precision</th>
                  <th className="py-2 pr-4 font-medium">Recall</th>
                  <th className="py-2 pr-4 font-medium">F1 Score</th>
                  <th className="py-2 pr-4 font-medium">False Positives</th>
                  <th className="py-2 pr-4 font-medium">Inferred Frames</th>
                  <th className="py-2 font-medium">Motion Skip %</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border font-mono">
                {cvReport.results.map((r) => (
                  <tr key={r.config} className="hover:bg-surfaceAlt/40">
                    <td className="py-3 pr-4 font-sans text-ink">
                      {CONFIG_LABELS[r.config] ?? r.config}
                    </td>
                    <td className="py-3 pr-4">{(r.precision * 100).toFixed(1)}%</td>
                    <td className="py-3 pr-4">{(r.recall * 100).toFixed(1)}%</td>
                    <td className="py-3 pr-4 text-ok">{(r.f1 * 100).toFixed(1)}%</td>
                    <td className="py-3 pr-4">{r.fp}</td>
                    <td className="py-3 pr-4">
                      {r.cv_inferred_frames} / {r.total_frames}
                    </td>
                    <td className="py-3 text-ok">{r.motion_skip_rate_pct}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <div className="grid gap-6 lg:grid-cols-2">
          <section className="rounded-lg border border-border bg-surface p-5">
            <h2 className="text-sm font-semibold">2. Hybrid Policy Retrieval</h2>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full min-w-[360px] text-left text-xs">
                <thead className="border-b border-border text-inkMuted">
                  <tr>
                    <th className="py-2 pr-3 font-medium">Mode</th>
                    <th className="py-2 pr-3 font-medium">Recall@3</th>
                    <th className="py-2 pr-3 font-medium">MRR</th>
                    <th className="py-2 font-medium">Cross-Org Leaks</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border font-mono">
                  {ragReport.results.map((r) => (
                    <tr key={r.mode} className="hover:bg-surfaceAlt/40">
                      <td className="py-3 pr-3 font-sans text-ink">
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

          <section className="rounded-lg border border-border bg-surface p-5">
            <h2 className="text-sm font-semibold">3. Grounding Verification Guardrails</h2>
            <dl className="mt-3 grid grid-cols-2 gap-3 text-xs">
              <div className="rounded-md border border-border bg-canvas p-3">
                <dt className="text-inkMuted">Baseline Leak Rate</dt>
                <dd className="mt-1 font-mono text-lg font-semibold text-severity-critical">
                  {(vlmReport.baseline_unsupported_leak_rate * 100).toFixed(1)}%
                </dd>
              </div>
              <div className="rounded-md border border-border bg-canvas p-3">
                <dt className="text-inkMuted">SentinelAI Leak Rate</dt>
                <dd className="mt-1 font-mono text-lg font-semibold text-ok">
                  {(vlmReport.sentinelai_unsupported_leak_rate * 100).toFixed(1)}%
                </dd>
              </div>
              <div className="rounded-md border border-border bg-canvas p-3">
                <dt className="text-inkMuted">Verified Grounded Rate</dt>
                <dd className="mt-1 font-mono text-lg font-semibold">
                  {(vlmReport.sentinelai_verified_rate * 100).toFixed(1)}%
                </dd>
              </div>
              <div className="rounded-md border border-border bg-canvas p-3">
                <dt className="text-inkMuted">Bounded Retries Used</dt>
                <dd className="mt-1 font-mono text-lg font-semibold">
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
