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

  return (
    <div className="overflow-hidden rounded-lg border border-border bg-surface">
      <div className="relative aspect-video bg-[#090B0E]">
        <svg
          viewBox="0 0 800 450"
          className="h-full w-full"
          role="img"
          aria-label="Incident evidence timeline frame"
        >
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
            Restricted Bay A
          </text>

          {/* Track box + footpoint dot when scrubbed near an incident */}
          {showOverlay && activeMarker ? (
            <g>
              <rect
                x={270 + (selectedMs / Math.max(1, durationMs)) * 180}
                y={180}
                width={84}
                height={175}
                rx={4}
                fill="rgba(59,130,246,0.12)"
                stroke="#3B82F6"
                strokeWidth="2.5"
              />
              <circle
                cx={312 + (selectedMs / Math.max(1, durationMs)) * 180}
                cy={355}
                r={5.5}
                fill="#22C55E"
                stroke="#0B0D10"
                strokeWidth="1.5"
              />
              <text
                x={270 + (selectedMs / Math.max(1, durationMs)) * 180}
                y={170}
                fill="#93C5FD"
                fontSize="12"
                fontFamily="monospace"
              >
                Person · Track #1
              </text>
            </g>
          ) : null}

          <rect x="14" y="12" width="142" height="24" rx="4" fill="rgba(11,13,16,0.75)" />
          <text x="22" y="28" fill="#E2E8F0" fontSize="12" fontFamily="monospace">
            {fmt(selectedMs)} / {fmt(durationMs)}
          </text>
        </svg>

        {isDemo ? (
          <span className="absolute right-3 top-3 rounded border border-severity-medium/40 bg-canvas/80 px-2 py-0.5 font-mono text-[10px] font-semibold text-severity-medium backdrop-blur">
            DEMO WALKTHROUGH
          </span>
        ) : null}
      </div>

      {/* Controls & Integrated Marker Track */}
      <div className="space-y-3 border-t border-border p-4">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setPlaying((p) => !p)}
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-border bg-surfaceAlt text-ink transition-colors hover:bg-border/60"
            aria-label={playing ? "Pause preview" : "Play preview"}
          >
            {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
          </button>

          {/* Aligned seekbar with overlaid event dots */}
          <div className="relative flex h-6 flex-1 items-center">
            <div className="h-2 w-full rounded-full bg-surfaceAlt">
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
            className={`inline-flex shrink-0 items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs transition-colors ${
              showOverlay
                ? "border-accent/40 bg-accent/10 text-ink"
                : "border-border bg-surfaceAlt text-inkMuted hover:text-ink"
            }`}
          >
            {showOverlay ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
            Overlay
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
                className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-[11px] transition-colors ${
                  isActive
                    ? "border-accent bg-accent/15 text-ink"
                    : "border-border bg-canvas text-inkMuted hover:border-accent/60 hover:text-ink"
                }`}
              >
                <span className={`h-2 w-2 rounded-full ${MARKER_COLOR[m.severity]}`} />
                <span>{m.label}</span>
                <span className="font-mono text-[10px] opacity-75">{fmt(m.timeMs)}</span>
              </button>
            );
          })}
          <span className="ml-auto font-mono text-[11px] text-inkMuted">
            {progressPct.toFixed(0)}%
          </span>
        </div>
      </div>
    </div>
  );
}
