import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { BackendStatusBadge } from "@/components/BackendStatusBadge";

const KPI_CARDS = [
  { label: "Synthetic CV F1", value: "100%", note: "synthetic-v1 (baseline 50%)" },
  { label: "Motion Skip Rate", value: "48.2%", note: "29 / 56 frames inferred" },
  { label: "Ungrounded Leak", value: "0.0%", note: "Cyclic verifier (baseline 66.7%)" },
  { label: "Supabase Tables", value: "18 / 18", note: "RLS + Hybrid RRF RPC live" },
];

export default function DashboardPage() {
  return (
    <AppShell
      title="Operations Dashboard"
      subtitle="Organization-scoped monitoring overview (Phase 1 Foundation)"
      actions={<BackendStatusBadge />}
    >
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {KPI_CARDS.map((card) => (
          <div
            key={card.label}
            className="rounded-lg border border-border bg-surface p-4"
          >
            <p className="text-xs text-inkMuted">{card.label}</p>
            <p className="mt-2 font-mono text-2xl font-semibold">{card.value}</p>
            <p className="mt-1 text-[11px] text-inkMuted">{card.note}</p>
          </div>
        ))}
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <div className="rounded-lg border border-border bg-surface p-5">
          <h2 className="text-sm font-semibold">Build Progress</h2>
          <ul className="mt-3 space-y-2 text-xs text-inkMuted">
            <li className="text-ok">✓ Phase 0 — Repo scaffold, ADRs, env templates</li>
            <li className="text-ok">✓ Phase 1 — Auth, 2-role org model, RLS migration, app shell</li>
            <li className="text-ok">✓ Phase 2 — Cameras, secure upload, job tracking, Zone/Tripwire Drawer</li>
            <li className="text-ok">✓ Phase 3 — 3-stage CV pipeline (Motion Gate + ONNX YOLO + ByteTrack)</li>
            <li className="text-ok">✓ Phase 4 — Timeline scrubber, cost funnel card, review flow & /demo</li>
            <li className="text-ok">✓ Phase 5 — Hybrid RAG (pgvector + tsvector + RRF) & VLM adapter</li>
            <li className="text-ok">✓ Phase 6 — Cyclic LangGraph & deterministic grounding verifier</li>
            <li className="text-ok">✓ Phase 7 — Reproducible eval/ benchmarks & /benchmarks UI</li>
            <li className="text-ok">✓ Phase 8 — Docker-free deployment config, demo script & README</li>
          </ul>
        </div>

        <div className="rounded-lg border border-border bg-surface p-5">
          <h2 className="text-sm font-semibold">Quick Start</h2>
          <p className="mt-2 text-xs leading-relaxed text-inkMuted">
            Phase 1 foundation is active. Connect a Supabase project in{" "}
            <code className="rounded bg-surfaceAlt px-1 py-0.5 font-mono text-[11px]">
              frontend/.env.local
            </code>{" "}
            and{" "}
            <code className="rounded bg-surfaceAlt px-1 py-0.5 font-mono text-[11px]">
              backend/.env
            </code>{" "}
            to enable live Auth & RLS queries.
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            <Link
              href="/live"
              className="rounded-md bg-ok px-3 py-1.5 text-xs font-semibold text-canvas hover:opacity-90"
            >
              Test Mac Camera Live
            </Link>
            <Link
              href="/cameras"
              className="rounded-md border border-border bg-surfaceAlt px-3 py-1.5 text-xs font-medium hover:bg-border/60"
            >
              View Cameras
            </Link>
            <Link
              href="/policies"
              className="rounded-md border border-border bg-surfaceAlt px-3 py-1.5 text-xs font-medium hover:bg-border/60"
            >
              Policies & RAG
            </Link>
            <Link
              href="/demo"
              className="rounded-md bg-accent px-3 py-1.5 text-xs font-medium text-white hover:opacity-90"
            >
              Open Demo Mode
            </Link>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
