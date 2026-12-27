"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  Camera,
  CheckCircle2,
  Loader2,
  RefreshCw,
  Sparkles,
  Square,
  Video,
  XCircle,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { API_BASE_URL, readJsonSafe } from "@/lib/api/client";

interface ZoneRect {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

interface GeminiAnalysis {
  provider: string;
  model_name: string;
  safety_checked: boolean;
  cache_hit?: boolean;
  cache_hit_kind?: "exact" | "perceptual" | null;
  escalated?: boolean;
  escalation_reason?: string | null;
  schedule_skipped?: boolean;
  roi_cropped?: boolean;
  media_resolution?: string | null;
  langfuse_trace_id?: string | null;
  persisted_incident_id?: string | null;
  input_tokens: number;
  output_tokens: number;
  latency_ms: number;
  estimated_cost_usd: number;
  analysis: {
    summary: string;
    visible_objects: string[];
    observations: string[];
    uncertainties: string[];
    scene_lighting: string;
  };
}

interface CostStats {
  calls: number;
  cache_hits: number;
  exact_cache_hits?: number;
  perceptual_cache_hits?: number;
  escalations_to_flash?: number;
  langfuse_configured?: boolean;
  total_cost_usd: number;
  saved_cost_usd: number;
  daily_budget_usd: number;
  remaining_budget_usd: number;
}

interface LiveIncident {
  id: string;
  capturedAt: string;
  motionScore: number;
  dwellSeconds: number;
  snapshotDataUrl: string;
  triggerReason: string;
  temporalMode?: boolean;
  reviewStatus: "needs_review" | "confirmed" | "dismissed";
  aiResult?: GeminiAnalysis;
  aiError?: string;
  aiLoading?: boolean;
}

const DEFAULT_ZONE: ZoneRect = { x1: 0.25, y1: 0.2, x2: 0.75, y2: 0.85 };

export default function LiveCameraPage() {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const sampleCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const snapCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const startTokenRef = useRef(0);
  const prevGrayRef = useRef<Uint8ClampedArray | null>(null);
  const grayBufRef = useRef<Uint8ClampedArray | null>(null);
  const frameRingRef = useRef<string[]>([]);
  const tickCountRef = useRef(0);
  const dwellStartRef = useRef<number | null>(null);
  const lastTriggerRef = useRef<number>(0);

  const [active, setActive] = useState(false);
  const [facingMode, setFacingMode] = useState<"user" | "environment">("user");
  const [camError, setCamError] = useState<string | null>(null);
  const [reviewError, setReviewError] = useState<string | null>(null);
  const [zone, setZone] = useState<ZoneRect>(DEFAULT_ZONE);
  const [motionThreshold, setMotionThreshold] = useState(14);
  const [minDwellSec, setMinDwellSec] = useState(1.5);
  const [cooldownSec, setCooldownSec] = useState(10);
  const [cropToZone, setCropToZone] = useState(true);

  const [sampledFrames, setSampledFrames] = useState(0);
  const [motionPassedFrames, setMotionPassedFrames] = useState(0);
  const [lastMotionScore, setLastMotionScore] = useState(0);
  const [incidents, setIncidents] = useState<LiveIncident[]>([]);
  const [costStats, setCostStats] = useState<CostStats | null>(null);

  const refreshCostStats = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/live/cost-stats`);
      if (res.ok) setCostStats((await res.json()) as CostStats);
    } catch {
      // ignore offline stats fetch
    }
  }, []);

  useEffect(() => {
    void refreshCostStats();
  }, [refreshCostStats]);

  const stopCamera = useCallback(() => {
    // Invalidate any in-flight getUserMedia() promise so it cannot re-open after stop.
    startTokenRef.current += 1;

    const streams = new Set<MediaStream>();
    if (streamRef.current) {
      streams.add(streamRef.current);
      streamRef.current = null;
    }
    const video = videoRef.current;
    if (video && video.srcObject instanceof MediaStream) {
      streams.add(video.srcObject);
    }

    streams.forEach((stream) => {
      stream.getTracks().forEach((track) => {
        track.enabled = false;
        track.stop();
      });
    });

    if (video) {
      video.pause();
      video.srcObject = null;
      video.removeAttribute("src");
      video.load();
    }

    prevGrayRef.current = null;
    grayBufRef.current = null;
    frameRingRef.current = [];
    tickCountRef.current = 0;
    dwellStartRef.current = null;
    setLastMotionScore(0);
    setActive(false);
  }, []);

  useEffect(() => {
    const onUnload = () => stopCamera();
    window.addEventListener("pagehide", onUnload);
    window.addEventListener("beforeunload", onUnload);
    return () => {
      window.removeEventListener("pagehide", onUnload);
      window.removeEventListener("beforeunload", onUnload);
      stopCamera();
    };
  }, [stopCamera]);

  async function startCamera(nextFacing?: "user" | "environment") {
    const targetFacing = nextFacing ?? facingMode;
    setCamError(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setCamError(
        "Camera API unavailable in this browser. Open this page over HTTPS (or localhost) in a modern browser."
      );
      return;
    }
    // Always release any prior stream before opening a new one.
    stopCamera();
    const myToken = startTokenRef.current;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          width: { ideal: 1280 },
          height: { ideal: 720 },
          facingMode: { ideal: targetFacing },
        },
        audio: false,
      });

      // If Stop or unmount happened while waiting for permission, kill immediately.
      if (startTokenRef.current !== myToken) {
        stream.getTracks().forEach((track) => {
          track.enabled = false;
          track.stop();
        });
        return;
      }

      stream.getVideoTracks().forEach((track) => {
        track.onended = () => stopCamera();
      });

      streamRef.current = stream;
      const video = videoRef.current;
      if (video) {
        video.srcObject = stream;
        await video.play();
        if (startTokenRef.current !== myToken) {
          stopCamera();
          return;
        }
      }
      prevGrayRef.current = null;
      grayBufRef.current = null;
      frameRingRef.current = [];
      tickCountRef.current = 0;
      dwellStartRef.current = null;
      setSampledFrames(0);
      setMotionPassedFrames(0);
      setLastMotionScore(0);
      setActive(true);
    } catch (err: unknown) {
      stopCamera();
      setCamError(
        err instanceof Error
          ? `Could not access camera: ${err.message}. Allow camera permission in your browser settings.`
          : "Could not access camera."
      );
    }
  }

  const captureSnapshotDataUrl = useCallback((): string | null => {
    const video = videoRef.current;
    if (!video || video.videoWidth === 0) return null;
    // Cost optimization: reuse 1 offscreen canvas + 512px width JPEG q=0.68 (~55% smaller).
    if (!snapCanvasRef.current) {
      snapCanvasRef.current = document.createElement("canvas");
    }
    const canvas = snapCanvasRef.current;
    canvas.width = 512;
    canvas.height = Math.round((video.videoHeight / video.videoWidth) * 512) || 288;
    const ctx = canvas.getContext("2d");
    if (!ctx) return null;
    // Mirror horizontal draw only on front ("user") camera to match preview
    if (facingMode === "user") {
      ctx.save();
      ctx.translate(canvas.width, 0);
      ctx.scale(-1, 1);
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
      ctx.restore();
    } else {
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    }

    // Burn in restricted zone rectangle + UTC timestamp (evidence integrity)
    ctx.strokeStyle = "#EF4444";
    ctx.lineWidth = 2;
    ctx.strokeRect(
      zone.x1 * canvas.width,
      zone.y1 * canvas.height,
      (zone.x2 - zone.x1) * canvas.width,
      (zone.y2 - zone.y1) * canvas.height
    );
    ctx.fillStyle = "rgba(11,13,16,0.75)";
    ctx.fillRect(6, 6, 180, 18);
    ctx.fillStyle = "#EEF1F5";
    ctx.font = "10px monospace";
    ctx.fillText(`CAM · ${new Date().toISOString().slice(11, 19)}Z`, 10, 19);

    return canvas.toDataURL("image/jpeg", 0.68);
  }, [zone, facingMode]);

  // Stitch rolling 3-frame temporal storyboard (t-2s | t0 | t+2s) into 1 composite JPEG
  const captureTemporalStoryboard = useCallback(async (): Promise<{
    dataUrl: string;
    temporalMode: boolean;
  } | null> => {
    const latest = captureSnapshotDataUrl();
    if (!latest) return null;
    const ring = frameRingRef.current;
    if (ring.length < 2) return { dataUrl: latest, temporalMode: false };

    const sources = [ring[0], ring[Math.floor(ring.length / 2)], latest];
    const labels = ["t-2s", "t0", "t+2s"];
    try {
      const imgs = await Promise.all(
        sources.map(
          (src) =>
            new Promise<HTMLImageElement>((resolve, reject) => {
              const im = new Image();
              im.onload = () => resolve(im);
              im.onerror = reject;
              im.src = src;
            })
        )
      );
      const tileW = 256;
      const tileH = 144;
      const grid = document.createElement("canvas");
      grid.width = tileW * 3;
      grid.height = tileH;
      const ctx = grid.getContext("2d");
      if (!ctx) return { dataUrl: latest, temporalMode: false };
      imgs.forEach((im, idx) => {
        ctx.drawImage(im, idx * tileW, 0, tileW, tileH);
        ctx.fillStyle = "rgba(11,13,16,0.82)";
        ctx.fillRect(idx * tileW + 6, 6, 46, 18);
        ctx.fillStyle = "#EEF1F5";
        ctx.font = "bold 10px monospace";
        ctx.fillText(labels[idx], idx * tileW + 12, 18);
      });
      return { dataUrl: grid.toDataURL("image/jpeg", 0.68), temporalMode: true };
    } catch {
      return { dataUrl: latest, temporalMode: false };
    }
  }, [captureSnapshotDataUrl]);

  const sendFeedbackToLangfuse = useCallback(
    async (traceId: string | null | undefined, decision: "confirmed" | "dismissed") => {
      if (!traceId) return;
      try {
        await fetch(`${API_BASE_URL}/api/v1/live/feedback`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ trace_id: traceId, decision }),
        });
      } catch {
        // non-blocking
      }
    },
    []
  );

  const analyzeIncidentWithGemini = useCallback(
    async (incidentId: string, dataUrl: string, reason: string, temporalMode = false) => {
      setIncidents((prev) =>
        prev.map((i) => (i.id === incidentId ? { ...i, aiLoading: true, aiError: undefined } : i))
      );
      try {
        const response = await fetch(`${API_BASE_URL}/api/v1/live/analyze-snapshot`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            image_base64: dataUrl,
            mime_type: "image/jpeg",
            zone_name: "Live Restricted Zone",
            trigger_reason: reason,
            temporal_mode: temporalMode,
            allow_escalation: true,
            crop_to_zone: !temporalMode && cropToZone,
            zone_rect: zone,
          }),
        });
      const body = await readJsonSafe<GeminiAnalysis>(response);
      setIncidents((prev) =>
        prev.map((i) =>
          i.id === incidentId ? { ...i, aiLoading: false, aiResult: body } : i
        )
      );
      void refreshCostStats();
    } catch (err: unknown) {
      setIncidents((prev) =>
        prev.map((i) =>
          i.id === incidentId
            ? {
                ...i,
                aiLoading: false,
                aiError: err instanceof Error ? err.message : "VLM request failed",
              }
            : i
        )
      );
    }
  }, [refreshCostStats, cropToZone, zone]);

  // Stage 0 live Motion Gate loop at 2 FPS
  useEffect(() => {
    if (!active) return;
    const interval = window.setInterval(() => {
      const video = videoRef.current;
      const sample = sampleCanvasRef.current;
      if (!video || !sample || video.videoWidth === 0) return;
      const ctx = sample.getContext("2d", { willReadFrequently: true });
      if (!ctx) return;

      const sw = sample.width;
      const sh = sample.height;
      // Mirror horizontally only on front camera to match preview & zone overlay
      if (facingMode === "user") {
        ctx.save();
        ctx.translate(sw, 0);
        ctx.scale(-1, 1);
        ctx.drawImage(video, 0, 0, sw, sh);
        ctx.restore();
      } else {
        ctx.drawImage(video, 0, 0, sw, sh);
      }
      const img = ctx.getImageData(0, 0, sw, sh).data;
      const len = sw * sh;
      // Double-buffer reusable TypedArrays to eliminate 2 FPS GC allocation churn
      if (!grayBufRef.current || grayBufRef.current.length !== len) {
        grayBufRef.current = new Uint8ClampedArray(len);
      }
      const gray = grayBufRef.current;
      for (let i = 0; i < len; i++) {
        gray[i] = Math.round(0.299 * img[i * 4] + 0.587 * img[i * 4 + 1] + 0.114 * img[i * 4 + 2]);
      }

      setSampledFrames((n) => n + 1);
      const prev = prevGrayRef.current;
      if (!prev) {
        prevGrayRef.current = new Uint8ClampedArray(gray);
        return;
      }

      // Measure mean absolute pixel diff strictly inside the restricted zone
      const xStart = Math.floor(zone.x1 * sw);
      const xEnd = Math.min(sw, Math.ceil(zone.x2 * sw));
      const yStart = Math.floor(zone.y1 * sh);
      const yEnd = Math.min(sh, Math.ceil(zone.y2 * sh));
      let diffSum = 0;
      let count = 0;
      for (let y = yStart; y < yEnd; y++) {
        for (let x = xStart; x < xEnd; x++) {
          const idx = y * sw + x;
          diffSum += Math.abs(gray[idx] - prev[idx]);
          count++;
        }
      }
      // Swap double buffers in place (zero allocation)
      prevGrayRef.current = gray;
      grayBufRef.current = prev;

      const meanDiff = count > 0 ? diffSum / count : 0;
      const roundedDiff = Number(meanDiff.toFixed(1));
      setLastMotionScore((curr) => (curr === roundedDiff ? curr : roundedDiff));

      // Keep lightweight rolling ring buffer of recent frames (~2s apart) for 3-frame storyboards
      tickCountRef.current += 1;
      if (tickCountRef.current % 3 === 0) {
        const f = captureSnapshotDataUrl();
        if (f) {
          frameRingRef.current = [...frameRingRef.current, f].slice(-3);
        }
      }

      const now = Date.now();
      if (meanDiff >= motionThreshold) {
        setMotionPassedFrames((n) => n + 1);
        if (dwellStartRef.current === null) dwellStartRef.current = now;
        const dwellMs = now - dwellStartRef.current;
        const cooldownElapsed = now - lastTriggerRef.current >= cooldownSec * 1000;

        if (dwellMs >= minDwellSec * 1000 && cooldownElapsed) {
          lastTriggerRef.current = now;
          dwellStartRef.current = null;
          const snap = captureSnapshotDataUrl();
          if (snap) {
            const incId = `live-${now}`;
            const dwellSec = Number((dwellMs / 1000).toFixed(1));
            const newIncident: LiveIncident = {
              id: incId,
              capturedAt: new Date().toLocaleTimeString(),
              motionScore: Number(meanDiff.toFixed(1)),
              dwellSeconds: dwellSec,
              snapshotDataUrl: snap,
              triggerReason: `Motion in Zone · ${dwellSec}s dwell`,
              reviewStatus: "needs_review",
            };
            setIncidents((prevList) => [newIncident, ...prevList].slice(0, 12));
          }
        }
      } else {
        dwellStartRef.current = null;
      }
    }, 500);

    return () => window.clearInterval(interval);
  }, [active, facingMode, zone, motionThreshold, minDwellSec, cooldownSec, captureSnapshotDataUrl]);

  async function handleLiveReview(inc: LiveIncident, decision: "confirmed" | "dismissed") {
    const previous = inc.reviewStatus;
    setReviewError(null);
    setIncidents((prev) =>
      prev.map((x) => (x.id === inc.id ? { ...x, reviewStatus: decision } : x))
    );
    void sendFeedbackToLangfuse(inc.aiResult?.langfuse_trace_id, decision);
    if (!inc.aiResult?.persisted_incident_id) return;
    try {
      const res = await fetch(
        `${API_BASE_URL}/api/v1/live/incidents/${inc.aiResult.persisted_incident_id}/review`,
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ decision }),
        }
      );
      await readJsonSafe(res);
    } catch (err: unknown) {
      setIncidents((prev) =>
        prev.map((x) => (x.id === inc.id ? { ...x, reviewStatus: previous } : x))
      );
      setReviewError(
        err instanceof Error ? `Could not save review: ${err.message}` : "Could not save review."
      );
    }
  }

  async function handleFlipCamera() {
    const next = facingMode === "user" ? "environment" : "user";
    setFacingMode(next);
    if (active) {
      await startCamera(next);
    }
  }

  async function handleManualCapture() {
    const built = await captureTemporalStoryboard();
    if (!built) return;
    const now = Date.now();
    const incId = `manual-${now}`;
    const item: LiveIncident = {
      id: incId,
      capturedAt: new Date().toLocaleTimeString(),
      motionScore: lastMotionScore,
      dwellSeconds: 0,
      snapshotDataUrl: built.dataUrl,
      triggerReason: built.temporalMode
        ? "3-Frame Sequence"
        : "Manual Capture",
      temporalMode: built.temporalMode,
      reviewStatus: "needs_review",
    };
    setIncidents((prev) => [item, ...prev].slice(0, 12));
    void analyzeIncidentWithGemini(incId, built.dataUrl, item.triggerReason, built.temporalMode);
  }

  const skippedFrames = Math.max(0, sampledFrames - motionPassedFrames);
  const skipPct = sampledFrames > 0 ? Math.round((skippedFrames / sampledFrames) * 100) : 0;

  return (
    <AppShell
      title="Live Camera"
      subtitle="Live camera feed with motion gating, dwell triggers, and snapshot analysis"
      actions={
        active ? (
          <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
            <button
              type="button"
              onClick={handleManualCapture}
              className="inline-flex flex-1 items-center justify-center gap-1.5 whitespace-nowrap rounded-md bg-accent px-3 py-2 text-xs font-medium text-white hover:opacity-90 sm:flex-none sm:py-1.5"
            >
              <Sparkles className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              Capture &amp; Analyze
            </button>
            <button
              type="button"
              onClick={() => void handleFlipCamera()}
              className="inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-md border border-border bg-surfaceAlt px-2.5 py-2 text-xs font-medium text-ink hover:bg-border/60 sm:py-1.5"
              aria-label="Switch camera"
              title="Switch front / rear camera"
            >
              <RefreshCw className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span className="hidden sm:inline">Flip</span>
            </button>
            <button
              type="button"
              onClick={stopCamera}
              className="inline-flex flex-1 items-center justify-center gap-1.5 whitespace-nowrap rounded-md border border-severity-critical/40 bg-severity-critical/10 px-3 py-2 text-xs font-medium text-severity-critical sm:flex-none sm:py-1.5"
            >
              <Square className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              Stop Camera
            </button>
          </div>
        ) : undefined
      }
    >
      <div className="mb-4 rounded-md border border-border bg-surface px-3.5 py-2 text-xs text-inkMuted">
        Motion checks run locally in your browser at 2 FPS. Clicking{" "}
        <strong className="text-ink">Capture &amp; Analyze</strong> sends only 1 compressed
        snapshot for AI analysis.
      </div>

      {camError ? (
        <div className="mb-4 rounded-md border border-severity-critical/40 bg-severity-critical/10 px-4 py-3 text-xs text-severity-critical">
          {camError}
        </div>
      ) : null}

      {reviewError ? (
        <div className="mb-4 rounded-md border border-severity-medium/40 bg-severity-medium/10 px-4 py-2.5 text-xs text-severity-medium">
          {reviewError}
        </div>
      ) : null}

      <div className="grid gap-6 xl:grid-cols-[1fr_340px]">
        {/* Live Video Feed */}
        <div className="space-y-4">
          <div className={`relative overflow-hidden rounded-lg border border-border bg-[#090B0E] ${!active ? "min-h-[250px] sm:min-h-0" : ""}`}>
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              className={`aspect-video w-full object-cover ${facingMode === "user" ? "-scale-x-100" : ""}`}
            />
            {!active ? (
              <div className="absolute inset-0 flex flex-col items-center justify-center bg-canvas/95 p-5 text-center sm:p-6">
                <div className="flex h-10 w-10 items-center justify-center rounded-full bg-surfaceAlt text-inkMuted ring-1 ring-border sm:h-12 sm:w-12">
                  <Camera className="h-5 w-5 sm:h-6 sm:w-6" aria-hidden="true" />
                </div>
                <p className="mt-2.5 text-sm font-semibold sm:mt-3.5">Camera is off</p>
                <p className="mt-1 max-w-sm text-[11px] leading-relaxed text-inkMuted sm:text-xs">
                  Allow browser camera access to test live motion filtering, zone dwell triggers,
                  and instant AI snapshot analysis.
                </p>
                <button
                  type="button"
                  onClick={() => void startCamera()}
                  className="mt-3.5 inline-flex h-9 items-center gap-1.5 rounded-lg bg-ok px-4 text-xs font-semibold text-white transition-opacity hover:opacity-90 sm:mt-4"
                >
                  <Video className="h-4 w-4" aria-hidden="true" />
                  Start Live Camera
                </button>
              </div>
            ) : (
              <div
                className="pointer-events-none absolute border-2 border-dashed border-severity-critical bg-severity-critical/10"
                style={{
                  left: `${zone.x1 * 100}%`,
                  top: `${zone.y1 * 100}%`,
                  width: `${(zone.x2 - zone.x1) * 100}%`,
                  height: `${(zone.y2 - zone.y1) * 100}%`,
                }}
              >
                <span className="inline-block max-w-full truncate bg-severity-critical/90 px-1.5 py-0.5 font-mono text-[10px] text-white">
                  Restricted Zone · diff={lastMotionScore}
                </span>
              </div>
            )}
            <canvas ref={sampleCanvasRef} width={96} height={54} className="hidden" />
          </div>

          {/* Captured Live Incidents */}
          <section className="space-y-3">
            <h2 className="text-sm font-semibold">
              Captured Live Incidents ({incidents.length})
            </h2>
            {incidents.length === 0 ? (
              <div className="rounded-lg border border-dashed border-border bg-surface p-6 text-center text-xs text-inkMuted">
                Start your camera and wave inside the red zone for {minDwellSec}s (or click{" "}
                <strong>Capture &amp; Analyze</strong>) to create a real snapshot incident.
              </div>
            ) : (
              <div className="space-y-3">
                {incidents.map((inc) => (
                  <div
                    key={inc.id}
                    className="grid gap-4 rounded-lg border border-border bg-surface p-4 md:grid-cols-[220px_1fr]"
                  >
                    <img
                      src={inc.snapshotDataUrl}
                      alt={`Snapshot captured at ${inc.capturedAt}`}
                      className="aspect-video w-full rounded border border-border object-cover"
                    />
                    <div className="min-w-0 space-y-2.5 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="break-words font-mono font-semibold text-ink">
                          {inc.capturedAt} · {inc.triggerReason}
                        </span>
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                            inc.reviewStatus === "confirmed"
                              ? "border-ok/40 bg-ok/10 text-ok"
                              : inc.reviewStatus === "dismissed"
                                ? "border-severity-critical/40 bg-severity-critical/10 text-severity-critical"
                                : "border-severity-medium/40 bg-severity-medium/10 text-severity-medium"
                          }`}
                        >
                          {inc.reviewStatus === "confirmed"
                            ? "Confirmed"
                            : inc.reviewStatus === "dismissed"
                              ? "Dismissed"
                              : "Needs Review"}
                        </span>
                      </div>

                      {inc.aiResult ? (
                        <div className="space-y-1.5 rounded-md border border-ok/30 bg-ok/5 p-3">
                          <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[10px] text-ok">
                            <span className="break-words">
                              {inc.aiResult.model_name} · {inc.aiResult.latency_ms}ms ·{" "}
                              {inc.aiResult.input_tokens}+{inc.aiResult.output_tokens} tok · $
                              {inc.aiResult.estimated_cost_usd.toFixed(6)}
                              {inc.aiResult.cache_hit
                                ? ` · ${inc.aiResult.cache_hit_kind === "perceptual" ? "SMART" : "EXACT"} CACHE ($0)`
                                : ""}
                              {inc.aiResult.escalated ? " · ESCALATED" : ""}
                              {inc.aiResult.roi_cropped ? " · ZONE CROP" : ""}
                              {inc.aiResult.media_resolution === "MEDIA_RESOLUTION_LOW"
                                ? " · LOW-RES"
                                : ""}
                            </span>
                            <span>
                              {inc.aiResult.safety_checked ? "Safety Checked" : "Redacted"}
                            </span>
                          </div>
                          <p className="text-xs text-ink">{inc.aiResult.analysis.summary}</p>
                          {inc.aiResult.analysis.visible_objects.length > 0 ? (
                            <p className="text-[11px] text-inkMuted">
                              <strong className="text-ink">Visible:</strong>{" "}
                              {inc.aiResult.analysis.visible_objects.join(", ")}
                            </p>
                          ) : null}
                          {inc.aiResult.analysis.uncertainties.length > 0 ? (
                            <p className="text-[11px] text-inkMuted">
                              <strong className="text-severity-medium">Uncertainties:</strong>{" "}
                              {inc.aiResult.analysis.uncertainties.join(" ")}
                            </p>
                          ) : null}
                        </div>
                      ) : inc.aiError ? (
                        <p className="rounded border border-severity-critical/30 bg-severity-critical/10 px-2.5 py-1.5 text-[11px] text-severity-critical">
                          {inc.aiError}
                        </p>
                      ) : null}

                      <div className="flex flex-wrap items-center gap-2 pt-1">
                        <button
                          type="button"
                          disabled={inc.aiLoading}
                          onClick={() =>
                            analyzeIncidentWithGemini(
                              inc.id,
                              inc.snapshotDataUrl,
                              inc.triggerReason,
                              Boolean(inc.temporalMode)
                            )
                          }
                          className="inline-flex items-center gap-1 rounded bg-accent px-2.5 py-1 font-medium text-white hover:opacity-90 disabled:opacity-50"
                        >
                          {inc.aiLoading ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          ) : (
                            <Sparkles className="h-3.5 w-3.5" />
                          )}
                          Analyze Snapshot
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleLiveReview(inc, "confirmed")}
                          className="inline-flex items-center gap-1 rounded border border-ok/40 bg-ok/10 px-2.5 py-1 text-ok"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Confirm
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleLiveReview(inc, "dismissed")}
                          className="inline-flex items-center gap-1 rounded border border-severity-critical/40 bg-severity-critical/10 px-2.5 py-1 text-severity-critical"
                        >
                          <XCircle className="h-3.5 w-3.5" />
                          Dismiss
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>

        {/* Live Controls & Funnel Counters */}
        <aside className="space-y-4">
          <div className="card-surface p-4">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-inkMuted">
              Live Motion Gate Funnel
            </h3>
            <dl className="mt-3 grid grid-cols-2 gap-2.5 font-mono text-xs">
              <div className="rounded bg-canvas p-2.5">
                <dt className="text-[10px] text-inkMuted">Sampled</dt>
                <dd className="mt-0.5 text-lg font-semibold">{sampledFrames}</dd>
              </div>
              <div className="rounded bg-canvas p-2.5">
                <dt className="text-[10px] text-inkMuted">Motion Passed</dt>
                <dd className="mt-0.5 text-lg font-semibold text-accent">{motionPassedFrames}</dd>
              </div>
              <div className="rounded bg-canvas p-2.5">
                <dt className="text-[10px] text-inkMuted">Skipped %</dt>
                <dd className="mt-0.5 text-lg font-semibold text-ok">{skipPct}%</dd>
              </div>
              <div className="rounded bg-canvas p-2.5">
                <dt className="text-[10px] text-inkMuted">Current Diff</dt>
                <dd className="mt-0.5 text-lg font-semibold">{lastMotionScore}</dd>
              </div>
            </dl>
            {costStats ? (
              <div className="mt-3 space-y-1 border-t border-border pt-3 font-mono text-[11px] text-inkMuted">
                <div className="flex justify-between">
                  <span>Daily VLM Spend</span>
                  <span className="text-ink">
                    ${costStats.total_cost_usd.toFixed(4)} / ${costStats.daily_budget_usd.toFixed(2)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span>Cache Hits (Saved)</span>
                  <span className="text-ok">
                    {costStats.cache_hits} (${costStats.saved_cost_usd.toFixed(4)})
                  </span>
                </div>
                <div className="flex justify-between">
                  <span>Smart Cache / Escalations</span>
                  <span className="text-ink">
                    {costStats.perceptual_cache_hits ?? 0} / {costStats.escalations_to_flash ?? 0}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span>Activity Tracing</span>
                  <span className={costStats.langfuse_configured ? "text-ok" : "text-inkMuted"}>
                    {costStats.langfuse_configured ? "Active" : "Off"}
                  </span>
                </div>
              </div>
            ) : null}
          </div>

          <div className="card-surface space-y-3 p-4 text-xs">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-inkMuted">
              Rule Tuning Controls
            </h3>
            <div>
              <div className="flex justify-between">
                <label htmlFor="motion-th">Motion Threshold</label>
                <span className="font-mono">{motionThreshold}</span>
              </div>
              <input
                id="motion-th"
                type="range"
                min={3}
                max={45}
                value={motionThreshold}
                onChange={(e) => setMotionThreshold(Number(e.target.value))}
                className="mt-1 w-full accent-accent"
              />
            </div>
            <div>
              <div className="flex justify-between">
                <label htmlFor="dwell-s">Min Dwell (seconds)</label>
                <span className="font-mono">{minDwellSec}s</span>
              </div>
              <input
                id="dwell-s"
                type="range"
                min={0.5}
                max={5}
                step={0.5}
                value={minDwellSec}
                onChange={(e) => setMinDwellSec(Number(e.target.value))}
                className="mt-1 w-full accent-accent"
              />
            </div>
            <div>
              <div className="flex justify-between">
                <label htmlFor="cooldown-s">Cooldown (seconds)</label>
                <span className="font-mono">{cooldownSec}s</span>
              </div>
              <input
                id="cooldown-s"
                type="range"
                min={3}
                max={60}
                value={cooldownSec}
                onChange={(e) => setCooldownSec(Number(e.target.value))}
                className="mt-1 w-full accent-accent"
              />
            </div>

            <div className="border-t border-border pt-3">
              <label className="flex cursor-pointer items-center justify-between gap-2 text-[11px]">
                <span className="text-ink">Focus on Zone</span>
                <input
                  type="checkbox"
                  checked={cropToZone}
                  onChange={(e) => setCropToZone(e.target.checked)}
                  className="h-3.5 w-3.5 accent-accent"
                />
              </label>
              <p className="mt-1 text-[10px] text-inkMuted">
                Sends only the active zone on single-frame captures to reduce image size and cost.
              </p>
            </div>

            <div className="border-t border-border pt-3">
              <p className="mb-2 text-[11px] text-inkMuted">Quick Zone Presets</p>
              <div className="grid grid-cols-3 gap-1.5">
                <button
                  type="button"
                  onClick={() => setZone({ x1: 0.25, y1: 0.2, x2: 0.75, y2: 0.85 })}
                  className={`rounded-md border px-2 py-1.5 text-[11px] font-medium transition-colors ${
                    zone.x1 === 0.25
                      ? "border-accent bg-accent/15 text-ink"
                      : "border-border bg-canvas text-inkMuted hover:border-inkMuted/40 hover:text-ink"
                  }`}
                >
                  Center
                </button>
                <button
                  type="button"
                  onClick={() => setZone({ x1: 0.05, y1: 0.15, x2: 0.48, y2: 0.85 })}
                  className={`rounded-md border px-2 py-1.5 text-[11px] font-medium transition-colors ${
                    zone.x1 === 0.05
                      ? "border-accent bg-accent/15 text-ink"
                      : "border-border bg-canvas text-inkMuted hover:border-inkMuted/40 hover:text-ink"
                  }`}
                >
                  Left
                </button>
                <button
                  type="button"
                  onClick={() => setZone({ x1: 0.52, y1: 0.15, x2: 0.95, y2: 0.85 })}
                  className={`rounded-md border px-2 py-1.5 text-[11px] font-medium transition-colors ${
                    zone.x1 === 0.52
                      ? "border-accent bg-accent/15 text-ink"
                      : "border-border bg-canvas text-inkMuted hover:border-inkMuted/40 hover:text-ink"
                  }`}
                >
                  Right
                </button>
              </div>
            </div>
          </div>
        </aside>
      </div>
    </AppShell>
  );
}
