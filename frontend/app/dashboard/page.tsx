"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  BookOpenCheck,
  Camera,
  PlayCircle,
  ShieldAlert,
  ShieldCheck,
  Video,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { BackendStatusBadge } from "@/components/BackendStatusBadge";
import { API_BASE_URL, type HealthResponse } from "@/lib/api/client";

interface CostStats {
  calls: number;
  cache_hits: number;
  total_cost_usd: number;
  saved_cost_usd: number;
  daily_budget_usd: number;
  remaining_budget_usd: number;
}

const QUICK_ACTIONS = [
  {
    href: "/live",
    title: "Live Camera Feed",
    desc: "Monitor your live camera feed with motion filtering and instant AI analysis.",
    icon: Video,
    badge: "LIVE",
  },
  {
    href: "/cameras",
    title: "Cameras & Zones",
    desc: "Manage cameras, upload clips, and draw polygon zones or tripwires.",
    icon: Camera,
  },
  {
    href: "/policies",
    title: "Policies & Search",
    desc: "Test Hybrid Search retrieval across security SOPs and schedules.",
    icon: BookOpenCheck,
  },
  {
    href: "/demo",
    title: "Demo Incident",
    desc: "Walk through a sample incident with scrubber and review actions.",
    icon: PlayCircle,
  },
];

