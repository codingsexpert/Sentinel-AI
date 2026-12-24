import { AppShell } from "@/components/AppShell";

export default function IncidentsPage() {
  return (
    <AppShell
      title="Incidents"
      subtitle="Timeline scrubber, evidence viewer, pipeline cost funnel, and human review (Phase 4)"
    >
      <div className="rounded-lg border border-dashed border-border bg-surface p-8 text-center">
        <p className="text-sm font-medium">Scheduled for Phase 4</p>
        <p className="mt-1 text-xs text-inkMuted">
          No simulated incidents are shown here. Real detections and labeled
          review decisions will appear once Phases 3–4 are complete.
        </p>
      </div>
    </AppShell>
  );
}
