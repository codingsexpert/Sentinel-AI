-- ============================================================================
-- SentinelAI — Migration 006: Investigations & Cyclic LangGraph Agent Runs
-- ============================================================================

create table if not exists public.investigations (
  id uuid primary key default gen_random_uuid(),
  incident_id uuid not null references public.incidents(id) on delete cascade,
  organization_id uuid not null references public.organizations(id) on delete cascade,
  status text not null default 'queued' check (
    status in ('queued', 'running', 'completed', 'failed')
  ),
  model_provider text,
  model_name text,
  prompt_version text,
  result jsonb not null default '{}'::jsonb,
  uncertainties jsonb not null default '[]'::jsonb,
  grounding_status text not null default 'partial' check (
    grounding_status in ('verified', 'partial', 'failed')
  ),
  retry_count integer not null default 0 check (retry_count between 0 and 5),
  input_tokens integer not null default 0,
  output_tokens integer not null default 0,
  latency_ms numeric not null default 0,
  estimated_cost_usd numeric not null default 0,
  started_at timestamptz,
  completed_at timestamptz,
  created_at timestamptz not null default timezone('utc', now())
);

create table if not exists public.agent_runs (
  id uuid primary key default gen_random_uuid(),
  incident_id uuid references public.incidents(id) on delete cascade,
  organization_id uuid not null references public.organizations(id) on delete cascade,
  workflow_name text not null,
  status text not null check (status in ('queued', 'running', 'completed', 'failed')),
  node_trace jsonb not null default '[]'::jsonb,
  input_summary jsonb not null default '{}'::jsonb,
  output_summary jsonb not null default '{}'::jsonb,
  retry_count integer not null default 0,
  total_latency_ms numeric not null default 0,
  estimated_cost_usd numeric not null default 0,
  error_message text,
  started_at timestamptz,
  completed_at timestamptz,
  created_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_investigations_incident on public.investigations(incident_id, created_at desc);
create index if not exists idx_investigations_org on public.investigations(organization_id);
create index if not exists idx_agent_runs_incident on public.agent_runs(incident_id);
create index if not exists idx_agent_runs_org on public.agent_runs(organization_id, created_at desc);

alter table public.investigations enable row level security;
alter table public.agent_runs enable row level security;

create policy investigations_select_member_or_demo on public.investigations
  for select to authenticated
  using ((select private.is_org_member(organization_id)) or (select private.is_demo_org(organization_id)));

create policy investigations_write_admin on public.investigations
  for all to authenticated
  using ((select private.is_org_admin(organization_id)))
  with check ((select private.is_org_admin(organization_id)));

create policy agent_runs_select_member on public.agent_runs
  for select to authenticated
  using ((select private.is_org_member(organization_id)));

create policy agent_runs_write_admin on public.agent_runs
  for all to authenticated
  using ((select private.is_org_admin(organization_id)))
  with check ((select private.is_org_admin(organization_id)));
