-- ============================================================================
-- SentinelAI — Migration 003: Incidents, Evidence & Notifications
-- ============================================================================
-- Notes:
--   - `dedupe_key` prevents duplicate incident storms from one walking track.
--   - `funnel_metrics` captures Stage 0 -> Stage 1 -> Stage 2 cost/skip telemetry.
--   - `notifications` never stores raw footage or signed URLs.
-- ============================================================================

create table if not exists public.incidents (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references public.organizations(id) on delete cascade,
  camera_id uuid references public.cameras(id) on delete set null,
  video_asset_id uuid references public.video_assets(id) on delete set null,
  rule_id uuid references public.camera_rules(id) on delete set null,
  zone_id uuid references public.camera_zones(id) on delete set null,
  incident_type text not null,
  severity text not null check (severity in ('low', 'medium', 'high', 'critical')),
  status text not null default 'needs_review' check (
    status in ('new', 'investigating', 'needs_review', 'confirmed', 'dismissed', 'resolved')
  ),
  dedupe_key text not null,
  track_id integer,
  started_at_ms bigint not null check (started_at_ms >= 0),
  ended_at_ms bigint not null check (ended_at_ms >= started_at_ms),
  started_at timestamptz not null default timezone('utc', now()),
  ended_at timestamptz not null default timezone('utc', now()),
  summary text not null default '',
  confidence numeric check (confidence is null or (confidence >= 0 and confidence <= 1)),
  funnel_metrics jsonb not null default '{}'::jsonb,
  is_demo boolean not null default false,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create table if not exists public.incident_evidence (
  id uuid primary key default gen_random_uuid(),
  incident_id uuid not null references public.incidents(id) on delete cascade,
  organization_id uuid not null references public.organizations(id) on delete cascade,
  evidence_type text not null check (
    evidence_type in ('snapshot', 'clip', 'storyboard', 'frame_sequence')
  ),
  storage_path text not null,
  timestamp_offset_ms bigint check (timestamp_offset_ms is null or timestamp_offset_ms >= 0),
  is_blurred boolean not null default false,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default timezone('utc', now())
);

create table if not exists public.notifications (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references public.organizations(id) on delete cascade,
  user_id uuid references public.profiles(id) on delete cascade,
  incident_id uuid references public.incidents(id) on delete cascade,
  title text not null,
  message text not null,
  is_read boolean not null default false,
  created_at timestamptz not null default timezone('utc', now())
);

-- Indexes
create index if not exists idx_incidents_org_status on public.incidents(organization_id, status);
create index if not exists idx_incidents_org_started on public.incidents(organization_id, started_at desc);
create index if not exists idx_incidents_camera_id on public.incidents(camera_id);
create index if not exists idx_incidents_video_id on public.incidents(video_asset_id);
create index if not exists idx_incidents_dedupe_key on public.incidents(organization_id, dedupe_key);
create index if not exists idx_evidence_incident_id on public.incident_evidence(incident_id);
create index if not exists idx_evidence_org_id on public.incident_evidence(organization_id);
create index if not exists idx_notifications_org_unread on public.notifications(organization_id, is_read, created_at desc);

-- updated_at trigger
drop trigger if exists trg_incidents_updated_at on public.incidents;
create trigger trg_incidents_updated_at
  before update on public.incidents for each row execute function private.set_updated_at();

-- ============================================================================
-- Row Level Security (RLS)
-- ============================================================================

alter table public.incidents enable row level security;
alter table public.incident_evidence enable row level security;
alter table public.notifications enable row level security;

create policy incidents_select_member_or_demo on public.incidents
  for select to authenticated
  using ((select private.is_org_member(organization_id)) or (is_demo = true and (select private.is_demo_org(organization_id))));

create policy incidents_select_demo_anon on public.incidents
  for select to anon
  using (is_demo = true and (select private.is_demo_org(organization_id)));

create policy incidents_update_reviewer_or_admin on public.incidents
  for update to authenticated
  using ((select private.is_org_member(organization_id)))
  with check ((select private.is_org_member(organization_id)));

create policy incidents_insert_admin on public.incidents
  for insert to authenticated
  with check ((select private.is_org_admin(organization_id)));

create policy evidence_select_member_or_demo on public.incident_evidence
  for select to authenticated
  using ((select private.is_org_member(organization_id)) or (select private.is_demo_org(organization_id)));

create policy evidence_select_demo_anon on public.incident_evidence
  for select to anon
  using ((select private.is_demo_org(organization_id)));

create policy evidence_write_admin on public.incident_evidence
  for all to authenticated
  using ((select private.is_org_admin(organization_id)))
  with check ((select private.is_org_admin(organization_id)));

create policy notifications_select_member on public.notifications
  for select to authenticated
  using (
    (select private.is_org_member(organization_id))
    and (user_id is null or user_id = (select auth.uid()))
  );

create policy notifications_update_member on public.notifications
  for update to authenticated
  using (
    (select private.is_org_member(organization_id))
    and (user_id is null or user_id = (select auth.uid()))
  )
  with check (
    (select private.is_org_member(organization_id))
    and (user_id is null or user_id = (select auth.uid()))
  );
