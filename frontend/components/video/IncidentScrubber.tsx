"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Eye, EyeOff, Pause, Play } from "lucide-react";

export interface ScrubberMarker {
  id: string;
  label: string;
  timeMs: number;
  severity: "low" | "medium" | "high" | "critical";
}

const MARKER_COLOR: Record<ScrubberMarker["severity"], string> = {
  low: "bg-severity-low",
  medium: "bg-severity-medium",
  high: "bg-severity-high",
  critical: "bg-severity-critical",
};

function fmt(ms: number): string {
  const s = Math.max(0, ms) / 1000;
  const m = Math.floor(s / 60);
  const rem = (s % 60).toFixed(1).padStart(4, "0");
  return `${String(m).padStart(2, "0")}:${rem}`;
}

export function IncidentScrubber({
  durationMs,
  markers,
  selectedMs,
  onSeek,
  isDemo = false,
}: {
  durationMs: number;
  markers: ScrubberMarker[];
  selectedMs: number;
  onSeek: (ms: number) => void;
  isDemo?: boolean;
}) {
  const [showOverlay, setShowOverlay] = useState(true);
  const [playing, setPlaying] = useState(false);
  const selectedMsRef = useRef(selectedMs);
  selectedMsRef.current = selectedMs;

  useEffect(() => {
    if (!playing) return;
    // Single stable interval for entire playback (no teardown/recreate per tick)
    const id = window.setInterval(() => {
      const next = selectedMsRef.current + 250;
      onSeek(next >= durationMs ? 0 : next);
    }, 150);
    return () => window.clearInterval(id);
  }, [playing, durationMs, onSeek]);

  const progressPct = durationMs > 0 ? Math.min(100, (selectedMs / durationMs) * 100) : 0;
  const activeMarker = useMemo(
    () =>
      markers.reduce<ScrubberMarker | null>((best, m) => {
        if (Math.abs(m.timeMs - selectedMs) <= 2200) {
          if (!best || Math.abs(m.timeMs - selectedMs) < Math.abs(best.timeMs - selectedMs)) {
            return m;
          }
        }
        return best;
      }, null),
    [markers, selectedMs]
  );

  return (
    <div className="overflow-hidden rounded-lg border border-border bg-surface">
      <div className="relative aspect-video bg-[#090B0E]">
        {/* Architectural viewport with optional bbox overlay */}
        <svg viewBox="0 0 800 450" className="h-full w-full" role="img" aria-label="Incident evidence timeline frame">
          <defs>
            <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
              <path d="M 40 0 L 0 0 0 40" fill="none" stroke="#18202B" strokeWidth="1" />
            </pattern>
          </defs>
          <rect width="800" height="450" fill="url(#grid)" />

          {/* Restricted polygon overlay */}
          <polygon
            points="210,165 590,165 650,395 160,395"
            fill="rgba(239,68,68,0.14)"
            stroke="#EF4444"
            strokeWidth="2"
            strokeDasharray="6 4"
          />
          <text x="220" y="156" fill="#EF4444" fontSize="13" fontFamily="monospace">
            Restricted Bay A (Polygon Zone)
          </text>

          {/* Animated / scrubbed anonymous track box when near an incident */}
          {showOverlay && activeMarker ? (
            <g>
              <rect
                x={280 + (selectedMs / Math.max(1, durationMs)) * 180}
                y={180}
                width={84}
                height={175}
                fill="rgba(59,130,246,0.12)"
                stroke="#3B82F6"
                strokeWidth="2.5"
              />
              <circle
                cx={322 + (selectedMs / Math.max(1, durationMs)) * 180}
                cy={355}
                r={5}
                fill="#22C55E"
              />
              <text
                x={280 + (selectedMs / Math.max(1, durationMs)) * 180}
                y={172}
                fill="#93C5FD"
                fontSize="12"
                fontFamily="monospace"
              >
                person · track_id=1 · footpoint
              </text>
            </g>
          ) : null}

          <text x="18" y="30" fill="#94A3B8" fontSize="13" fontFamily="monospace">
            {fmt(selectedMs)} / {fmt(durationMs)} {isDemo ? "· SYNTHETIC DEMO WALKTHROUGH" : ""}
          </text>
        </svg>

        {isDemo ? (
          <span className="absolute right-3 top-3 rounded border border-severity-medium/40 bg-severity-medium/20 px-2 py-0.5 font-mono text-[10px] font-semibold text-severity-medium">
            DEMO DATA · is_demo=true
          </span>
        ) : null}
      </div>

      {/* Controls & Marker Scrubber */}
      <div className="space-y-3 border-t border-border p-4">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setPlaying((p) => !p)}
            className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-border bg-surfaceAlt text-ink hover:bg-border/60"
            aria-label={playing ? "Pause preview" : "Play preview"}
          >
            {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
          </button>

          <div className="relative flex-1">
            <input
              type="range"
              min={0}
              max={durationMs}
              step={200}
              value={selectedMs}
              onChange={(e) => onSeek(Number(e.target.value))}
              className="h-2 w-full cursor-pointer appearance-none rounded-full bg-surfaceAlt accent-accent"
              aria-label="Timeline scrubber"
            />
            <div className="pointer-events-none relative mt-1 h-2 w-full">
              {markers.map((m) => (
                <span
                  key={m.id}
                  title={`${m.label} @ ${fmt(m.timeMs)}`}
                  style={{ left: `${(m.timeMs / Math.max(1, durationMs)) * 100}%` }}
                  className={`absolute top-0 h-2 w-2 -translate-x-1/2 rounded-full ${MARKER_COLOR[m.severity]}`}
                />
              ))}
            </div>
          </div>

          <button
            type="button"
            onClick={() => setShowOverlay((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surfaceAlt px-2.5 py-1.5 text-xs text-inkMuted hover:text-ink"
          >
            {showOverlay ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
            Overlay
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {markers.map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => onSeek(m.timeMs)}
              className="inline-flex items-center gap-1.5 rounded-md border border-border bg-canvas px-2.5 py-1 font-mono text-[11px] hover:border-accent"
            >
              <span className={`h-2 w-2 rounded-full ${MARKER_COLOR[m.severity]}`} />
              {m.label} ({fmt(m.timeMs)})
            </button>
          ))}
          <span className="ml-auto font-mono text-[11px] text-inkMuted">
            {progressPct.toFixed(0)}%
          </span>
        </div>
      </div>
    </div>
  );
}
