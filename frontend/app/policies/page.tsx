"use client";

import { useMemo, useState } from "react";
import { BookOpenCheck, Loader2, Search, ShieldAlert, Sparkles } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { API_BASE_URL, readJsonSafe } from "@/lib/api/client";

interface DemoPolicy {
  code: string;
  title: string;
  content: string;
}

interface LiveRagItem {
  chunk_id: string;
  policy_id: string;
  policy_title: string;
  policy_code: string;
  content: string;
  vector_rank: number | null;
  fts_rank: number | null;
  rrf_score: number;
  rerank_position: number | null;
  prompt_injection_flagged: boolean;
}

interface LiveRagResponse {
  embedding_model: string;
  embedding_cache_hit?: boolean;
  reranker_used: boolean;
  reranker_skipped_reason?: string | null;
  query_injection_safe: boolean;
  matched_injection_rules: string[];
  results: LiveRagItem[];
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
  const [liveLoading, setLiveLoading] = useState(false);
  const [liveError, setLiveError] = useState<string | null>(null);
  const [liveResult, setLiveResult] = useState<LiveRagResponse | null>(null);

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
      .filter((item) => item.displayScore > 0)
      .sort((a, b) => b.displayScore - a.displayScore);
  }, [query, mode]);

  async function runLiveSearch() {
    if (query.trim().length < 2) return;
    setLiveLoading(true);
    setLiveError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/policies/hybrid-search`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: query.trim(), top_k: 3, use_reranker: true }),
      });
      const body = await readJsonSafe<LiveRagResponse>(res);
      setLiveResult(body);
    } catch (err: unknown) {
      setLiveError(err instanceof Error ? err.message : "Live search failed.");
    } finally {
      setLiveLoading(false);
    }
  }

  const maxScore = ranked[0]?.displayScore || 1;

  return (
    <AppShell
      title="Policies & Search"
      subtitle="Search security policies by meaning or exact code"
    >
      <div className="mb-4 rounded-lg border border-border bg-surface px-4 py-2.5 text-xs text-inkMuted">
        Type any query for an instant local preview, or click{" "}
        <strong className="text-ink">Run Live Search</strong> to query indexed security policies.
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          void runLiveSearch();
        }}
        className="card-surface mb-5 flex flex-col gap-2.5 p-3 sm:flex-row sm:flex-wrap sm:items-center"
      >
        <div className="relative min-w-0 w-full sm:flex-1">
          <Search
            className="absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-inkMuted"
            aria-hidden="true"
          />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search policy codes, schedules, or procedures..."
            className="h-9 w-full rounded-lg border border-border bg-canvas pl-9 pr-3 text-xs outline-none focus:border-accent"
          />
        </div>
        <div className="flex w-full items-center gap-2 sm:w-auto">
          <select
            value={mode}
            onChange={(e) => setMode(e.target.value as "hybrid" | "vector" | "fts")}
            className="ui-select h-9 flex-1 sm:flex-none"
            aria-label="Retrieval mode"
          >
            <option value="hybrid">Hybrid (Best Match)</option>
            <option value="vector">Semantic Match</option>
            <option value="fts">Exact Codes &amp; Keywords</option>
          </select>
          <button
            type="submit"
            disabled={liveLoading}
            className="inline-flex h-9 shrink-0 items-center justify-center gap-1.5 whitespace-nowrap rounded-lg bg-accent px-3.5 text-xs font-semibold text-white transition-opacity hover:opacity-90 disabled:opacity-50"
          >
            {liveLoading ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Sparkles className="h-3.5 w-3.5" />
            )}
            Run Live Search
          </button>
        </div>
      </form>

      {liveError ? (
        <div className="mb-4 rounded-lg border border-severity-critical/30 bg-severity-critical/10 px-4 py-2.5 text-xs text-severity-critical">
          {liveError}
        </div>
      ) : null}

      {liveResult ? (
        <section className="mb-6 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <h2 className="font-semibold text-ink">
              Live Results ({liveResult.results.length})
            </h2>
            <div className="flex flex-wrap gap-1.5 font-mono text-[10px]">
              <span className="rounded-full border border-border bg-surface px-2 py-0.5 text-inkMuted">
                {liveResult.embedding_model}
              </span>
              {liveResult.embedding_cache_hit ? (
                <span className="rounded-full border border-ok/30 bg-ok/10 px-2 py-0.5 text-ok">
                  Embed Cache Hit ($0)
                </span>
              ) : null}
              {liveResult.reranker_used ? (
                <span className="rounded-full border border-accent/30 bg-accent/10 px-2 py-0.5 text-accent">
                  Stage-2 Reranked
                </span>
              ) : liveResult.reranker_skipped_reason ? (
                <span className="rounded-full border border-ok/30 bg-ok/10 px-2 py-0.5 text-ok">
                  Rerank Skipped ({liveResult.reranker_skipped_reason})
                </span>
              ) : null}
              <span
                className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 ${
                  liveResult.query_injection_safe
                    ? "border-ok/30 bg-ok/10 text-ok"
                    : "border-severity-critical/30 bg-severity-critical/10 text-severity-critical"
                }`}
              >
                {liveResult.query_injection_safe ? (
                  "Prompt Guard: Safe"
                ) : (
                  <>
                    <ShieldAlert className="h-3 w-3" /> Sanitized
                  </>
                )}
              </span>
            </div>
          </div>

          {liveResult.results.length === 0 ? (
            <div className="card-surface p-6 text-center text-xs text-inkMuted">
              No indexed policies matched this query.
            </div>
          ) : (
            liveResult.results.map((item, idx) => (
              <article key={item.chunk_id} className="card-surface p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex min-w-0 flex-wrap items-center gap-2">
                    <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-ok/15 font-mono text-xs font-semibold text-ok">
                      {idx + 1}
                    </span>
                    <span className="shrink-0 rounded bg-surfaceAlt px-2 py-0.5 font-mono text-[11px] font-medium">
                      {item.policy_code}
                    </span>
                    <h3 className="min-w-0 break-words text-sm font-semibold">{item.policy_title}</h3>
                  </div>
                  <div className="flex gap-1.5 font-mono text-[10px]">
                    {item.vector_rank ? (
                      <span className="rounded-full border border-border bg-canvas px-2 py-0.5 text-inkMuted">
                        vec #{item.vector_rank}
                      </span>
                    ) : null}
                    {item.fts_rank ? (
                      <span className="rounded-full border border-border bg-canvas px-2 py-0.5 text-inkMuted">
                        fts #{item.fts_rank}
                      </span>
                    ) : null}
                    <span className="rounded-full border border-ok/30 bg-ok/10 px-2 py-0.5 font-semibold text-ok">
                      rrf {item.rrf_score.toFixed(4)}
                    </span>
                  </div>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-inkMuted">{item.content}</p>
              </article>
            ))
          )}
        </section>
      ) : null}

      <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-inkMuted">
        Instant Local Preview
      </h2>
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
              <article key={item.code} className="card-surface p-4 sm:p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex min-w-0 flex-wrap items-center gap-2">
                    <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-accent/15 font-mono text-xs font-semibold text-accent">
                      {idx + 1}
                    </span>
                    <span className="shrink-0 rounded bg-surfaceAlt px-2 py-0.5 font-mono text-[11px] font-medium text-ink">
                      {item.code}
                    </span>
                    <h3 className="min-w-0 break-words text-sm font-semibold">{item.title}</h3>
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px]">
                    {item.vr ? (
                      <span className="rounded-full border border-border bg-canvas px-2 py-0.5 text-inkMuted">
                        vec #{item.vr}
                      </span>
                    ) : null}
                    {item.fr ? (
                      <span className="rounded-full border border-border bg-canvas px-2 py-0.5 text-inkMuted">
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
