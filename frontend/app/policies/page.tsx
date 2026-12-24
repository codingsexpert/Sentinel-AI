"use client";

import { useMemo, useState } from "react";
import { BookOpenCheck, Search } from "lucide-react";
import { AppShell } from "@/components/AppShell";

interface DemoPolicy {
  code: string;
  title: string;
  content: string;
}

const SAMPLE_POLICIES: DemoPolicy[] = [
  {
    code: "SOP-104",
    title: "After-Hours Restricted Area Protocol",
    content:
      "Zone A is restricted between 22:00 and 06:00 UTC. Any person detected requires human review before escalation.",
  },
  {
    code: "SOP-010",
    title: "General Warehouse Access",
    content:
      "Staff entering loading and storage areas must wear high-visibility vests during active shifts.",
  },
  {
    code: "SOP-208",
    title: "Loading Bay Vehicle Staging",
    content:
      "Delivery trucks may remain staged in Loading Bay B for up to 45 minutes with hazard lights enabled.",
  },
];

function tokenize(text: string): string[] {
  return (text.toLowerCase().match(/[a-z0-9]+(?:[-_][a-z0-9]+)*/g) ?? []);
}

export default function PoliciesPage() {
  const [query, setQuery] = useState("SOP-104 restricted zone 22:00");
  const [mode, setMode] = useState<"hybrid" | "vector" | "fts">("hybrid");

  const ranked = useMemo(() => {
    const qToks = tokenize(query);
    if (qToks.length === 0) return [];
    const scored = SAMPLE_POLICIES.map((p) => {
      const docText = `${p.code} ${p.title} ${p.content}`;
      const dToks = tokenize(docText);
      const dSet = new Set(dToks);
      const overlap = qToks.filter((t) => dSet.has(t)).length;
      const vecScore = overlap / Math.max(1, Math.sqrt(qToks.length * dSet.size));
      const ftsScore = qToks.reduce((sum, t) => {
        if (!dSet.has(t)) return sum;
        const exactBonus = /\d|-/.test(t) ? 2.5 : 1.0;
        return sum + exactBonus;
      }, 0);
      return { ...p, vecScore, ftsScore };
    });

    const vecOrder = [...scored].sort((a, b) => b.vecScore - a.vecScore);
    const ftsOrder = [...scored].sort((a, b) => b.ftsScore - a.ftsScore);
    const k = 60;

    return scored
      .map((item) => {
        const vr = item.vecScore > 0 ? vecOrder.findIndex((x) => x.code === item.code) + 1 : null;
        const fr = item.ftsScore > 0 ? ftsOrder.findIndex((x) => x.code === item.code) + 1 : null;
        const rrf = (vr ? 1 / (k + vr) : 0) + (fr ? 1 / (k + fr) : 0);
        return { ...item, vr, fr, rrf };
      })
      .sort((a, b) => {
        if (mode === "vector") return b.vecScore - a.vecScore;
        if (mode === "fts") return b.ftsScore - a.ftsScore;
        return b.rrf - a.rrf;
      });
  }, [query, mode]);

  return (
    <AppShell
      title="Policies & Hybrid RAG Playground"
      subtitle="Phase 5 — Compare Vector vs Full-Text (tsvector) vs Reciprocal Rank Fusion (RRF)"
    >
      <div className="mb-4 rounded-md border border-severity-medium/30 bg-severity-medium/10 px-3 py-2 text-xs text-severity-medium">
        Interactive client preview using 3 sample SOPs. Production retrieval runs inside Supabase
        Postgres via <code className="font-mono">match_policy_chunks_hybrid</code> RPC (HNSW + GIN
        + RRF), strictly isolated by <code className="font-mono">organization_id</code>.
      </div>

      <div className="mb-5 flex flex-wrap items-center gap-2 rounded-lg border border-border bg-surface p-3">
        <div className="relative min-w-[260px] flex-1">
          <Search
            className="absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-inkMuted"
            aria-hidden="true"
          />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Try: SOP-104 22:00 or loading bay truck..."
            className="w-full rounded-md border border-border bg-canvas py-1.5 pl-8 pr-3 text-xs outline-none focus:border-accent"
          />
        </div>
        <select
          value={mode}
          onChange={(e) => setMode(e.target.value as "hybrid" | "vector" | "fts")}
          className="rounded-md border border-border bg-canvas px-3 py-1.5 text-xs outline-none focus:border-accent"
          aria-label="Retrieval mode"
        >
          <option value="hybrid">Hybrid (RRF k=60)</option>
          <option value="vector">Vector only (preview)</option>
          <option value="fts">Full-text / exact codes</option>
        </select>
      </div>

      <div className="space-y-3">
        {ranked.map((item, idx) => (
          <div key={item.code} className="rounded-lg border border-border bg-surface p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="flex items-center gap-2 text-sm font-semibold">
                <BookOpenCheck className="h-4 w-4 text-accent" aria-hidden="true" />
                <span>
                  #{idx + 1} · {item.code} — {item.title}
                </span>
              </h2>
              <div className="flex flex-wrap gap-2 font-mono text-[11px] text-inkMuted">
                <span>vec: {item.vr ? `#${item.vr}` : "—"}</span>
                <span>fts: {item.fr ? `#${item.fr}` : "—"}</span>
                <span className="text-ok">rrf: {item.rrf.toFixed(5)}</span>
              </div>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-inkMuted">{item.content}</p>
          </div>
        ))}
      </div>
    </AppShell>
  );
}
