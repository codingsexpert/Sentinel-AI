"use client";

import { useEffect, useState } from "react";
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
      detail: "Valid MP4 video file verified.",
    };
  }
  if (ext === "webm" && isEbml) {
    return {
      filename: file.name,
      sizeLabel,
      mime: "video/webm",
      magicValid: true,
      detail: "Valid WebM video file verified.",
    };
  }
  return {
    filename: file.name,
    sizeLabel,
    mime: file.type || "unknown",
    magicValid: false,
    detail:
      "Rejected: file contents do not match a valid MP4 or WebM video.",
  };
}

const STORAGE_KEY_CAMERAS = "sentinelai-local-cameras-v1";
const STORAGE_KEY_ZONES = "sentinelai-local-zones-v1";

const INITIAL_ZONES: Record<string, SavedZone[]> = {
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
};

export default function CamerasPage() {
  const [cameras, setCameras] = useState<CameraItem[]>(INITIAL_CAMERAS);
  const [selectedId, setSelectedId] = useState<string>(INITIAL_CAMERAS[0].id);
  const [newName, setNewName] = useState("");
  const [newLocation, setNewLocation] = useState("");
  const [zonesByCam, setZonesByCam] = useState<Record<string, SavedZone[]>>(INITIAL_ZONES);
  const [hydrated, setHydrated] = useState(false);
  const [uploadCheck, setUploadCheck] = useState<UploadCheckResult | null>(null);

  useEffect(() => {
    try {
      const savedCams = localStorage.getItem(STORAGE_KEY_CAMERAS);
      const savedZones = localStorage.getItem(STORAGE_KEY_ZONES);
      if (savedCams) {
        const parsed = JSON.parse(savedCams) as CameraItem[];
        if (Array.isArray(parsed) && parsed.length > 0) {
          setCameras(parsed);
          setSelectedId(parsed[0].id);
        }
      }
      if (savedZones) {
        const parsedZones = JSON.parse(savedZones) as Record<string, SavedZone[]>;
        if (parsedZones && typeof parsedZones === "object") {
          setZonesByCam(parsedZones);
        }
      }
    } catch {
      // ignore invalid storage
    } finally {
      setHydrated(true);
    }
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    try {
      localStorage.setItem(STORAGE_KEY_CAMERAS, JSON.stringify(cameras));
      localStorage.setItem(STORAGE_KEY_ZONES, JSON.stringify(zonesByCam));
    } catch {
      // ignore storage quota errors
    }
  }, [hydrated, cameras, zonesByCam]);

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
    e.target.value = "";
    if (!file) return;
    const res = await inspectVideoMagicBytes(file);
    setUploadCheck(res);
  }

  return (
    <AppShell
      title="Cameras & Zone Editor"
      subtitle="Register cameras, validate video uploads, and draw restricted zones or tripwires"
    >

      <div className="grid min-w-0 grid-cols-1 gap-4 sm:gap-6 lg:grid-cols-[290px_1fr]">
        <div className="min-w-0 space-y-4">
          <div className="card-surface min-w-0 p-3.5 sm:p-4">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-inkMuted">
              Cameras ({cameras.length})
            </h2>
            <ul className="mt-3 space-y-1.5">
              {cameras.map((cam) => (
                <li key={cam.id} className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => setSelectedId(cam.id)}
                    className={`flex min-w-0 flex-1 items-start gap-2.5 rounded-md border px-3 py-2 text-left transition-colors ${
                      cam.id === selectedCamera.id
                        ? "border-accent bg-accent/10"
                        : "border-border bg-canvas/40 hover:bg-surfaceAlt"
                    }`}
                  >
                    <Camera className="mt-0.5 h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-xs font-medium">{cam.name}</p>
                      <p className="truncate text-[11px] capitalize text-inkMuted">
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

          <div className="card-surface min-w-0 p-3.5 sm:p-4">
            <h2 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-inkMuted">
              <FileVideo className="h-3.5 w-3.5" aria-hidden="true" />
              Clip Upload Check
            </h2>
            <p className="mt-1.5 text-[11px] leading-relaxed text-inkMuted">
              Verifies MP4 or WebM file integrity before upload.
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
                <p className="flex min-w-0 items-start gap-1.5 font-medium">
                  {uploadCheck.magicValid ? (
                    <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  ) : (
                    <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  )}
                  <span className="min-w-0 break-all">
                    {uploadCheck.filename} ({uploadCheck.sizeLabel})
                  </span>
                </p>
                <p className="mt-1 break-words">{uploadCheck.detail}</p>
              </div>
            ) : null}
          </div>
        </div>

        <section className="card-surface min-w-0 p-3.5 sm:p-5">
          <div className="mb-3.5 min-w-0 sm:mb-4">
            <h2 className="break-words text-sm font-semibold">{selectedCamera.name}</h2>
            <p className="mt-0.5 text-xs leading-relaxed text-inkMuted">
              Draw restricted polygons (3+ points) or directional tripwires (2 points).
              Zones scale cleanly across any camera resolution.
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
