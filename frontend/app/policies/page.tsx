import { AppShell } from "@/components/AppShell";

export default function PoliciesPage() {
  return (
    <AppShell
      title="Policies & Hybrid RAG"
      subtitle="Organization SOP versioning and pgvector + tsvector RRF search playground (Phase 5)"
    >
      <div className="rounded-lg border border-dashed border-border bg-surface p-8 text-center">
        <p className="text-sm font-medium">Scheduled for Phase 5</p>
        <p className="mt-1 text-xs text-inkMuted">
          Will support SOP chunking, HNSW + GIN indexing, and side-by-side
          Vector vs Full-Text vs Reciprocal Rank Fusion comparison.
        </p>
      </div>
    </AppShell>
  );
}
