"use client";

import { useState } from "react";
import { Camera, CheckCircle2, FileVideo, ShieldAlert } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ZoneDrawer, type SavedZone } from "@/components/canvas/ZoneDrawer";

interface CameraItem {
  id: string;
  name: string;
  location: string;
  sourceType: "upload" | "demo";
}

interface UploadCheckResult {
  filename: string;
  sizeLabel: string;
  mime: string;
  magicValid: boolean;
  detail: string;
}

const INITIAL_CAMERAS: CameraItem[] = [
  {
    id: "cam-demo-north",
    name: "Warehouse Dock A (Demo)",
    location: "North Entry",
    sourceType: "demo",
  },
];

async function inspectVideoMagicBytes(file: File): Promise<UploadCheckResult> {
  const slice = new Uint8Array(await file.slice(0, 16).arrayBuffer());
  const ext = file.name.toLowerCase().split(".").pop() ?? "";
  const isMp4Box =
    slice.length >= 8 &&
    slice[4] === 0x66 &&
    slice[5] === 0x74 &&
    slice[6] === 0x79 &&
    slice[7] === 0x70; // "ftyp"
  const isEbml =
    slice.length >= 4 &&
    slice[0] === 0x1a &&
    slice[1] === 0x45 &&
    slice[2] === 0xdf &&
    slice[3] === 0xa3; // WebM EBML

  const sizeLabel = `${(file.size / (1024 * 1024)).toFixed(2)} MB`;
  if (ext === "mp4" && isMp4Box) {
    return {
      filename: file.name,
      sizeLabel,
      mime: "video/mp4",
      magicValid: true,
      detail: "Valid ISO BMFF MP4 container signature (ftyp box verified).",
    };
  }
  if (ext === "webm" && isEbml) {
    return {
      filename: file.name,
      sizeLabel,
      mime: "video/webm",
      magicValid: true,
      detail: "Valid WebM EBML container signature verified.",
    };
  }
  return {
    filename: file.name,
    sizeLabel,
    mime: file.type || "unknown",
    magicValid: false,
    detail:
      "Rejected: file header signature does not match a valid MP4 (ftyp) or WebM (EBML) container.",
  };
}