export default function DashboardPage() {
  const [costStats, setCostStats] = useState<CostStats | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [needsReviewCount, setNeedsReviewCount] = useState<number>(0);

  useEffect(() => {
    const controller = new AbortController();

    fetch(`${API_BASE_URL}/api/v1/live/cost-stats`, {
      signal: controller.signal,
      cache: "no-store",
    })
      .then((res) => (res.ok ? (res.json() as Promise<CostStats>) : null))
      .then((data) => {
        if (data) setCostStats(data);
      })
      .catch(() => {});

    fetch(`${API_BASE_URL}/api/v1/health`, {
      signal: controller.signal,
      cache: "no-store",
    })
      .then((res) => (res.ok ? (res.json() as Promise<HealthResponse>) : null))
      .then((data) => {
        if (data) setHealth(data);
      })
      .catch(() => {});

    fetch(`${API_BASE_URL}/api/v1/live/incidents?limit=50`, {
      signal: controller.signal,
      cache: "no-store",
    })
      .then((res) => (res.ok ? res.json() : null))
      .then((body) => {
        const items = Array.isArray(body?.items) ? body.items : [];
        const pending = items.filter(
          (i: { status?: string }) => i.status === "needs_review"
        ).length;
        setNeedsReviewCount(pending);
      })
      .catch(() => {});

    return () => controller.abort();
  }, []);

  const spendPct =
    costStats && costStats.daily_budget_usd > 0
      ? Math.min(100, (costStats.total_cost_usd / costStats.daily_budget_usd) * 100)
      : 0;

  return (
    <AppShell
      title="Operations Dashboard"
      subtitle="Real-time monitoring overview & incident triage"
      actions={<BackendStatusBadge />}
    >
      {/* Operational KPI Row */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="card-surface p-5">
          <p className="text-xs font-medium text-inkMuted">Needs Review</p>
          <p className="mt-2 font-mono text-2xl font-semibold tracking-tight tabular-nums">
            {needsReviewCount}
          </p>
          <p className="mt-2 text-[11px] text-inkMuted">
            {needsReviewCount === 0 ? "All caught up" : "Pending human triage"}
          </p>
        </div>

        <div className="card-surface p-5">
          <p className="text-xs font-medium text-inkMuted">VLM Calls Today</p>
          <p className="mt-2 font-mono text-2xl font-semibold tracking-tight tabular-nums">
            {costStats ? costStats.calls : "—"}
          </p>
          <p className="mt-2 text-[11px] font-medium text-ok">
            {costStats
              ? `${costStats.cache_hits} cache hits saved`
              : "Connecting to telemetry"}
          </p>
        </div>

        <div className="card-surface p-5">
          <div className="flex items-center justify-between text-xs font-medium text-inkMuted">
            <span>Daily VLM Spend</span>
            {costStats ? (
              <span className="font-mono text-[10px] font-normal">
                cap ${costStats.daily_budget_usd.toFixed(2)}
              </span>
            ) : null}
          </div>
          <p className="mt-2 font-mono text-2xl font-semibold tracking-tight tabular-nums">
            {costStats ? `$${costStats.total_cost_usd.toFixed(4)}` : "—"}
          </p>
          <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-surfaceAlt">
            <div
              className="h-full rounded-full bg-ok transition-all"
              style={{ width: `${Math.max(spendPct > 0 ? 4 : 0, spendPct)}%` }}
            />
          </div>
        </div>

        <div className="card-surface p-5">
          <p className="text-xs font-medium text-inkMuted">Active Model</p>
          <p className="mt-2 text-2xl font-semibold tracking-tight capitalize">
            {health ? health.vlm_provider : "—"}
          </p>
          <p className="mt-2 inline-flex items-center gap-1 text-[11px] text-inkMuted">
            <ShieldCheck className="h-3.5 w-3.5 text-ok" aria-hidden="true" />
            {health?.vlm_provider === "gemini"
              ? "Active · Human review"
              : "Preview mode · Human review"}
          </p>
        </div>
      </div>

      {/* Main Content Grid (equal height aligned) */}
      <div className="mt-6 grid items-stretch gap-6 lg:grid-cols-[1.25fr_1fr]">
        {/* Recent Incidents */}
        <section className="card-surface flex flex-col p-5">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold">Recent Incidents</h2>
            <Link
              href="/incidents"
              className="text-xs font-medium text-accent hover:underline"
            >
              View all
            </Link>
          </div>

          <div className="mt-4 flex flex-1 flex-col items-center justify-center rounded-lg border border-dashed border-border bg-canvas/50 px-6 py-12 text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-full bg-surfaceAlt text-inkMuted ring-1 ring-border">
              <ShieldAlert className="h-6 w-6" aria-hidden="true" />
            </div>
            <p className="mt-4 text-sm font-semibold">No incidents pending review</p>
            <p className="mx-auto mt-1.5 max-w-sm text-xs leading-relaxed text-inkMuted">
              Start your live camera feed or upload a video clip to generate
              timestamped, evidence-backed alerts.
            </p>
            <div className="mt-5 flex justify-center">
              <Link
                href="/live"
                className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-ok px-4 text-xs font-semibold text-white transition-opacity hover:opacity-90"
              >
                <Video className="h-3.5 w-3.5" aria-hidden="true" />
                Start Live Camera
              </Link>
            </div>
          </div>
        </section>

        {/* Quick Actions */}
        <section className="card-surface flex flex-col p-5">
          <h2 className="text-sm font-semibold">Workspace Actions</h2>
          <div className="mt-4 flex flex-1 flex-col justify-between gap-2.5">
            {QUICK_ACTIONS.map(({ href, title, desc, icon: Icon, badge }) => (
              <Link
                key={href}
                href={href}
                className="group flex items-center gap-3.5 rounded-lg border border-border bg-canvas/60 p-3.5 transition-all hover:border-accent/50 hover:bg-surfaceAlt"
              >
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-surfaceAlt text-accent ring-1 ring-border transition-colors group-hover:bg-accent/15">
                  <Icon className="h-4 w-4" aria-hidden="true" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <p className="text-xs font-semibold text-ink">{title}</p>
                    {badge ? (
                      <span className="rounded bg-ok/15 px-1.5 py-0.5 font-mono text-[10px] font-medium text-ok">
                        {badge}
                      </span>
                    ) : null}
                  </div>
                  <p className="mt-0.5 text-[11px] leading-relaxed text-inkMuted">
                    {desc}
                  </p>
                </div>
                <ArrowRight
                  className="h-4 w-4 shrink-0 text-inkMuted transition-transform group-hover:translate-x-0.5 group-hover:text-ink"
                  aria-hidden="true"
                />
              </Link>
            ))}
          </div>
        </section>
      </div>
    </AppShell>
  );
}
