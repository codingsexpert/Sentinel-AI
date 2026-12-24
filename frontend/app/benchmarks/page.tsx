import { AppShell } from "@/components/AppShell";

export default function BenchmarksPage() {
  return (
    <AppShell
      title="Benchmarks"
      subtitle="Reproducible evaluation metrics from eval/ suite (Phase 7)"
    >
      <div className="rounded-lg border border-dashed border-border bg-surface p-8 text-center">
        <p className="text-sm font-medium">No measured runs yet</p>
        <p className="mt-1 text-xs text-inkMuted">
          In accordance with SentinelAI honesty guidelines, placeholder or
          estimated numbers are never displayed. Run{" "}
          <code className="rounded bg-surfaceAlt px-1 py-0.5 font-mono text-[11px]">
            eval/
          </code>{" "}
          scripts in Phase 7 to populate real tables.
        </p>
      </div>
    </AppShell>
  );
}
