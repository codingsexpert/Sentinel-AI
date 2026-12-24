import { AlertTriangle, BarChart3 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import cvReport from "../../../eval/reports/cv_rules_report.json";
import ragReport from "../../../eval/reports/rag_eval_report.json";
import vlmReport from "../../../eval/reports/vlm_grounding_report.json";

export default function BenchmarksPage() {
  return (
    <AppShell
      title="Evaluation Benchmarks"
      subtitle="Controlled comparison across detection rules, policy retrieval, and grounding checks"
    >
      <div className="mb-5 flex items-center gap-2 rounded-lg border border-severity-medium/40 bg-severity-medium/10 px-4 py-2.5 text-xs text-severity-medium">
        <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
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
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border text-inkMuted">
                <tr>
                  <th className="py-2 pr-4">Config</th>
                  <th className="py-2 pr-4">Precision</th>
                  <th className="py-2 pr-4">Recall</th>
                  <th className="py-2 pr-4">F1</th>
                  <th className="py-2 pr-4">FP</th>
                  <th className="py-2 pr-4">YOLO Frames</th>
                  <th className="py-2">Motion Skip %</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border font-mono">
                {cvReport.results.map((r) => (
                  <tr key={r.config}>
                    <td className="py-2.5 pr-4 font-sans text-ink">{r.config}</td>
                    <td className="py-2.5 pr-4">{(r.precision * 100).toFixed(1)}%</td>
                    <td className="py-2.5 pr-4">{(r.recall * 100).toFixed(1)}%</td>
                    <td className="py-2.5 pr-4 text-ok">{(r.f1 * 100).toFixed(1)}%</td>
                    <td className="py-2.5 pr-4">{r.fp}</td>
                    <td className="py-2.5 pr-4">
                      {r.cv_inferred_frames} / {r.total_frames}
                    </td>
                    <td className="py-2.5 text-ok">{r.motion_skip_rate_pct}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <div className="grid gap-6 lg:grid-cols-2">
          <section className="rounded-lg border border-border bg-surface p-5">
            <h2 className="text-sm font-semibold">2. Hybrid Policy Retrieval</h2>
            <table className="mt-3 w-full text-left text-xs">
              <thead className="border-b border-border text-inkMuted">
                <tr>
                  <th className="py-2 pr-3">Mode</th>
                  <th className="py-2 pr-3">Recall@3</th>
                  <th className="py-2 pr-3">MRR</th>
                  <th className="py-2">Cross-Org Leaks</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border font-mono">
                {ragReport.results.map((r) => (
                  <tr key={r.mode}>
                    <td className="py-2.5 pr-3">{r.mode}</td>
                    <td className="py-2.5 pr-3">{(r.recall_at_3 * 100).toFixed(1)}%</td>
                    <td className="py-2.5 pr-3">{r.mrr.toFixed(2)}</td>
                    <td className="py-2.5 text-ok">{r.cross_org_leakage_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <section className="rounded-lg border border-border bg-surface p-5">
            <h2 className="text-sm font-semibold">
              3. Grounding Verification Guardrails
            </h2>
            <dl className="mt-3 grid grid-cols-2 gap-3 text-xs">
              <div className="rounded bg-canvas p-3">
                <dt className="text-inkMuted">Baseline Leak Rate</dt>
                <dd className="mt-1 font-mono text-lg font-semibold text-severity-critical">
                  {(vlmReport.baseline_unsupported_leak_rate * 100).toFixed(1)}%
                </dd>
              </div>
              <div className="rounded bg-canvas p-3">
                <dt className="text-inkMuted">SentinelAI Leak Rate</dt>
                <dd className="mt-1 font-mono text-lg font-semibold text-ok">
                  {(vlmReport.sentinelai_unsupported_leak_rate * 100).toFixed(1)}%
                </dd>
              </div>
              <div className="rounded bg-canvas p-3">
                <dt className="text-inkMuted">SentinelAI Verified</dt>
                <dd className="mt-1 font-mono text-lg font-semibold">
                  {(vlmReport.sentinelai_verified_rate * 100).toFixed(1)}%
                </dd>
              </div>
              <div className="rounded bg-canvas p-3">
                <dt className="text-inkMuted">Retries Triggered</dt>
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
