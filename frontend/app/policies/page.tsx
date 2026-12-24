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
  return text.toLowerCase().match(/[a-z0-9]+(?:[-_][a-z0-9]+)*/g) ?? [];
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
        const displayScore =
          mode === "vector" ? item.vecScore : mode === "fts" ? item.ftsScore : rrf;
        return { ...item, vr, fr, rrf, displayScore };
      })
      // Hide zero-score unrelated SOPs instead of listing broken "#2 0.00000" matches
      .filter((item) => item.displayScore > 0)
      .sort((a, b) => b.displayScore - a.displayScore);
  }, [query, mode]);

  const maxScore = ranked[0]?.displayScore || 1;

  return (
    <AppShell
      title="Policies & Hybrid Search"
      subtitle="Compare semantic, keyword, and Reciprocal Rank Fusion (RRF) policy retrieval"
    >
      <div className="mb-4 rounded-lg border border-white/[0.06] bg-surface/60 px-4 py-2.5 text-xs text-inkMuted">
        Sample SOP corpus — hybrid ranking blends semantic similarity with exact policy-code and
        schedule matching. Try <span className="font-mono text-ink">loading bay</span> or{" "}
        <span className="font-mono text-ink">high-visibility</span>.
      </div>

      <div className="card-surface mb-5 flex flex-wrap items-center gap-2.5 p-3">
        <div className="relative min-w-[240px] flex-1">
          <Search
            className="absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-inkMuted"
            aria-hidden="true"
          />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search policy codes, schedules, or procedures..."
            className="h-9 w-full rounded-lg border border-white/[0.09] bg-canvas pl-9 pr-3 text-xs outline-none focus:border-accent"
          />
        </div>
        <select
          value={mode}
          onChange={(e) => setMode(e.target.value as "hybrid" | "vector" | "fts")}
          className="ui-select h-9"
          aria-label="Retrieval mode"
        >
          <option value="hybrid">Hybrid (RRF k=60)</option>
          <option value="vector">Vector Only</option>
          <option value="fts">Keyword / Exact Codes</option>
        </select>
      </div>

      {ranked.length === 0 ? (
        <div className="card-surface p-10 text-center">
          <BookOpenCheck className="mx-auto h-7 w-7 text-inkMuted" aria-hidden="true" />
          <p className="mt-3 text-sm font-semibold">No matching policy found</p>
          <p className="mt-1 text-xs text-inkMuted">
            Try searching for a policy code like <strong>SOP-104</strong>,{" "}
            <strong>SOP-010</strong>, or <strong>SOP-208</strong>.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {ranked.map((item, idx) => {
            const barWidth = Math.max(12, Math.round((item.displayScore / maxScore) * 100));
            return (
              <article key={item.code} className="card-surface p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <span className="flex h-6 w-6 items-center justify-center rounded-md bg-accent/15 font-mono text-xs font-semibold text-accent">
                      {idx + 1}
                    </span>
                    <span className="rounded bg-surfaceAlt px-2 py-0.5 font-mono text-[11px] font-medium text-ink">
                      {item.code}
                    </span>
                    <h2 className="text-sm font-semibold">{item.title}</h2>
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px]">
                    {item.vr ? (
                      <span className="rounded-full border border-white/[0.08] bg-canvas px-2 py-0.5 text-inkMuted">
                        vec #{item.vr}
                      </span>
                    ) : null}
                    {item.fr ? (
                      <span className="rounded-full border border-white/[0.08] bg-canvas px-2 py-0.5 text-inkMuted">
                        fts #{item.fr}
                      </span>
                    ) : null}
                    <span className="rounded-full border border-ok/30 bg-ok/10 px-2 py-0.5 font-semibold text-ok">
                      score {item.displayScore.toFixed(4)}
                    </span>
                  </div>
                </div>

                <p className="mt-2.5 text-xs leading-relaxed text-inkMuted">{item.content}</p>
                <div className="mt-3 h-1 w-full overflow-hidden rounded-full bg-surfaceAlt">
                  <div
                    className="h-full rounded-full bg-ok/80 transition-all"
                    style={{ width: `${barWidth}%` }}
                  />
                </div>
              </article>
            );
          })}
        </div>
      )}
    </AppShell>
  );
}