export default function CamerasPage() {
  const [cameras, setCameras] = useState<CameraItem[]>(INITIAL_CAMERAS);
  const [selectedId, setSelectedId] = useState<string>(INITIAL_CAMERAS[0].id);
  const [newName, setNewName] = useState("");
  const [newLocation, setNewLocation] = useState("");
  const [zonesByCam, setZonesByCam] = useState<Record<string, SavedZone[]>>({
    "cam-demo-north": [
      {
        id: "z-init-1",
        name: "Restricted Bay",
        shapeType: "polygon",
        zoneType: "restricted",
        coordinates: [
          { x: 0.25, y: 0.35 },
          { x: 0.72, y: 0.35 },
          { x: 0.78, y: 0.85 },
          { x: 0.2, y: 0.85 },
        ],
      },
    ],
  });
  const [uploadCheck, setUploadCheck] = useState<UploadCheckResult | null>(null);

  const selectedCamera = cameras.find((c) => c.id === selectedId) ?? cameras[0];
  const zones = zonesByCam[selectedCamera.id] ?? [];

  function handleAddCamera(e: React.FormEvent) {
    e.preventDefault();
    if (newName.trim().length < 2) return;
    const item: CameraItem = {
      id: `cam-${Date.now()}`,
      name: newName.trim(),
      location: newLocation.trim() || "Unassigned",
      sourceType: "upload",
    };
    setCameras((prev) => [item, ...prev]);
    setSelectedId(item.id);
    setNewName("");
    setNewLocation("");
  }

  async function handleFileSelect(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const res = await inspectVideoMagicBytes(file);
    setUploadCheck(res);
  }

  return (
    <AppShell
      title="Cameras & Interactive Zone Drawer"
      subtitle="Phase 2 — Camera config, magic-byte upload validation, and normalized polygon/tripwire authoring"
    >
      <div className="mb-4 rounded-md border border-severity-medium/30 bg-severity-medium/10 px-3 py-2 text-xs text-severity-medium">
        Local preview mode: changes persist in browser memory until Supabase env vars are connected.
      </div>

      <div className="grid gap-6 lg:grid-cols-[290px_1fr]">
        <div className="space-y-4">
          <div className="rounded-lg border border-border bg-surface p-4">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-inkMuted">
              Cameras ({cameras.length})
            </h2>
            <ul className="mt-3 space-y-1.5">
              {cameras.map((cam) => (
                <li key={cam.id}>
                  <button
                    type="button"
                    onClick={() => setSelectedId(cam.id)}
                    className={`flex w-full items-start gap-2.5 rounded-md border px-3 py-2 text-left transition-colors ${
                      cam.id === selectedCamera.id
                        ? "border-accent bg-accent/10"
                        : "border-border bg-canvas/40 hover:bg-surfaceAlt"
                    }`}
                  >
                    <Camera className="mt-0.5 h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
                    <div className="min-w-0">
                      <p className="truncate text-xs font-medium">{cam.name}</p>
                      <p className="text-[11px] text-inkMuted">
                        {cam.location} · {cam.sourceType}
                      </p>
                    </div>
                  </button>
                </li>
              ))}
            </ul>

            <form onSubmit={handleAddCamera} className="mt-4 space-y-2 border-t border-border pt-4">
              <p className="text-[11px] font-medium text-inkMuted">Register Camera</p>
              <input
                type="text"
                placeholder="Camera name"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                className="w-full rounded-md border border-border bg-canvas px-2.5 py-1.5 text-xs outline-none focus:border-accent"
              />
              <input
                type="text"
                placeholder="Location label"
                value={newLocation}
                onChange={(e) => setNewLocation(e.target.value)}
                className="w-full rounded-md border border-border bg-canvas px-2.5 py-1.5 text-xs outline-none focus:border-accent"
              />
              <button
                type="submit"
                className="w-full rounded-md bg-accent px-3 py-1.5 text-xs font-medium text-white hover:opacity-90"
              >
                Add Camera
              </button>
            </form>
          </div>

          <div className="rounded-lg border border-border bg-surface p-4">
            <h2 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-inkMuted">
              <FileVideo className="h-3.5 w-3.5" aria-hidden="true" />
              Clip Upload Check
            </h2>
            <p className="mt-1.5 text-[11px] leading-relaxed text-inkMuted">
              Verifies MP4 (<code className="font-mono">ftyp</code>) or WebM (
              <code className="font-mono">EBML</code>) magic bytes before upload.
            </p>
            <label className="mt-3 block cursor-pointer rounded-md border border-dashed border-border bg-canvas px-3 py-3 text-center text-xs hover:border-accent">
              Select MP4 / WebM Clip
              <input
                type="file"
                accept=".mp4,.webm,video/mp4,video/webm"
                onChange={handleFileSelect}
                className="hidden"
              />
            </label>
            {uploadCheck ? (
              <div
                className={`mt-3 rounded-md border p-2.5 text-[11px] ${
                  uploadCheck.magicValid
                    ? "border-ok/30 bg-ok/10 text-ok"
                    : "border-severity-critical/30 bg-severity-critical/10 text-severity-critical"
                }`}
              >
                <p className="flex items-center gap-1 font-medium">
                  {uploadCheck.magicValid ? (
                    <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                  ) : (
                    <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  {uploadCheck.filename} ({uploadCheck.sizeLabel})
                </p>
                <p className="mt-1">{uploadCheck.detail}</p>
              </div>
            ) : null}
          </div>
        </div>

        <section className="rounded-lg border border-border bg-surface p-5">
          <div className="mb-4">
            <h2 className="text-sm font-semibold">{selectedCamera.name}</h2>
            <p className="text-xs text-inkMuted">
              Draw restricted polygons (3+ vertices) or directional tripwires (2 vertices).
              Coordinates are normalized to 0..1 for resolution independence.
            </p>
          </div>
          <ZoneDrawer
            zones={zones}
            onSaveZone={(zone) => {
              const saved: SavedZone = { ...zone, id: `z-${Date.now()}` };
              setZonesByCam((prev) => ({
                ...prev,
                [selectedCamera.id]: [...(prev[selectedCamera.id] ?? []), saved],
              }));
            }}
            onDeleteZone={(id) => {
              setZonesByCam((prev) => ({
                ...prev,
                [selectedCamera.id]: (prev[selectedCamera.id] ?? []).filter(
                  (item) => item.id !== id
                ),
              }));
            }}
          />
        </section>
      </div>
    </AppShell>
  );
}
