import { AppShell } from "@/components/AppShell";

export default function CamerasPage() {
  return (
    <AppShell
      title="Cameras & Zones"
      subtitle="Camera registration, clip upload, and interactive Polygon / Tripwire Drawer (Phase 2)"
    >
      <div className="rounded-lg border border-dashed border-border bg-surface p-8 text-center">
        <p className="text-sm font-medium">Scheduled for Phase 2</p>
        <p className="mt-1 text-xs text-inkMuted">
          Includes secure MP4/WebM magic-byte validation, private storage uploads,
          SSE live job progress, and canvas-based zone/tripwire drawing.
        </p>
      </div>
    </AppShell>
  );
}
