-- ============================================================================
-- SentinelAI — Migration 004: Human Reviews & False-Positive Analytics
-- ============================================================================

create table if not exists public.incident_reviews (
  id uuid primary key default gen_random_uuid(),
  incident_id uuid not null references public.incidents(id) on delete cascade,
  organization_id uuid not null references public.organizations(id) on delete cascade,
  reviewer_id uuid not null references public.profiles(id) on delete restrict,
  decision text not null check (decision in ('confirmed', 'dismissed', 'needs_more_information')),
  dismiss_reason text check (
    dismiss_reason is null
    or dismiss_reason in (
      'shadow_glare',
      'authorized_person',
      'wrong_zone',
      'low_confidence',
      'duplicate',
      'other'
    )
  ),
  notes text,
  created_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_incident_reviews_incident on public.incident_reviews(incident_id, created_at desc);
create index if not exists idx_incident_reviews_org_decision on public.incident_reviews(organization_id, decision);
create index if not exists idx_incident_reviews_reviewer on public.incident_reviews(reviewer_id);

alter table public.incident_reviews enable row level security;

create policy incident_reviews_select_member on public.incident_reviews
  for select to authenticated
  using ((select private.is_org_member(organization_id)));

create policy incident_reviews_insert_member on public.incident_reviews
  for insert to authenticated
  with check (
    (select private.is_org_member(organization_id))
    and reviewer_id = (select auth.uid())
  );
