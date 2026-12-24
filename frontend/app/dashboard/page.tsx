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
    desc: "Monitor your Mac camera with motion gating and instant Gemini analysis.",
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
    title: "Policies & RAG",
    desc: "Test Hybrid Search retrieval across security SOPs and restricted hours.",
    icon: BookOpenCheck,
  },
  {
    href: "/demo",
    title: "Demo Incident",
    desc: "Walk through a labeled sample incident with scrubber and review actions.",
    icon: PlayCircle,
  },
];

export default function DashboardPage() {
  const [costStats, setCostStats] = useState<CostStats | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);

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
        <div className="rounded-lg border border-border bg-surface p-4">
          <p className="text-xs text-inkMuted">Needs Review</p>
          <p className="mt-2 font-mono text-2xl font-semibold">0</p>
          <Link
            href="/incidents"
            className="mt-1 inline-flex items-center gap-1 text-[11px] text-accent hover:underline"
          >
            Open incident queue
            <ArrowRight className="h-3 w-3" aria-hidden="true" />
          </Link>
        </div>

        <div className="rounded-lg border border-border bg-surface p-4">
          <p className="text-xs text-inkMuted">VLM Calls Today</p>
          <p className="mt-2 font-mono text-2xl font-semibold">
            {costStats ? costStats.calls : "—"}
          </p>
          <p className="mt-1 font-mono text-[11px] text-ok">
            {costStats
              ? `${costStats.cache_hits} cache hits saved`
              : "Connecting to telemetry"}
          </p>
        </div>

        <div className="rounded-lg border border-border bg-surface p-4">
          <div className="flex items-center justify-between text-xs text-inkMuted">
            <span>Daily VLM Spend</span>
            {costStats ? (
              <span className="font-mono text-[10px]">
                cap ${costStats.daily_budget_usd.toFixed(2)}
              </span>
            ) : null}
          </div>
          <p className="mt-2 font-mono text-2xl font-semibold">
            {costStats ? `$${costStats.total_cost_usd.toFixed(4)}` : "—"}
          </p>
          <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-surfaceAlt">
            <div
              className="h-full rounded-full bg-ok transition-all"
              style={{ width: `${Math.max(spendPct > 0 ? 4 : 0, spendPct)}%` }}
            />
          </div>
        </div>

        <div className="rounded-lg border border-border bg-surface p-4">
          <p className="text-xs text-inkMuted">Active Pipeline</p>
          <p className="mt-2 font-mono text-lg font-semibold capitalize">
            {health ? `${health.vlm_provider} · ${health.vision_provider}` : "—"}
          </p>
          <p className="mt-1 inline-flex items-center gap-1 text-[11px] text-inkMuted">
            <ShieldCheck className="h-3 w-3 text-ok" aria-hidden="true" />
            Human review required
          </p>
        </div>
      </div>

      {/* Main Content Grid */}
      <div className="mt-6 grid gap-6 lg:grid-cols-[1.2fr_1fr]">
        {/* Recent Incidents */}
        <section className="rounded-lg border border-border bg-surface p-5">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold">Recent Incidents</h2>
            <Link
              href="/incidents"
              className="text-xs text-accent hover:underline"
            >
              View all
            </Link>
          </div>

          <div className="mt-4 rounded-lg border border-dashed border-border bg-canvas/50 px-6 py-10 text-center">
            <ShieldAlert
              className="mx-auto h-7 w-7 text-inkMuted"
              aria-hidden="true"
            />
            <p className="mt-3 text-sm font-medium">No incidents pending review</p>
            <p className="mx-auto mt-1 max-w-sm text-xs leading-relaxed text-inkMuted">
              Start your live camera feed or upload a video clip to generate
              timestamped, evidence-backed alerts.
            </p>
            <div className="mt-4 flex flex-wrap justify-center gap-2">
              <Link
                href="/live"
                className="inline-flex items-center gap-1.5 rounded-md bg-ok px-3.5 py-1.5 text-xs font-semibold text-canvas hover:opacity-90"
              >
                <Video className="h-3.5 w-3.5" aria-hidden="true" />
                Start Live Camera
              </Link>
              <Link
                href="/demo"
                className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surfaceAlt px-3.5 py-1.5 text-xs font-medium hover:bg-border/60"
              >
                <PlayCircle className="h-3.5 w-3.5" aria-hidden="true" />
                Inspect Demo Incident
              </Link>
            </div>
          </div>
        </section>

        {/* Quick Actions */}
        <section className="rounded-lg border border-border bg-surface p-5">
          <h2 className="text-sm font-semibold">Workspace Actions</h2>
          <div className="mt-3 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-1">
            {QUICK_ACTIONS.map(({ href, title, desc, icon: Icon, badge }) => (
              <Link
                key={href}
                href={href}
                className="group flex items-start gap-3 rounded-md border border-border bg-canvas/40 p-3 transition-colors hover:border-accent/60 hover:bg-surfaceAlt"
              >
                <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-surfaceAlt text-accent group-hover:bg-accent/15">
                  <Icon className="h-4 w-4" aria-hidden="true" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <p className="text-xs font-semibold text-ink">{title}</p>
                    {badge ? (
                      <span className="rounded bg-ok/15 px-1.5 py-0.5 font-mono text-[10px] text-ok">
                        {badge}
                      </span>
                    ) : null}
                  </div>
                  <p className="mt-0.5 text-[11px] leading-relaxed text-inkMuted">
                    {desc}
                  </p>
                </div>
                <ArrowRight
                  className="mt-1 h-3.5 w-3.5 shrink-0 text-inkMuted transition-transform group-hover:translate-x-0.5 group-hover:text-ink"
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
