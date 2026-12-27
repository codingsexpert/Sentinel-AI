"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { AlertTriangle, CheckCircle2, PlayCircle, Search, ShieldAlert, XCircle } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { API_BASE_URL, readJsonSafe } from "@/lib/api/client";

interface PersistedIncident {
  id: string;
  incident_type: string;
  severity: string;
  status: string;
  summary: string;
  created_at: string;
  funnel_metrics?: {
    zone_name?: string;
    model_name?: string;
    input_tokens?: number;
    output_tokens?: number;
    estimated_cost_usd?: number;
  };
}

export default function IncidentsPage() {
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [severityFilter, setSeverityFilter] = useState("all");
  const [items, setItems] = useState<PersistedIncident[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reviewingId, setReviewingId] = useState<string | null>(null);

  const loadIncidents = useCallback(async () => {
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/live/incidents`, { cache: "no-store" });
      const body = await readJsonSafe<{ items?: PersistedIncident[] }>(res);
      setItems(Array.isArray(body?.items) ? body.items : []);
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? `Could not load incidents: ${err.message}`
          : "Could not load incidents. Please try again."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadIncidents();
  }, [loadIncidents]);

  async function handleReview(id: string, decision: "confirmed" | "dismissed") {
    setError(null);
    setReviewingId(id);
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/live/incidents/${id}/review`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ decision }),
      });
      await readJsonSafe(res);
      setItems((prev) =>
        prev.map((item) => (item.id === id ? { ...item, status: decision } : item))
      );
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? `Could not update review status: ${err.message}`
          : "Could not update review status."
      );
    } finally {
      setReviewingId(null);
    }
  }

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return items.filter((item) => {
      if (statusFilter !== "all" && item.status !== statusFilter) return false;
      if (severityFilter !== "all" && item.severity !== severityFilter) return false;
      if (q) {
        const hay = `${item.summary} ${item.funnel_metrics?.zone_name ?? ""} ${item.incident_type}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [items, query, statusFilter, severityFilter]);

  return (
    <AppShell
      title="Incidents & Review Queue"
      subtitle="Search, filter, inspect persisted events, and record human review decisions"
    >
      <div className="card-surface mb-4 flex flex-col gap-2 p-3 sm:flex-row sm:flex-wrap sm:items-center">
        <div className="relative min-w-0 w-full sm:flex-1">
          <Search
            className="absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-inkMuted"
            aria-hidden="true"
          />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by camera, zone, or summary..."
            className="h-9 w-full rounded-md border border-border bg-canvas py-1.5 pl-8 pr-3 text-xs outline-none focus:border-accent"
          />
        </div>
        <div className="flex w-full items-center gap-2 sm:w-auto">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="ui-select h-9 flex-1 sm:flex-none"
            aria-label="Filter by status"
          >
            <option value="all">All Statuses</option>
            <option value="needs_review">Needs Review</option>
            <option value="confirmed">Confirmed</option>
            <option value="dismissed">Dismissed</option>
          </select>
          <select
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value)}
            className="ui-select h-9 flex-1 sm:flex-none"
            aria-label="Filter by severity"
          >
            <option value="all">All Severities</option>
            <option value="low">Low</option>
            <option value="medium">Medium</option>
            <option value="high">High</option>
            <option value="critical">Critical</option>
          </select>
        </div>
      </div>

      {error ? (
        <div className="mb-4 flex items-center justify-between gap-3 rounded-lg border border-severity-critical/30 bg-severity-critical/10 px-4 py-2.5 text-xs text-severity-critical">
          <span className="flex items-start gap-2">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </span>
          <button
            type="button"
            onClick={() => {
              setLoading(true);
              void loadIncidents();
            }}
            className="shrink-0 rounded border border-severity-critical/40 px-2.5 py-1 text-[11px] font-medium hover:bg-severity-critical/10"
          >
            Retry
          </button>
        </div>
      ) : null}

      {loading ? (
        <div className="card-surface p-10 text-center text-xs text-inkMuted">
          Loading incidents...
        </div>
      ) : error && items.length === 0 ? null : filtered.length === 0 ? (
        <div className="card-surface p-10 text-center sm:p-12">
          <ShieldAlert className="mx-auto h-7 w-7 text-inkMuted" aria-hidden="true" />
          <h2 className="mt-3 text-sm font-semibold">
            {items.length === 0 ? "No live incidents recorded yet" : "No matching incidents"}
          </h2>
          <p className="mx-auto mt-1 max-w-md text-xs leading-relaxed text-inkMuted">
            {items.length === 0
              ? "Incidents captured from your live camera will automatically persist here for human review."
              : "Try clearing your search or status filters."}
          </p>
          {items.length === 0 ? (
            <Link
              href="/demo"
              className="mt-5 inline-flex h-9 items-center gap-1.5 rounded-lg border border-border bg-surfaceAlt px-4 text-xs font-medium transition-colors hover:bg-border/50"
            >
              <PlayCircle className="h-3.5 w-3.5" aria-hidden="true" />
              Open Demo Incident
            </Link>
          ) : null}
        </div>
      ) : (
        <div className="space-y-3">
          {filtered.map((item) => (
            <article key={item.id} className="card-surface p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="text-xs font-semibold text-ink">
                    {item.funnel_metrics?.zone_name ?? "Live Zone"} ·{" "}
                    <span className="font-mono font-normal text-inkMuted">
                      {new Date(item.created_at).toLocaleString()}
                    </span>
                  </p>
                  <p className="mt-1.5 text-xs leading-relaxed text-inkMuted">{item.summary}</p>
                </div>
                <span
                  className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                    item.status === "confirmed"
                      ? "border-ok/40 bg-ok/10 text-ok"
                      : item.status === "dismissed"
                        ? "border-severity-critical/40 bg-severity-critical/10 text-severity-critical"
                        : "border-severity-medium/40 bg-severity-medium/10 text-severity-medium"
                  }`}
                >
                  {item.status === "confirmed"
                    ? "Confirmed"
                    : item.status === "dismissed"
                      ? "Dismissed"
                      : "Needs Review"}
                </span>
              </div>
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-border pt-2.5 text-[11px]">
                <span className="font-mono text-inkMuted">
                  {item.funnel_metrics?.model_name ?? "AI"} ·{" "}
                  {(item.funnel_metrics?.input_tokens ?? 0) +
                    (item.funnel_metrics?.output_tokens ?? 0)}{" "}
                  tok · ${(item.funnel_metrics?.estimated_cost_usd ?? 0).toFixed(6)}
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={item.status === "confirmed" || reviewingId === item.id}
                    onClick={() => void handleReview(item.id, "confirmed")}
                    className="inline-flex items-center gap-1 rounded border border-ok/40 bg-ok/10 px-2.5 py-1 text-ok disabled:opacity-50"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Confirm
                  </button>
                  <button
                    type="button"
                    disabled={item.status === "dismissed" || reviewingId === item.id}
                    onClick={() => void handleReview(item.id, "dismissed")}
                    className="inline-flex items-center gap-1 rounded border border-severity-critical/40 bg-severity-critical/10 px-2.5 py-1 text-severity-critical disabled:opacity-50"
                  >
                    <XCircle className="h-3.5 w-3.5" />
                    Dismiss
                  </button>
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </AppShell>
  );
}
