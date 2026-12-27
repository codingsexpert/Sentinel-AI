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

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * Math.max(0, Math.min(1, t));
}

// Physically consistent trajectory across an 18s clip:
// 0.0 -> 6.2s: approach from outside left (cx 76 -> 196, clearly OUTSIDE polygon)
// 6.2 -> 9.4s: enter zone & build dwell (cx 196 -> 396, crosses left edge)
// 9.4 -> 12.6s: linger near center inside zone (cx 396 -> 430)
// 12.6 -> 18.0s: exit outside right (cx 430 -> 724, clearly OUTSIDE polygon)
function computeTrackFootpointX(timeMs: number): number {
  const s = Math.max(0, Math.min(18, timeMs / 1000));
  if (s < 6.2) return lerp(76, 196, s / 6.2);
  if (s < 9.4) return lerp(196, 396, (s - 6.2) / 3.2);
  if (s < 12.6) return lerp(396, 430, (s - 9.4) / 3.2);
  return lerp(430, 724, (s - 12.6) / 5.4);
}

// At ground line y = 340, Restricted Bay A polygon spans x = [195, 605] exactly.
function isInsideRestrictedZone(footX: number): boolean {
  return footX >= 195 && footX <= 605;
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

  // Real-time 1.0x playback (100ms per 100ms tick)
  useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(() => {
      const next = selectedMsRef.current + 100;
      onSeek(next >= durationMs ? 0 : next);
    }, 100);
    return () => window.clearInterval(id);
  }, [playing, durationMs, onSeek]);

  const progressPct = durationMs > 0 ? Math.min(100, (selectedMs / durationMs) * 100) : 0;
  const activeMarker = useMemo(
    () =>
      markers.reduce<ScrubberMarker | null>((best, m) => {
        if (Math.abs(m.timeMs - selectedMs) <= 2000) {
          if (!best || Math.abs(m.timeMs - selectedMs) < Math.abs(best.timeMs - selectedMs)) {
            return m;
          }
        }
        return best;
      }, null),
    [markers, selectedMs]
  );

  const footX = computeTrackFootpointX(selectedMs);
  const footY = 340;
  const boxW = 72;
  const boxH = 148;
  const boxX = Math.max(12, Math.min(800 - boxW - 12, footX - boxW / 2));
  const inside = isInsideRestrictedZone(footX);
  const dwellSec =
    selectedMs > 6200 ? Math.min(3.2, Math.max(0, (Math.min(selectedMs, 12600) - 6200) / 1000)) : 0;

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

          {/* Subtle ground horizon reference */}
          <line x1="0" y1="340" x2="800" y2="340" stroke="#1E293B" strokeWidth="1" strokeDasharray="3 5" />

          {/* Restricted polygon overlay (visible when Overlay is ON) */}
          {showOverlay ? (
            <g>
              <polygon
                points="230,145 570,145 615,395 185,395"
                fill={inside ? "rgba(239,68,68,0.18)" : "rgba(239,68,68,0.08)"}
                stroke="#EF4444"
                strokeWidth="2"
                strokeDasharray="6 4"
              />
              <rect
                x="230"
                y="106"
                width="176"
                height="29"
                rx="5"
                fill="#1F1215"
                stroke="#EF4444"
                strokeWidth="1.5"
              />
              <text
                x="244"
                y="126"
                fill="#FCA5A5"
                fontSize="15"
                fontFamily="monospace"
                fontWeight="700"
              >
                Restricted Bay A
              </text>
            </g>
          ) : null}

          {/* Stylized person silhouette (always visible across full clip) */}
          <g opacity="0.9">
            <circle cx={footX} cy={footY - 122} r="14" fill="#334155" stroke="#64748B" strokeWidth="1.5" />
            <rect x={footX - 18} y={footY - 104} width="36" height="62" rx="8" fill="#1E293B" stroke="#475569" strokeWidth="1.5" />
            <line x1={footX - 9} y1={footY - 42} x2={footX - 11} y2={footY - 4} stroke="#475569" strokeWidth="7" strokeLinecap="round" />
            <line x1={footX + 9} y1={footY - 42} x2={footX + 11} y2={footY - 4} stroke="#475569" strokeWidth="7" strokeLinecap="round" />
          </g>

          {/* Detection box + footpoint marker (toggled by Overlay) */}
          {showOverlay ? (
            <g>
              <rect
                x={boxX}
                y={footY - boxH}
                width={boxW}
                height={boxH}
                rx={5}
                fill={inside ? "rgba(245,158,11,0.12)" : "rgba(59,130,246,0.10)"}
                stroke={inside ? "#F59E0B" : "#3B82F6"}
                strokeWidth="2.5"
              />
              <rect
                x={Math.max(12, Math.min(800 - 166 - 12, boxX))}
                y={footY - boxH - 34}
                width={166}
                height="28"
                rx="5"
                fill="#0F172A"
                stroke={inside ? "#F59E0B" : "#3B82F6"}
                strokeWidth="1.5"
              />
              <text
                x={Math.max(12, Math.min(800 - 166 - 12, boxX)) + 10}
                y={footY - boxH - 15}
                fill={inside ? "#FDE68A" : "#BFDBFE"}
                fontSize="14"
                fontFamily="monospace"
                fontWeight="700"
              >
                Person · Track #1
              </text>
              {inside ? (
                <circle
                  cx={footX}
                  cy={footY}
                  r={12}
                  fill="none"
                  stroke="#F59E0B"
                  strokeWidth="1.5"
                  opacity="0.6"
                />
              ) : null}
              <circle
                cx={footX}
                cy={footY}
                r={5.5}
                fill={inside ? "#F59E0B" : "#22C55E"}
                stroke="#0B0D10"
                strokeWidth="1.5"
              />
            </g>
          ) : null}

          {/* Timestamp badge */}
          <rect
            x="14"
            y="14"
            width="178"
            height="32"
            rx="6"
            fill="rgba(11,13,16,0.88)"
            stroke="rgba(255,255,255,0.12)"
          />
          <text x="26" y="35" fill="#E2E8F0" fontSize="15.5" fontFamily="monospace" fontWeight="600">
            {fmt(selectedMs)} / {fmt(durationMs)}
          </text>

          {/* Live zone state badge */}
          {showOverlay ? (
            <g>
              <rect
                x="14"
                y="54"
                width={inside ? 250 : 158}
                height="28"
                rx="5"
                fill={inside ? "rgba(120,53,15,0.9)" : "rgba(15,23,42,0.9)"}
                stroke={inside ? "#F59E0B" : "#334155"}
                strokeWidth="1.5"
              />
              <text
                x="25"
                y="73"
                fill={inside ? "#FDE68A" : "#CBD5E1"}
                fontSize="14"
                fontFamily="monospace"
                fontWeight="700"
              >
                {inside ? `INSIDE ZONE · ${dwellSec.toFixed(1)}s` : "OUTSIDE ZONE"}
              </text>
            </g>
          ) : null}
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
          <div className="relative flex h-8 flex-1 items-center">
            <div className="h-1.5 w-full rounded-full bg-surfaceAlt">
              <div
                className="h-full rounded-full bg-accent"
                style={{ width: `${progressPct}%` }}
              />
            </div>
            <input
              type="range"
              min={0}
              max={durationMs}
              step={100}
              value={selectedMs}
              onChange={(e) => onSeek(Number(e.target.value))}
              className="absolute inset-0 z-0 h-full w-full cursor-pointer opacity-0"
              aria-label="Timeline scrubber"
            />
            {markers.map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => onSeek(m.timeMs)}
                title={`${m.label} @ ${fmt(m.timeMs)}`}
                style={{ left: `${(m.timeMs / Math.max(1, durationMs)) * 100}%` }}
                className={`absolute top-1/2 z-10 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-surface transition-transform hover:scale-125 ${MARKER_COLOR[m.severity]}`}
                aria-label={`Jump to ${m.label}`}
              />
            ))}
            <span
              style={{ left: `${progressPct}%` }}
              className="pointer-events-none absolute top-1/2 z-20 h-4 w-4 -translate-x-1/2 -translate-y-1/2 rounded-full bg-white shadow ring-2 ring-accent"
            />
          </div>

          <button
            type="button"
            aria-pressed={showOverlay}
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
