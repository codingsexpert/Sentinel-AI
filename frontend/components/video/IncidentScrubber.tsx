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

  const boxX = 270 + (selectedMs / Math.max(1, durationMs)) * 180;

  return (
    <div className="card-surface overflow-hidden">
      <div className="relative aspect-video bg-[#080A0D]">
        <svg
          viewBox="0 0 800 450"
          className="h-full w-full"
          role="img"
          aria-label="Incident evidence timeline frame"
        >
          <defs>
            <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
              <path d="M 40 0 L 0 0 0 40" fill="none" stroke="#151C26" strokeWidth="1" />
            </pattern>
          </defs>
          <rect width="800" height="450" fill="url(#grid)" />

          {/* Restricted polygon overlay */}
          <polygon
            points="200,150 600,150 660,400 150,400"
            fill="rgba(239,68,68,0.12)"
            stroke="#EF4444"
            strokeWidth="2"
            strokeDasharray="6 4"
          />
          {/* Pill label for Restricted Bay A (zero border overlap) */}
          <rect x="200" y="118" width="138" height="24" rx="5" fill="#1F1215" stroke="#EF4444" strokeWidth="1" />
          <text x="212" y="134" fill="#FCA5A5" fontSize="11.5" fontFamily="monospace" fontWeight="600">
            Restricted Bay A
          </text>

          {/* Track box + pill label cleanly INSIDE polygon (no collision!) */}
          {showOverlay && activeMarker ? (
            <g>
              <rect
                x={boxX}
                y={202}
                width={86}
                height={158}
                rx={5}
                fill="rgba(59,130,246,0.14)"
                stroke="#3B82F6"
                strokeWidth="2.5"
              />
              {/* Solid pill badge above bbox */}
              <rect x={boxX} y={172} width={128} height="22" rx="4" fill="#0F172A" stroke="#3B82F6" strokeWidth="1" />
              <text x={boxX + 8} y="187" fill="#BFDBFE" fontSize="11" fontFamily="monospace" fontWeight="600">
                Person · Track #1
              </text>
              {/* Footpoint bottom-center marker */}
              <circle
                cx={boxX + 43}
                cy={360}
                r={5.5}
                fill="#22C55E"
                stroke="#0B0D10"
                strokeWidth="1.5"
              />
              <rect x={boxX + 54} y={349} width="68" height="20" rx="4" fill="rgba(11,13,16,0.85)" />
              <text x={boxX + 61} y="363" fill="#86EFAC" fontSize="10" fontFamily="monospace">
                footpoint
              </text>
            </g>
          ) : null}

          <rect x="14" y="14" width="144" height="26" rx="5" fill="rgba(11,13,16,0.85)" stroke="rgba(255,255,255,0.08)" />
          <text x="24" y="31" fill="#E2E8F0" fontSize="12" fontFamily="monospace">
            {fmt(selectedMs)} / {fmt(durationMs)}
          </text>
        </svg>

        {isDemo ? (
          <span className="absolute right-2 top-2 rounded-md border border-amber-400/40 bg-[#0B0D10]/85 px-2 py-0.5 font-mono text-[9px] font-semibold tracking-wide text-amber-300 backdrop-blur sm:right-3.5 sm:top-3.5 sm:px-2.5 sm:py-1 sm:text-[10px]">
            DEMO WALKTHROUGH
          </span>
        ) : null}
      </div>

      {/* Controls & Integrated Marker Track */}
      <div className="space-y-3 border-t border-border p-3 sm:p-4">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setPlaying((p) => !p)}
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-border bg-surfaceAlt text-ink transition-colors hover:bg-border/60"
            aria-label={playing ? "Pause preview" : "Play preview"}
          >
            {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
          </button>

          {/* Seekbar with overlaid dots + tactile white thumb */}
          <div className="relative flex h-6 flex-1 items-center">
            <div className="h-1.5 w-full rounded-full bg-surfaceAlt">
              <div
                className="h-full rounded-full bg-accent"
                style={{ width: `${progressPct}%` }}
              />
            </div>
            {markers.map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => onSeek(m.timeMs)}
                title={`${m.label} @ ${fmt(m.timeMs)}`}
                style={{ left: `${(m.timeMs / Math.max(1, durationMs)) * 100}%` }}
                className={`absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-surface transition-transform hover:scale-125 ${MARKER_COLOR[m.severity]}`}
                aria-label={`Jump to ${m.label}`}
              />
            ))}
            {/* Tactile current-time playhead */}
            <span
              style={{ left: `${progressPct}%` }}
              className="pointer-events-none absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-white shadow ring-2 ring-accent"
            />
            <input
              type="range"
              min={0}
              max={durationMs}
              step={200}
              value={selectedMs}
              onChange={(e) => onSeek(Number(e.target.value))}
              className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
              aria-label="Timeline scrubber"
            />
          </div>

          <button
            type="button"
            onClick={() => setShowOverlay((v) => !v)}
            className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-colors ${
              showOverlay
                ? "border-accent/40 bg-accent/15 text-accent"
                : "border-border bg-surfaceAlt text-inkMuted hover:text-ink"
            }`}
          >
            {showOverlay ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
            <span className="hidden sm:inline">Overlay</span>
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {markers.map((m) => {
            const isActive = activeMarker?.id === m.id;
            return (
              <button
                key={m.id}
                type="button"
                onClick={() => onSeek(m.timeMs)}
                className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                  isActive
                    ? "border-accent bg-accent/15 text-ink"
                    : "border-border bg-canvas text-inkMuted hover:border-accent/50 hover:text-ink"
                }`}
              >
                <span className={`h-2 w-2 rounded-full ${MARKER_COLOR[m.severity]}`} />
                <span>{m.label}</span>
                <span className="font-mono text-[10px] opacity-75">{fmt(m.timeMs)}</span>
              </button>
            );
          })}
          <span className="ml-auto font-mono text-[11px] tabular-nums text-inkMuted">
            {progressPct.toFixed(0)}%
          </span>
        </div>
      </div>
    </div>
  );
}
