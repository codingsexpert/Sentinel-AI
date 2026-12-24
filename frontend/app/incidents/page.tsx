"use client";

import Link from "next/link";
import { useState } from "react";
import { PlayCircle, Search, ShieldAlert } from "lucide-react";
import { AppShell } from "@/components/AppShell";

export default function IncidentsPage() {
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [severityFilter, setSeverityFilter] = useState("all");

  return (
    <AppShell
      title="Incidents & Review Queue"
      subtitle="Search, filter, inspect timestamped evidence, and record human review decisions"
      actions={
        <Link
          href="/demo"
          className="inline-flex items-center gap-1.5 rounded-md bg-accent px-3 py-1.5 text-xs font-medium text-white hover:opacity-90"
        >
          <PlayCircle className="h-3.5 w-3.5" aria-hidden="true" />
          View Demo Incident
        </Link>
      }
    >
      <div className="mb-4 flex flex-wrap items-center gap-2 rounded-lg border border-border bg-surface p-3">
        <div className="relative min-w-[220px] flex-1">
          <Search
            className="absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-inkMuted"
            aria-hidden="true"
          />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by camera, zone, or summary..."
            className="w-full rounded-md border border-border bg-canvas py-1.5 pl-8 pr-3 text-xs outline-none focus:border-accent"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-md border border-border bg-canvas px-2.5 py-1.5 text-xs outline-none focus:border-accent"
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
          className="rounded-md border border-border bg-canvas px-2.5 py-1.5 text-xs outline-none focus:border-accent"
          aria-label="Filter by severity"
        >
          <option value="all">All Severities</option>
          <option value="low">Low</option>
          <option value="medium">Medium</option>
          <option value="high">High</option>
          <option value="critical">Critical</option>
        </select>
      </div>

      <div className="rounded-lg border border-dashed border-border bg-surface p-10 text-center">
        <ShieldAlert className="mx-auto h-7 w-7 text-inkMuted" aria-hidden="true" />
        <h2 className="mt-3 text-sm font-semibold">No live organization incidents yet</h2>
        <p className="mx-auto mt-1 max-w-md text-xs leading-relaxed text-inkMuted">
          Incidents captured from your live camera or uploaded video clips will appear here for
          review, confirmation, or dismissal.
        </p>
        <Link
          href="/demo"
          className="mt-4 inline-flex items-center gap-1.5 rounded-md border border-border bg-surfaceAlt px-3.5 py-1.5 text-xs font-medium hover:bg-border/60"
        >
          <PlayCircle className="h-3.5 w-3.5" aria-hidden="true" />
          Open Clearly Labeled Demo Walkthrough
        </Link>
      </div>
    </AppShell>
  );
}
