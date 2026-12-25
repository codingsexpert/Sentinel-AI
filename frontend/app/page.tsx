import Link from "next/link";
import { ArrowRight, Layers, PlayCircle, ShieldCheck, SearchCheck } from "lucide-react";
import { ThemeToggle } from "@/components/ThemeToggle";

const PILLARS = [
  {
    icon: Layers,
    title: "3-Stage Cascade Pipeline",
    desc: "OpenCV motion gating skips static frames before ONNX YOLO11n + ByteTrack, triggering only 1 storyboard VLM call per deduplicated incident.",
  },
  {
    icon: SearchCheck,
    title: "Hybrid Search RAG",
    desc: "pgvector (HNSW) + Postgres tsvector (GIN) fused with Reciprocal Rank Fusion (RRF) inside a single tenant-isolated SQL function.",
  },
  {
    icon: ShieldCheck,
    title: "Deterministic Grounding",
    desc: "Cyclic LangGraph verifies every cited evidence ID, timestamp offset, and policy match against database records before human review.",
  },
];

export default function HomePage() {
  return (
    <main className="min-h-screen bg-canvas text-ink">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4 sm:px-6 sm:py-5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-md bg-accent/15 text-accent">
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          </div>
          <span className="text-sm font-semibold tracking-tight">SentinelAI</span>
        </div>
        <div className="flex items-center gap-2.5">
          <ThemeToggle />
          <Link
            href="/dashboard"
            className="inline-flex items-center gap-1.5 rounded-md bg-accent px-3.5 py-1.5 text-sm font-medium text-white transition-opacity hover:opacity-90"
          >
            Dashboard
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
      </header>

      <section className="mx-auto max-w-6xl px-4 pb-14 pt-8 sm:px-6 sm:pb-16 sm:pt-12">
        <p className="inline-flex rounded-full border border-border bg-surface px-3 py-1 font-mono text-[11px] text-inkMuted sm:text-xs">
          Evidence-First Video Intelligence · No Facial Recognition
        </p>
        <h1 className="mt-5 max-w-3xl text-3xl font-semibold leading-tight tracking-tight sm:text-5xl">
          Turn raw CCTV footage into verified, policy-grounded incidents.
        </h1>
        <p className="mt-4 max-w-2xl text-sm leading-relaxed text-inkMuted sm:text-base">
          Built for incident triage with human review: motion-gated frame
          filtering, footpoint zone rules, ByteTrack deduplication, Hybrid RRF
          policy retrieval, and deterministic grounding verification.
        </p>

        <div className="mt-8 flex flex-col gap-2.5 sm:flex-row sm:flex-wrap sm:items-center sm:gap-3">
          <Link
            href="/live"
            className="inline-flex w-full items-center justify-center gap-2 rounded-md bg-ok px-4 py-2.5 text-sm font-semibold text-white transition-opacity hover:opacity-90 sm:w-auto"
          >
            Open Live Camera
          </Link>
          <Link
            href="/demo"
            className="inline-flex w-full items-center justify-center gap-2 rounded-md bg-ink px-4 py-2.5 text-sm font-medium text-canvas transition-opacity hover:opacity-90 sm:w-auto"
          >
            <PlayCircle className="h-4 w-4" aria-hidden="true" />
            Try Demo Mode
          </Link>
          <Link
            href="/dashboard"
            className="inline-flex w-full items-center justify-center gap-2 rounded-md border border-border bg-surface px-4 py-2.5 text-sm font-medium text-ink transition-colors hover:bg-surfaceAlt sm:w-auto"
          >
            Open Operations Console
          </Link>
        </div>

        <div className="mt-14 grid gap-4 md:grid-cols-3">
          {PILLARS.map(({ icon: Icon, title, desc }) => (
            <div
              key={title}
              className="rounded-lg border border-border bg-surface p-5"
            >
              <Icon className="h-5 w-5 text-accent" aria-hidden="true" />
              <h2 className="mt-3 text-sm font-semibold">{title}</h2>
              <p className="mt-1.5 text-sm leading-relaxed text-inkMuted">
                {desc}
              </p>
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}
