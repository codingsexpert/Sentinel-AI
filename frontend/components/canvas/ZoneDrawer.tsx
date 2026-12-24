"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Trash2, Undo2, Upload, Plus } from "lucide-react";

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
      ctx.fillText("Click canvas to place normalized (0..1) vertices", 16, 26);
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
      ctx.fillStyle = style.stroke;
      ctx.font = "11px ui-monospace, monospace";
      ctx.fillText(`${z.name} (${z.shapeType})`, first.x * w + 6, Math.max(14, first.y * h - 6));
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
        ctx.arc(p.x * w, p.y * h, 4.5, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = style.stroke;
        ctx.font = "10px ui-monospace, monospace";
        ctx.fillText(`P${i + 1}`, p.x * w + 7, p.y * h + 3);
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
      img.onerror = () => URL.revokeObjectURL(url);
      img.src = url;
    } else if (file.type.startsWith("video/")) {
      const video = document.createElement("video");
      video.src = url;
      video.muted = true;
      video.playsInline = true;
      video.currentTime = 0.5;
      video.onerror = () => URL.revokeObjectURL(url);
      video.onloadeddata = () => {
        const off = document.createElement("canvas");
        off.width = video.videoWidth || 800;
        off.height = video.videoHeight || 450;
        const offCtx = off.getContext("2d");
        offCtx?.drawImage(video, 0, 0, off.width, off.height);
        const img = new Image();
        img.onload = () => {
          bgImageRef.current = img;
          setFrameLabel(`Frame @ 0.5s: ${file.name}`);
          drawScene();
          URL.revokeObjectURL(url);
        };
        img.src = off.toDataURL("image/jpeg", 0.85);
      };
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
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Zone name"
            className="rounded-md border border-border bg-canvas px-2.5 py-1.5 text-xs outline-none focus:border-accent"
          />
          <select
            value={shapeType}
            onChange={(e) => {
              setShapeType(e.target.value as ShapeType);
              setPoints([]);
              setError(null);
            }}
            className="rounded-md border border-border bg-canvas px-2.5 py-1.5 text-xs outline-none focus:border-accent"
          >
            <option value="polygon">Polygon Zone (3+ pts)</option>
            <option value="tripwire">Virtual Tripwire (2 pts)</option>
          </select>
          <select
            value={zoneType}
            onChange={(e) => setZoneType(e.target.value as ZoneType)}
            className="rounded-md border border-border bg-canvas px-2.5 py-1.5 text-xs outline-none focus:border-accent"
          >
            <option value="restricted">Restricted</option>
            <option value="loading">Loading</option>
            <option value="entrance">Entrance</option>
          </select>
        </div>

        <div className="flex items-center gap-2">
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-border bg-surfaceAlt px-2.5 py-1.5 text-xs hover:bg-border/60">
            <Upload className="h-3.5 w-3.5" aria-hidden="true" />
            Load Frame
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
            className="inline-flex items-center gap-1 rounded-md border border-border bg-surfaceAlt px-2.5 py-1.5 text-xs transition-colors hover:bg-border/60 disabled:opacity-40"
          >
            <Undo2 className="h-3.5 w-3.5" aria-hidden="true" />
            Undo
          </button>
          <button
            type="button"
            onClick={() => {
              setPoints([]);
              setError(null);
            }}
            disabled={points.length === 0}
            className="inline-flex items-center gap-1 rounded-md border border-border bg-surfaceAlt px-2.5 py-1.5 text-xs text-inkMuted transition-colors hover:bg-border/60 hover:text-ink disabled:opacity-40"
          >
            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
            Clear
          </button>
          <button
            type="button"
            onClick={handleSave}
            className="inline-flex items-center gap-1 rounded-md bg-accent px-3 py-1.5 text-xs font-medium text-white hover:opacity-90"
          >
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            Save Zone
          </button>
        </div>
      </div>

      {error ? (
        <p className="rounded-md border border-severity-critical/30 bg-severity-critical/10 px-3 py-1.5 text-xs text-severity-critical">
          {error}
        </p>
      ) : null}

      <div className="overflow-hidden rounded-lg border border-border bg-canvas">
        <canvas
          ref={canvasRef}
          width={800}
          height={450}
          onClick={handleCanvasClick}
          className="block h-auto w-full cursor-crosshair"
        />
        <div className="flex items-center justify-between border-t border-border bg-surfaceAlt/50 px-3 py-1.5 font-mono text-[11px] text-inkMuted">
          <span>{frameLabel}</span>
          <span>
            Draft points: {points.length} · Footpoint rule uses bbox bottom-center
          </span>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-md border border-border bg-canvas p-3">
          <p className="text-[11px] font-medium uppercase tracking-wider text-inkMuted">
            Saved Zones ({zones.length})
          </p>
          {zones.length === 0 ? (
            <p className="mt-2 text-xs text-inkMuted">No zones saved yet.</p>
          ) : (
            <ul className="mt-2 space-y-1.5">
              {zones.map((z) => (
                <li
                  key={z.id}
                  className="flex items-center justify-between rounded bg-surface px-2.5 py-1.5 text-xs"
                >
                  <span>
                    <strong className="font-medium">{z.name}</strong>{" "}
                    <span className="font-mono text-[11px] text-inkMuted">
                      ({z.shapeType} · {z.zoneType} · {z.coordinates.length} pts)
                    </span>
                  </span>
                  <button
                    type="button"
                    onClick={() => onDeleteZone(z.id)}
                    className="text-inkMuted hover:text-severity-critical"
                    aria-label={`Delete ${z.name}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="rounded-md border border-border bg-canvas p-3">
          <p className="text-[11px] font-medium uppercase tracking-wider text-inkMuted">
            Normalized Coordinate Payload (0..1)
          </p>
          <pre className="mt-2 max-h-32 overflow-auto font-mono text-[11px] text-inkMuted">
            {JSON.stringify(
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
