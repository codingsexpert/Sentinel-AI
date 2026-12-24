import { AppShell } from "@/components/AppShell";

export default function DemoPage() {
  return (
    <AppShell
      title="Demo Mode"
      subtitle="Read-only synthetic/licensed walkthrough — clearly labeled demo data (Phase 4)"
    >
      <div className="rounded-lg border border-severity-medium/30 bg-severity-medium/10 p-4 text-xs text-severity-medium">
        DEMO LABEL: Sample incidents and replays will be explicitly tagged{" "}
        <code className="rounded bg-canvas/40 px-1 py-0.5 font-mono">
          is_demo=true
        </code>{" "}
        once Phase 3 CV pipeline and Phase 4 timeline scrubber are wired.
      </div>
    </AppShell>
  );
}
