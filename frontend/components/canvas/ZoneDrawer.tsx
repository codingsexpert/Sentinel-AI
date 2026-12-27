"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Trash2, Undo2, Upload, Plus, Copy, Check } from "lucide-react";

export type ShapeType = "polygon" | "tripwire";
export type ZoneType = "restricted" | "loading" | "entrance";

export interface Point2D {
  x: number;
  y: number;
}

export interface SavedZone {
  id: string;
  name: string;
  shapeType: ShapeType;
  zoneType: ZoneType;
  coordinates: Point2D[];
}

const ZONE_COLORS: Record<ZoneType, { stroke: string; fill: string }> = {
  restricted: { stroke: "#EF4444", fill: "rgba(239, 68, 68, 0.2)" },
  loading: { stroke: "#F59E0B", fill: "rgba(245, 158, 11, 0.2)" },
  entrance: { stroke: "#38BDF8", fill: "rgba(56, 189, 248, 0.2)" },
};

function round4(n: number): number {
  return Math.round(Math.max(0, Math.min(1, n)) * 10000) / 10000;
}

export function ZoneDrawer({
  zones,
  onSaveZone,
  onDeleteZone,
}: {
  zones: SavedZone[];
  onSaveZone: (zone: Omit<SavedZone, "id">) => void;
  onDeleteZone: (id: string) => void;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const bgImageRef = useRef<HTMLImageElement | null>(null);

  const [name, setName] = useState("Restricted Bay A");
  const [shapeType, setShapeType] = useState<ShapeType>("polygon");
  const [zoneType, setZoneType] = useState<ZoneType>("restricted");
  const [points, setPoints] = useState<Point2D[]>([]);
  const [frameLabel, setFrameLabel] = useState("Reference grid (16:9)");
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const drawScene = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    if (bgImageRef.current) {
      ctx.drawImage(bgImageRef.current, 0, 0, w, h);
      ctx.fillStyle = "rgba(11, 13, 16, 0.18)";
      ctx.fillRect(0, 0, w, h);
    } else {
      ctx.fillStyle = "#0F1318";
      ctx.fillRect(0, 0, w, h);
      ctx.strokeStyle = "#1E2530";
      ctx.lineWidth = 1;
      for (let gx = 0; gx <= 10; gx++) {
        ctx.beginPath();
        ctx.moveTo((gx / 10) * w, 0);
        ctx.lineTo((gx / 10) * w, h);
        ctx.stroke();
      }
      for (let gy = 0; gy <= 6; gy++) {
        ctx.beginPath();
        ctx.moveTo(0, (gy / 6) * h);
        ctx.lineTo(w, (gy / 6) * h);
        ctx.stroke();
      }
      ctx.fillStyle = "#64748B";
      ctx.font = "12px ui-monospace, monospace";
      ctx.fillText("Click canvas to draw zone points", 16, 26);
    }

    // Draw saved zones
    for (const z of zones) {
      const style = ZONE_COLORS[z.zoneType];
      if (z.coordinates.length < 2) continue;
      ctx.save();
      ctx.strokeStyle = style.stroke;
      ctx.fillStyle = style.fill;
      ctx.lineWidth = 2;
      ctx.beginPath();
      z.coordinates.forEach((p, idx) => {
        const px = p.x * w;
        const py = p.y * h;
        if (idx === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      });
      if (z.shapeType === "polygon" && z.coordinates.length >= 3) {
        ctx.closePath();
        ctx.fill();
      }
      ctx.stroke();
      const first = z.coordinates[0];
      const tag = `${z.name} · ${z.shapeType}`;
      ctx.font = "600 11px ui-monospace, monospace";
      const textW = ctx.measureText(tag).width;
      const lx = Math.min(w - textW - 18, Math.max(8, first.x * w));
      const ly = Math.max(22, first.y * h - 10);
      ctx.fillStyle = "rgba(11, 13, 16, 0.88)";
      ctx.beginPath();
      ctx.roundRect(lx, ly - 15, textW + 14, 20, 4);
      ctx.fill();
      ctx.strokeStyle = style.stroke;
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.fillStyle = style.stroke;
      ctx.fillText(tag, lx + 7, ly - 1);
      ctx.restore();
    }

    // Draw active draft shape
    if (points.length > 0) {
      const style = ZONE_COLORS[zoneType];
      ctx.save();
      ctx.strokeStyle = style.stroke;
      ctx.fillStyle = style.fill;
      ctx.setLineDash([6, 4]);
      ctx.lineWidth = 2;
      ctx.beginPath();
      points.forEach((p, idx) => {
        const px = p.x * w;
        const py = p.y * h;
        if (idx === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      });
      if (shapeType === "polygon" && points.length >= 3) {
        ctx.closePath();
        ctx.fill();
      }
      ctx.stroke();
      ctx.setLineDash([]);

      // Draw directional arrow midpoint for tripwire
      if (shapeType === "tripwire" && points.length === 2) {
        const [a, b] = points;
        const mx = ((a.x + b.x) / 2) * w;
        const my = ((a.y + b.y) / 2) * h;
        const dx = (b.x - a.x) * w;
        const dy = (b.y - a.y) * h;
        const len = Math.hypot(dx, dy) || 1;
        const nx = -dy / len;
        const ny = dx / len;
        ctx.strokeStyle = "#22C55E";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(mx, my);
        ctx.lineTo(mx + nx * 24, my + ny * 24);
        ctx.stroke();
      }

      for (const [i, p] of points.entries()) {
        ctx.fillStyle = "#EEF1F5";
        ctx.beginPath();
        ctx.arc(p.x * w, p.y * h, 6.5, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = style.stroke;
        ctx.font = "600 13px ui-monospace, monospace";
        ctx.fillText(`P${i + 1}`, p.x * w + 10, p.y * h + 4);
      }
      ctx.restore();
    }
  }, [points, shapeType, zoneType, zones]);

  useEffect(() => {
    drawScene();
  }, [drawScene]);

  function handleCanvasClick(e: React.MouseEvent<HTMLCanvasElement>) {
    setError(null);
    const canvas = canvasRef.current;
    if (!canvas) return;
    if (shapeType === "tripwire" && points.length >= 2) {
      setError("Tripwire takes exactly 2 points. Save or clear to redraw.");
      return;
    }
    const rect = canvas.getBoundingClientRect();
    const x = round4((e.clientX - rect.left) / rect.width);
    const y = round4((e.clientY - rect.top) / rect.height);
    setPoints((prev) => [...prev, { x, y }]);
  }

  function handleFrameUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    const url = URL.createObjectURL(file);

    if (file.type.startsWith("image/")) {
      const img = new Image();
      img.onload = () => {
        bgImageRef.current = img;
        setFrameLabel(`Snapshot: ${file.name}`);
        drawScene();
        URL.revokeObjectURL(url);
      };
      img.onerror = () => {
        setError("Could not decode the selected image.");
        URL.revokeObjectURL(url);
      };
      img.src = url;
    } else if (file.type.startsWith("video/")) {
      const video = document.createElement("video");
      video.preload = "auto";
      video.muted = true;
      video.playsInline = true;
      const captureFrame = () => {
        const off = document.createElement("canvas");
        off.width = video.videoWidth || 800;
        off.height = video.videoHeight || 450;
        const offCtx = off.getContext("2d");
        offCtx?.drawImage(video, 0, 0, off.width, off.height);
        const img = new Image();
        img.onload = () => {
          bgImageRef.current = img;
          setFrameLabel(`Frame @ ${video.currentTime.toFixed(1)}s: ${file.name}`);
          drawScene();
          URL.revokeObjectURL(url);
        };
        img.onerror = () => {
          setError("Could not extract a frame from the selected video.");
          URL.revokeObjectURL(url);
        };
        img.src = off.toDataURL("image/jpeg", 0.85);
      };
      video.onerror = () => {
        setError("Could not load the selected video file.");
        URL.revokeObjectURL(url);
      };
      video.onloadedmetadata = () => {
        const targetTime = Number.isFinite(video.duration) && video.duration > 0
          ? Math.min(0.5, video.duration / 2)
          : 0;
        if (targetTime > 0) {
          video.onseeked = captureFrame;
          video.currentTime = targetTime;
        } else {
          video.onloadeddata = captureFrame;
        }
      };
      video.src = url;
    }
  }

  function handleSave() {
    setError(null);
    if (name.trim().length < 2) {
      setError("Zone name must be at least 2 characters.");
      return;
    }
    if (shapeType === "polygon" && points.length < 3) {
      setError("Polygon zone needs at least 3 clicked points.");
      return;
    }
    if (shapeType === "tripwire" && points.length !== 2) {
      setError("Virtual tripwire needs exactly 2 clicked points.");
      return;
    }
    onSaveZone({
      name: name.trim(),
      shapeType,
      zoneType,
      coordinates: points,
    });
    setPoints([]);
  }

  return (
    <div className="min-w-0 space-y-4">
      {/* Single clean toolbar bar */}
      <div className="flex min-w-0 flex-col gap-2.5 rounded-lg border border-border bg-canvas/70 p-2.5 lg:flex-row lg:flex-wrap lg:items-center lg:justify-between">
        <div className="grid min-w-0 grid-cols-2 gap-2 sm:flex sm:flex-wrap sm:items-center">
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Zone name"
            className="col-span-2 h-9 w-full min-w-0 rounded-md border border-border bg-surface px-2.5 text-xs outline-none focus:border-accent sm:h-8 sm:w-40"
          />
          <select
            value={shapeType}
            onChange={(e) => {
              setShapeType(e.target.value as ShapeType);
              setPoints([]);
              setError(null);
            }}
            className="ui-select h-9 w-full min-w-0 sm:h-8 sm:w-auto"
          >
            <option value="polygon">Polygon (3+ pts)</option>
            <option value="tripwire">Tripwire (2 pts)</option>
          </select>
          <select
            value={zoneType}
            onChange={(e) => setZoneType(e.target.value as ZoneType)}
            className="ui-select h-9 w-full min-w-0 sm:h-8 sm:w-auto"
          >
            <option value="restricted">Restricted</option>
            <option value="loading">Loading</option>
            <option value="entrance">Entrance</option>
          </select>
        </div>

        <div className="grid grid-cols-2 gap-1.5 sm:flex sm:flex-wrap sm:items-center">
          <label className="inline-flex h-9 cursor-pointer items-center justify-center gap-1 rounded-md border border-border bg-surfaceAlt px-2 text-xs font-medium transition-colors hover:bg-border/60 sm:h-8 sm:gap-1.5 sm:px-2.5">
            <Upload className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span className="truncate">Frame</span>
            <input
              type="file"
              accept="image/*,video/mp4,video/webm"
              className="hidden"
              onChange={handleFrameUpload}
            />
          </label>
          <button
            type="button"
            onClick={() => setPoints((prev) => prev.slice(0, -1))}
            disabled={points.length === 0}
            className="inline-flex h-9 items-center justify-center gap-1 rounded-md border border-border bg-surfaceAlt px-2 text-xs transition-colors hover:bg-border/60 disabled:opacity-40 sm:h-8 sm:px-2.5"
          >
            <Undo2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span className="truncate">Undo</span>
          </button>
          <button
            type="button"
            onClick={() => {
              setPoints([]);
              setError(null);
            }}
            disabled={points.length === 0}
            className="inline-flex h-9 items-center justify-center gap-1 rounded-md border border-border bg-surfaceAlt px-2 text-xs text-inkMuted transition-colors hover:bg-border/60 hover:text-ink disabled:opacity-40 sm:h-8 sm:px-2.5"
          >
            <Trash2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span className="truncate">Clear</span>
          </button>
          <button
            type="button"
            onClick={handleSave}
            className="inline-flex h-9 items-center justify-center gap-1 rounded-md bg-accent px-2 text-xs font-semibold text-white transition-opacity hover:opacity-90 sm:h-8 sm:px-3"
          >
            <Plus className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span className="truncate">Save</span>
          </button>
        </div>
      </div>

      {error ? (
        <p className="rounded-md border border-severity-critical/30 bg-severity-critical/10 px-3 py-1.5 text-xs text-severity-critical">
          {error}
        </p>
      ) : null}

      <div className="min-w-0 overflow-hidden rounded-lg border border-border bg-canvas">
        <canvas
          ref={canvasRef}
          width={800}
          height={450}
          onClick={handleCanvasClick}
          className="block h-auto w-full cursor-crosshair touch-manipulation"
        />
        <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-3 gap-y-1 border-t border-border bg-surfaceAlt/50 px-3 py-1.5 font-mono text-[10px] text-inkMuted sm:text-[11px]">
          <span className="min-w-0 truncate">{frameLabel}</span>
          <span className="shrink-0">
            Points: {points.length} · Ground-point active
          </span>
        </div>
      </div>

      <div className="grid min-w-0 grid-cols-1 items-stretch gap-4 lg:grid-cols-2">
        <div className="flex min-w-0 flex-col rounded-lg border border-border bg-canvas p-3.5">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-inkMuted">
            Saved Zones ({zones.length})
          </p>
          {zones.length === 0 ? (
            <p className="mt-2 text-xs text-inkMuted">No zones saved yet.</p>
          ) : (
            <ul className="mt-2.5 space-y-1.5">
              {zones.map((z) => (
                <li
                  key={z.id}
                  className="flex min-w-0 items-center justify-between gap-2 rounded-md border border-border bg-surface px-3 py-2 text-xs"
                >
                  <span className="min-w-0 truncate">
                    <strong className="font-medium">{z.name}</strong>{" "}
                    <span className="font-mono text-[11px] text-inkMuted">
                      {z.shapeType} · {z.coordinates.length} pts
                    </span>
                  </span>
                  <button
                    type="button"
                    onClick={() => onDeleteZone(z.id)}
                    className="shrink-0 text-inkMuted transition-colors hover:text-severity-critical"
                    aria-label={`Delete ${z.name}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="flex min-w-0 flex-col rounded-lg border border-border bg-canvas p-3.5">
          <div className="flex min-w-0 items-center justify-between gap-2">
            <p className="truncate text-[11px] font-semibold uppercase tracking-wider text-inkMuted">
              Zone Coordinates
            </p>
            <button
              type="button"
              onClick={() => {
                const text = JSON.stringify(
                  { shape_type: shapeType, zone_type: zoneType, coordinates: points },
                  null,
                  2
                );
                if (!navigator.clipboard?.writeText) {
                  setError("Clipboard unavailable in this browser context.");
                  return;
                }
                void navigator.clipboard
                  .writeText(text)
                  .then(() => {
                    setCopied(true);
                    window.setTimeout(() => setCopied(false), 1500);
                  })
                  .catch(() => {
                    setError("Could not copy JSON to clipboard.");
                  });
              }}
              className="inline-flex shrink-0 items-center gap-1 rounded border border-border bg-surface px-2 py-0.5 text-[10px] font-medium text-inkMuted hover:text-ink"
            >
              {copied ? (
                <>
                  <Check className="h-3 w-3 text-ok" /> Copied
                </>
              ) : (
                <>
                  <Copy className="h-3 w-3" /> Copy JSON
                </>
              )}
            </button>
          </div>
          <pre className="mt-2.5 max-w-full flex-1 overflow-auto whitespace-pre-wrap break-words rounded-md bg-surface/60 p-2.5 font-mono text-[11px] text-inkMuted">
            {points.length === 0
              ? "// Click the canvas to place normalized vertices"
              : JSON.stringify(
                  { shape_type: shapeType, zone_type: zoneType, coordinates: points },
                  null,
                  2
                )}
          </pre>
        </div>
      </div>
    </div>
  );
}
