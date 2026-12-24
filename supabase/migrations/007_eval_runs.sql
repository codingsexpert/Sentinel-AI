-- ============================================================================
-- SentinelAI — Migration 007: Evaluation Runs (Benchmark Storage)
-- ============================================================================

create table if not exists public.eval_runs (
  id uuid primary key default gen_random_uuid(),
  eval_type text not null check (eval_type in ('cv_rules', 'rag', 'vlm_grounding')),
  dataset_version text not null,
  config_label text not null,
  is_synthetic boolean not null default true,
  metrics jsonb not null default '{}'::jsonb,
  notes text,
  created_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_eval_runs_type_created on public.eval_runs(eval_type, created_at desc);

alter table public.eval_runs enable row level security;

create policy eval_runs_select_public on public.eval_runs
  for select to anon, authenticated
  using (true);
