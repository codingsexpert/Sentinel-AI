"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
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
import { fetchApi, type HealthResponse } from "@/lib/api/client";

interface CostStats {
  calls: number;
  cache_hits: number;
  total_cost_usd: number;
  saved_cost_usd: number;
  daily_budget_usd: number;
  remaining_budget_usd: number;
}

interface RecentIncident {
  id: string;
  severity: string;
  status: string;
  summary: string;
  created_at: string;
  funnel_metrics?: {
    zone_name?: string;
    model_name?: string;
  };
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
  const [recentIncidents, setRecentIncidents] = useState<RecentIncident[]>([]);
  const [needsReviewCount, setNeedsReviewCount] = useState<number>(0);
  const [loadingIncidents, setLoadingIncidents] = useState<boolean>(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;

    async function load() {
      const [statsRes, healthRes, incRes] = await Promise.allSettled([
        fetchApi<CostStats>("/api/v1/live/cost-stats", { signal: controller.signal }),
        fetchApi<HealthResponse>("/api/v1/health", { signal: controller.signal }),
        fetchApi<{ items?: RecentIncident[] }>("/api/v1/live/incidents?limit=50", {
          signal: controller.signal,
        }),
      ]);

      if (cancelled || controller.signal.aborted) return;

      const errors: string[] = [];

      if (statsRes.status === "fulfilled") {
        setCostStats(statsRes.value);
      } else {
        errors.push("cost telemetry");
      }

      if (healthRes.status === "fulfilled") {
        setHealth(healthRes.value);
      } else {
        errors.push("system health");
      }

      if (incRes.status === "fulfilled") {
        const items = Array.isArray(incRes.value?.items) ? incRes.value.items : [];
        const pending = items.filter((i) => i.status === "needs_review");
        setNeedsReviewCount(pending.length);
        setRecentIncidents(items.slice(0, 4));
      } else {
        errors.push("recent incidents");
      }

      if (errors.length > 0) {
        setLoadError(`Could not load ${errors.join(", ")}. Backend may be warming up — try refreshing.`);
      } else {
        setLoadError(null);
      }
      setLoadingIncidents(false);
    }

    void load();
    return () => {
      cancelled = true;
      controller.abort();
    };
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
      {loadError ? (
        <div className="mb-4 flex items-start gap-2 rounded-lg border border-severity-medium/40 bg-severity-medium/10 px-3.5 py-2.5 text-xs text-severity-medium">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{loadError}</span>
        </div>
      ) : null}

      {/* Operational KPI Row */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 sm:gap-4 lg:grid-cols-4">
        <div className="card-surface p-4 sm:p-5">
          <p className="text-xs font-medium text-inkMuted">Needs Review</p>
          <p className="mt-2 font-mono text-2xl font-semibold tracking-tight tabular-nums">
            {loadingIncidents ? "—" : needsReviewCount}
          </p>
          <p className="mt-2 text-[11px] text-inkMuted">
            {loadingIncidents
              ? "Checking review queue"
              : needsReviewCount === 0
                ? "All caught up"
                : "Pending human triage"}
          </p>
        </div>

        <div className="card-surface p-4 sm:p-5">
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

        <div className="card-surface p-4 sm:p-5">
          <div className="flex items-center justify-between gap-2 text-xs font-medium text-inkMuted">
            <span className="truncate">Daily VLM Spend</span>
            {costStats ? (
              <span className="shrink-0 font-mono text-[10px] font-normal">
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

        <div className="card-surface p-4 sm:p-5">
          <p className="text-xs font-medium text-inkMuted">Active Model</p>
          <p className="mt-2 truncate text-2xl font-semibold tracking-tight capitalize">
            {health ? health.vlm_provider : "—"}
          </p>
          <p className="mt-2 inline-flex items-center gap-1 text-[11px] text-inkMuted">
            <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-ok" aria-hidden="true" />
            <span className="truncate">
              {health?.vlm_provider === "gemini"
                ? "Active · Human review"
                : "Preview mode · Human review"}
            </span>
          </p>
        </div>
      </div>

      {/* Main Content Grid (equal height aligned) */}
      <div className="mt-5 grid items-stretch gap-4 sm:mt-6 sm:gap-6 lg:grid-cols-[1.25fr_1fr]">
        {/* Recent Incidents */}
        <section className="card-surface flex min-w-0 flex-col p-4 sm:p-5">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold">Recent Incidents</h2>
            <Link
              href="/incidents"
              className="shrink-0 text-xs font-medium text-accent hover:underline"
            >
              View all
            </Link>
          </div>

          {loadingIncidents ? (
            <div className="mt-4 flex flex-1 items-center justify-center rounded-lg border border-dashed border-border bg-canvas/50 px-4 py-10 text-center text-xs text-inkMuted">
              Loading recent incidents...
            </div>
          ) : recentIncidents.length > 0 ? (
            <ul className="mt-4 flex-1 space-y-2.5">
              {recentIncidents.map((inc) => (
                <li key={inc.id}>
                  <Link
                    href="/incidents"
                    className="block rounded-lg border border-border bg-canvas/60 p-3 transition-colors hover:border-accent/50 hover:bg-surfaceAlt"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="min-w-0 truncate text-xs font-semibold text-ink">
                        {inc.funnel_metrics?.zone_name ?? "Live Zone"}
                      </p>
                      <span
                        className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                          inc.status === "confirmed"
                            ? "border-ok/40 bg-ok/10 text-ok"
                            : inc.status === "dismissed"
                              ? "border-severity-critical/40 bg-severity-critical/10 text-severity-critical"
                              : "border-severity-medium/40 bg-severity-medium/10 text-severity-medium"
                        }`}
                      >
                        {inc.status === "confirmed"
                          ? "Confirmed"
                          : inc.status === "dismissed"
                            ? "Dismissed"
                            : "Needs Review"}
                      </span>
                    </div>
                    <p className="mt-1 line-clamp-2 text-[11px] leading-relaxed text-inkMuted">
                      {inc.summary}
                    </p>
                    <p className="mt-1.5 font-mono text-[10px] text-inkMuted/80">
                      {new Date(inc.created_at).toLocaleString()}
                      {inc.funnel_metrics?.model_name
                        ? ` · ${inc.funnel_metrics.model_name}`
                        : ""}
                    </p>
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <div className="mt-4 flex flex-1 flex-col items-center justify-center rounded-lg border border-dashed border-border bg-canvas/50 px-5 py-10 text-center sm:px-6 sm:py-12">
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
          )}
        </section>

        {/* Quick Actions */}
        <section className="card-surface flex min-w-0 flex-col p-4 sm:p-5">
          <h2 className="text-sm font-semibold">Workspace Actions</h2>
          <div className="mt-4 flex flex-1 flex-col justify-between gap-2.5">
            {QUICK_ACTIONS.map(({ href, title, desc, icon: Icon, badge }) => (
              <Link
                key={href}
                href={href}
                className="group flex items-center gap-3 rounded-lg border border-border bg-canvas/60 p-3 transition-all hover:border-accent/50 hover:bg-surfaceAlt sm:gap-3.5 sm:p-3.5"
              >
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-surfaceAlt text-accent ring-1 ring-border transition-colors group-hover:bg-accent/15">
                  <Icon className="h-4 w-4" aria-hidden="true" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-1.5">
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
