-- ============================================================================
-- SentinelAI — Combined Supabase Setup Script (Migrations 001 -> 008)
-- Paste this ENTIRE file into Supabase Dashboard -> SQL Editor -> Run
-- Safe for a fresh project. Includes tables, RLS, Hybrid RRF RPC, grants & bucket.
-- ============================================================================


-- >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
-- FILE: supabase/migrations/001_foundation.sql
-- >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
-- ============================================================================
-- SentinelAI — Migration 001: Foundation (Profiles, Organizations, Roles, Audit)
-- ============================================================================
-- Design notes:
--   - 2 roles only (admin, reviewer) for lean, high-signal multi-tenant RBAC.
--   - RLS enabled on every organization-owned table.
--   - auth.uid() wrapped in (select auth.uid()) to avoid per-row re-evaluation.
--   - Helper functions live in non-exposed `private` schema with empty search_path.
--   - All FK and RLS predicate columns are indexed.
-- ============================================================================

create extension if not exists pgcrypto;

create schema if not exists private;
revoke all on schema private from public, anon;
grant usage on schema private to authenticated, service_role;

-- Reusable updated_at trigger function
create or replace function private.set_updated_at()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  new.updated_at = timezone('utc', now());
  return new;
end;
$$;

-- ============================================================================
-- Tables
-- ============================================================================

create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  full_name text,
  avatar_url text,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create table if not exists public.organizations (
  id uuid primary key default gen_random_uuid(),
  name text not null check (char_length(trim(name)) >= 2),
  slug text not null unique check (slug ~ '^[a-z0-9][a-z0-9-]{1,62}$'),
  retention_days integer not null default 30 check (retention_days between 1 and 365),
  is_demo boolean not null default false,
  created_by uuid not null references public.profiles(id) on delete restrict,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create table if not exists public.organization_members (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references public.organizations(id) on delete cascade,
  user_id uuid not null references public.profiles(id) on delete cascade,
  role text not null check (role in ('admin', 'reviewer')),
  created_at timestamptz not null default timezone('utc', now()),
  unique (organization_id, user_id)
);

create table if not exists public.audit_logs (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references public.organizations(id) on delete cascade,
  actor_user_id uuid references public.profiles(id) on delete set null,
  action text not null,
  resource_type text not null,
  resource_id uuid,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default timezone('utc', now())
);

-- Indexes for foreign keys & RLS predicates
create index if not exists idx_organizations_created_by on public.organizations(created_by);
create index if not exists idx_org_members_org_id on public.organization_members(organization_id);
create index if not exists idx_org_members_user_id on public.organization_members(user_id);
create index if not exists idx_org_members_user_org_role on public.organization_members(user_id, organization_id, role);
create index if not exists idx_audit_logs_org_created on public.audit_logs(organization_id, created_at desc);
create index if not exists idx_audit_logs_actor on public.audit_logs(actor_user_id);

-- updated_at triggers
drop trigger if exists trg_profiles_updated_at on public.profiles;
create trigger trg_profiles_updated_at
  before update on public.profiles
  for each row execute function private.set_updated_at();

drop trigger if exists trg_organizations_updated_at on public.organizations;
create trigger trg_organizations_updated_at
  before update on public.organizations
  for each row execute function private.set_updated_at();

-- Auto-create profile row when a new auth.users record is created
create or replace function private.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.profiles (id, full_name, avatar_url)
  values (
    new.id,
    nullif(trim(coalesce(new.raw_user_meta_data ->> 'full_name', '')), ''),
    nullif(trim(coalesce(new.raw_user_meta_data ->> 'avatar_url', '')), '')
  )
  on conflict (id) do nothing;
  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function private.handle_new_user();

-- ============================================================================
-- Non-exposed RLS Helper Functions (avoid recursive RLS on organization_members)
-- ============================================================================

create or replace function private.is_org_member(target_org_id uuid)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (
    select 1
    from public.organization_members m
    where m.organization_id = target_org_id
      and m.user_id = (select auth.uid())
  );
$$;

create or replace function private.is_org_admin(target_org_id uuid)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (
    select 1
    from public.organization_members m
    where m.organization_id = target_org_id
      and m.user_id = (select auth.uid())
      and m.role = 'admin'
  );
$$;

create or replace function private.is_demo_org(target_org_id uuid)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (
    select 1
    from public.organizations o
    where o.id = target_org_id
      and o.is_demo = true
  );
$$;

revoke execute on function private.is_org_member(uuid) from public, anon;
revoke execute on function private.is_org_admin(uuid) from public, anon;
revoke execute on function private.is_demo_org(uuid) from public, anon;
grant execute on function private.is_org_member(uuid) to authenticated, service_role;
grant execute on function private.is_org_admin(uuid) to authenticated, service_role;
grant execute on function private.is_demo_org(uuid) to anon, authenticated, service_role;

-- ============================================================================
-- Row Level Security (RLS)
-- ============================================================================

alter table public.profiles enable row level security;
alter table public.organizations enable row level security;
alter table public.organization_members enable row level security;
alter table public.audit_logs enable row level security;

-- profiles: users can read/update only their own profile (plus fellow org members read name/avatar)
create policy profiles_select_own on public.profiles
  for select to authenticated
  using (id = (select auth.uid()));

create policy profiles_update_own on public.profiles
  for update to authenticated
  using (id = (select auth.uid()))
  with check (id = (select auth.uid()));

-- organizations: members read their orgs; demo org is read-only publicly; authenticated creates own org
create policy organizations_select_member on public.organizations
  for select to authenticated
  using ((select private.is_org_member(id)) or is_demo = true);

create policy organizations_select_demo_anon on public.organizations
  for select to anon
  using (is_demo = true);

create policy organizations_insert_authenticated on public.organizations
  for insert to authenticated
  with check (created_by = (select auth.uid()) and is_demo = false);

create policy organizations_update_admin on public.organizations
  for update to authenticated
  using ((select private.is_org_admin(id)))
  with check ((select private.is_org_admin(id)) and is_demo = false);

-- organization_members: members view org roster; admins manage membership; creator bootstraps self as admin
create policy org_members_select_member on public.organization_members
  for select to authenticated
  using ((select private.is_org_member(organization_id)));

create policy org_members_insert_admin_or_creator on public.organization_members
  for insert to authenticated
  with check (
    (select private.is_org_admin(organization_id))
    or (
      user_id = (select auth.uid())
      and role = 'admin'
      and exists (
        select 1 from public.organizations o
        where o.id = organization_id
          and o.created_by = (select auth.uid())
      )
    )
  );

create policy org_members_update_admin on public.organization_members
  for update to authenticated
  using ((select private.is_org_admin(organization_id)))
  with check ((select private.is_org_admin(organization_id)));

create policy org_members_delete_admin on public.organization_members
  for delete to authenticated
  using ((select private.is_org_admin(organization_id)));

-- audit_logs: append-only for members; read-only for org members
create policy audit_logs_select_member on public.audit_logs
  for select to authenticated
  using ((select private.is_org_member(organization_id)));

create policy audit_logs_insert_member on public.audit_logs
  for insert to authenticated
  with check (
    (select private.is_org_member(organization_id))
    and (actor_user_id is null or actor_user_id = (select auth.uid()))
  );


-- >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
-- FILE: supabase/migrations/002_cameras_videos_jobs.sql
-- >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
-- ============================================================================
-- SentinelAI — Migration 002: Cameras, Zones, Rules, Video Assets, Jobs
-- ============================================================================
-- Notes:
--   - Normalized 0..1 coordinates stored in camera_zones.coordinates JSONB.
--   - Never store plaintext RTSP passwords; store reference keys only.
--   - processing_jobs enforces idempotency_key uniqueness to prevent duplicate work.
--   - Storage bucket `incident-evidence` must be created as PRIVATE in Supabase.
-- ============================================================================

create table if not exists public.cameras (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references public.organizations(id) on delete cascade,
  name text not null check (char_length(trim(name)) >= 2),
  location_label text not null default '',
  source_type text not null check (source_type in ('upload', 'demo', 'rtsp')),
  status text not null default 'active' check (status in ('active', 'inactive', 'error', 'processing')),
  is_demo boolean not null default false,
  credential_reference text,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create table if not exists public.camera_zones (
  id uuid primary key default gen_random_uuid(),
  camera_id uuid not null references public.cameras(id) on delete cascade,
  organization_id uuid not null references public.organizations(id) on delete cascade,
  name text not null check (char_length(trim(name)) >= 2),
  shape_type text not null check (shape_type in ('polygon', 'tripwire')),
  coordinates jsonb not null,
  zone_type text not null check (zone_type in ('restricted', 'loading', 'entrance')),
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create table if not exists public.camera_rules (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references public.organizations(id) on delete cascade,
  camera_id uuid not null references public.cameras(id) on delete cascade,
  zone_id uuid references public.camera_zones(id) on delete set null,
  name text not null check (char_length(trim(name)) >= 2),
  rule_type text not null check (
    rule_type in (
      'restricted_zone_entry',
      'after_hours_presence',
      'line_crossing',
      'dwell_loitering'
    )
  ),
  configuration jsonb not null default '{}'::jsonb,
  enabled boolean not null default true,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create table if not exists public.video_assets (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references public.organizations(id) on delete cascade,
  camera_id uuid references public.cameras(id) on delete set null,
  storage_path text not null,
  original_filename text not null,
  media_type text not null check (media_type in ('video/mp4', 'video/webm')),
  file_size_bytes bigint not null check (file_size_bytes > 0),
  duration_seconds numeric check (duration_seconds is null or duration_seconds > 0),
  fps numeric check (fps is null or fps > 0),
  width integer check (width is null or width > 0),
  height integer check (height is null or height > 0),
  is_demo boolean not null default false,
  status text not null default 'uploaded' check (
    status in ('uploaded', 'queued', 'processing', 'completed', 'failed')
  ),
  funnel_metrics jsonb not null default '{}'::jsonb,
  created_by uuid not null references public.profiles(id) on delete restrict,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create table if not exists public.processing_jobs (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references public.organizations(id) on delete cascade,
  video_asset_id uuid references public.video_assets(id) on delete cascade,
  job_type text not null check (job_type in ('analyze_video', 'investigate_incident', 'index_policy')),
  status text not null default 'queued' check (
    status in ('queued', 'running', 'completed', 'failed', 'cancelled')
  ),
  stage text not null default 'validating' check (
    stage in (
      'validating',
      'motion_gate',
      'cv_tracking',
      'rules',
      'evidence',
      'rag',
      'vlm',
      'verifying',
      'done'
    )
  ),
  progress_pct integer not null default 0 check (progress_pct between 0 and 100),
  idempotency_key text not null unique,
  correlation_id text not null default '-',
  attempt_count integer not null default 0 check (attempt_count >= 0),
  error_message text,
  started_at timestamptz,
  completed_at timestamptz,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

-- Indexes
create index if not exists idx_cameras_org_id on public.cameras(organization_id);
create index if not exists idx_camera_zones_camera_id on public.camera_zones(camera_id);
create index if not exists idx_camera_zones_org_id on public.camera_zones(organization_id);
create index if not exists idx_camera_rules_camera_id on public.camera_rules(camera_id);
create index if not exists idx_camera_rules_org_id on public.camera_rules(organization_id);
create index if not exists idx_camera_rules_zone_id on public.camera_rules(zone_id);
create index if not exists idx_video_assets_org_created on public.video_assets(organization_id, created_at desc);
create index if not exists idx_video_assets_camera_id on public.video_assets(camera_id);
create index if not exists idx_video_assets_status on public.video_assets(status);
create index if not exists idx_processing_jobs_org_status on public.processing_jobs(organization_id, status);
create index if not exists idx_processing_jobs_video_id on public.processing_jobs(video_asset_id);

-- updated_at triggers
drop trigger if exists trg_cameras_updated_at on public.cameras;
create trigger trg_cameras_updated_at
  before update on public.cameras for each row execute function private.set_updated_at();

drop trigger if exists trg_camera_zones_updated_at on public.camera_zones;
create trigger trg_camera_zones_updated_at
  before update on public.camera_zones for each row execute function private.set_updated_at();

drop trigger if exists trg_camera_rules_updated_at on public.camera_rules;
create trigger trg_camera_rules_updated_at
  before update on public.camera_rules for each row execute function private.set_updated_at();

drop trigger if exists trg_video_assets_updated_at on public.video_assets;
create trigger trg_video_assets_updated_at
  before update on public.video_assets for each row execute function private.set_updated_at();

drop trigger if exists trg_processing_jobs_updated_at on public.processing_jobs;
create trigger trg_processing_jobs_updated_at
  before update on public.processing_jobs for each row execute function private.set_updated_at();

-- ============================================================================
-- Row Level Security (RLS)
-- ============================================================================

alter table public.cameras enable row level security;
alter table public.camera_zones enable row level security;
alter table public.camera_rules enable row level security;
alter table public.video_assets enable row level security;
alter table public.processing_jobs enable row level security;

-- cameras
create policy cameras_select_member_or_demo on public.cameras
  for select to authenticated
  using ((select private.is_org_member(organization_id)) or (is_demo = true and (select private.is_demo_org(organization_id))));

create policy cameras_select_demo_anon on public.cameras
  for select to anon
  using (is_demo = true and (select private.is_demo_org(organization_id)));

create policy cameras_write_admin on public.cameras
  for all to authenticated
  using ((select private.is_org_admin(organization_id)))
  with check ((select private.is_org_admin(organization_id)));

-- camera_zones
create policy camera_zones_select_member on public.camera_zones
  for select to authenticated
  using ((select private.is_org_member(organization_id)) or (select private.is_demo_org(organization_id)));

create policy camera_zones_write_admin on public.camera_zones
  for all to authenticated
  using ((select private.is_org_admin(organization_id)))
  with check ((select private.is_org_admin(organization_id)));

-- camera_rules
create policy camera_rules_select_member on public.camera_rules
  for select to authenticated
  using ((select private.is_org_member(organization_id)) or (select private.is_demo_org(organization_id)));

create policy camera_rules_write_admin on public.camera_rules
  for all to authenticated
  using ((select private.is_org_admin(organization_id)))
  with check ((select private.is_org_admin(organization_id)));

-- video_assets
create policy video_assets_select_member on public.video_assets
  for select to authenticated
  using ((select private.is_org_member(organization_id)) or (is_demo = true and (select private.is_demo_org(organization_id))));

create policy video_assets_write_admin on public.video_assets
  for all to authenticated
  using ((select private.is_org_admin(organization_id)))
  with check ((select private.is_org_admin(organization_id)));

-- processing_jobs
create policy processing_jobs_select_member on public.processing_jobs
  for select to authenticated
  using ((select private.is_org_member(organization_id)));

create policy processing_jobs_write_admin on public.processing_jobs
  for all to authenticated
  using ((select private.is_org_admin(organization_id)))
  with check ((select private.is_org_admin(organization_id)));


-- >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
-- FILE: supabase/migrations/003_incidents_evidence.sql
-- >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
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


-- >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
-- FILE: supabase/migrations/004_reviews.sql
-- >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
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


-- >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
-- FILE: supabase/migrations/005_hybrid_rag.sql
-- >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
-- ============================================================================
-- SentinelAI — Migration 005: Hybrid RAG (pgvector HNSW + tsvector GIN + RRF)
-- ============================================================================
-- Notes:
--   - Default embedding dimension: 768 (adjust to match chosen embedding model).
--   - Combines semantic vector search and lexical full-text search via
--     Reciprocal Rank Fusion (RRF: 1 / (k + rank_vec) + 1 / (k + rank_fts)).
--   - Strictly scoped to `target_org_id` and `is_active = true`.
-- ============================================================================

create extension if not exists vector;

create table if not exists public.security_policies (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references public.organizations(id) on delete cascade,
  title text not null check (char_length(trim(title)) >= 2),
  policy_code text not null default '',
  content text not null check (char_length(trim(content)) >= 10),
  version integer not null default 1 check (version >= 1),
  is_active boolean not null default true,
  indexing_status text not null default 'pending' check (
    indexing_status in ('pending', 'indexing', 'indexed', 'failed')
  ),
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create table if not exists public.policy_chunks (
  id uuid primary key default gen_random_uuid(),
  policy_id uuid not null references public.security_policies(id) on delete cascade,
  organization_id uuid not null references public.organizations(id) on delete cascade,
  chunk_index integer not null check (chunk_index >= 0),
  content text not null,
  embedding vector(768),
  tsv tsvector generated always as (to_tsvector('english', coalesce(content, ''))) stored,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default timezone('utc', now())
);

-- Indexes
create index if not exists idx_policies_org_active on public.security_policies(organization_id, is_active);
create index if not exists idx_policy_chunks_org_policy on public.policy_chunks(organization_id, policy_id);
create index if not exists idx_policy_chunks_tsv_gin on public.policy_chunks using gin (tsv);
create index if not exists idx_policy_chunks_embedding_hnsw
  on public.policy_chunks using hnsw (embedding vector_cosine_ops);

drop trigger if exists trg_security_policies_updated_at on public.security_policies;
create trigger trg_security_policies_updated_at
  before update on public.security_policies
  for each row execute function private.set_updated_at();

-- ============================================================================
-- Row Level Security (RLS)
-- ============================================================================

alter table public.security_policies enable row level security;
alter table public.policy_chunks enable row level security;

create policy policies_select_member on public.security_policies
  for select to authenticated
  using ((select private.is_org_member(organization_id)));

create policy policies_write_admin on public.security_policies
  for all to authenticated
  using ((select private.is_org_admin(organization_id)))
  with check ((select private.is_org_admin(organization_id)));

create policy policy_chunks_select_member on public.policy_chunks
  for select to authenticated
  using ((select private.is_org_member(organization_id)));

create policy policy_chunks_write_admin on public.policy_chunks
  for all to authenticated
  using ((select private.is_org_admin(organization_id)))
  with check ((select private.is_org_admin(organization_id)));

-- ============================================================================
-- Tenant-Isolated Hybrid Search RPC (pgvector + tsvector + RRF)
-- ============================================================================

create or replace function public.match_policy_chunks_hybrid(
  target_org_id uuid,
  query_text text,
  query_embedding vector(768),
  match_count integer default 5,
  rrf_k integer default 60
)
returns table (
  chunk_id uuid,
  policy_id uuid,
  policy_title text,
  policy_code text,
  content text,
  vector_rank integer,
  fts_rank integer,
  rrf_score double precision,
  metadata jsonb
)
language sql
stable
security invoker
set search_path = public, extensions
as $$
  with vec as (
    select
      c.id as chunk_id,
      row_number() over (order by c.embedding <=> query_embedding)::integer as v_rank
    from public.policy_chunks c
    join public.security_policies p on p.id = c.policy_id
    where c.organization_id = target_org_id
      and p.organization_id = target_org_id
      and p.is_active = true
      and c.embedding is not null
    order by c.embedding <=> query_embedding
    limit greatest(match_count * 4, 20)
  ),
  fts as (
    select
      c.id as chunk_id,
      row_number() over (
        order by ts_rank_cd(
          c.tsv
            || setweight(to_tsvector('simple', coalesce(p.policy_code, '')), 'A')
            || setweight(to_tsvector('english', coalesce(p.policy_title, '')), 'B'),
          websearch_to_tsquery('english', query_text)
        ) desc
      )::integer as f_rank
    from public.policy_chunks c
    join public.security_policies p on p.id = c.policy_id
    where c.organization_id = target_org_id
      and p.organization_id = target_org_id
      and p.is_active = true
      and (
        c.tsv
          || setweight(to_tsvector('simple', coalesce(p.policy_code, '')), 'A')
          || setweight(to_tsvector('english', coalesce(p.policy_title, '')), 'B')
      ) @@ (
        websearch_to_tsquery('english', query_text)
        || websearch_to_tsquery('simple', query_text)
      )
    order by ts_rank_cd(
      c.tsv
        || setweight(to_tsvector('simple', coalesce(p.policy_code, '')), 'A')
        || setweight(to_tsvector('english', coalesce(p.policy_title, '')), 'B'),
      websearch_to_tsquery('english', query_text)
    ) desc
    limit greatest(match_count * 4, 20)
  ),
  fused as (
    select
      coalesce(vec.chunk_id, fts.chunk_id) as chunk_id,
      vec.v_rank,
      fts.f_rank,
      coalesce(1.0 / (rrf_k + vec.v_rank), 0.0)
        + coalesce(1.0 / (rrf_k + fts.f_rank), 0.0) as score
    from vec
    full outer join fts on vec.chunk_id = fts.chunk_id
  )
  select
    c.id as chunk_id,
    p.id as policy_id,
    p.title as policy_title,
    p.policy_code,
    c.content,
    fused.v_rank as vector_rank,
    fused.f_rank as fts_rank,
    fused.score as rrf_score,
    c.metadata
  from fused
  join public.policy_chunks c on c.id = fused.chunk_id
  join public.security_policies p on p.id = c.policy_id
  order by fused.score desc
  limit match_count;
$$;


-- >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
-- FILE: supabase/migrations/006_agent_runs.sql
-- >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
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


-- >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
-- FILE: supabase/migrations/007_eval_runs.sql
-- >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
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


-- >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
-- FILE: supabase/migrations/008_grants.sql
-- >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
-- ============================================================================
-- SentinelAI — Migration 008: Explicit Schema & Table Grants (Least Privilege)
-- ============================================================================
-- Newer Supabase projects require explicit GRANTs for API roles alongside RLS.
-- RLS policies still enforce strict tenant isolation on every query/mutation.
-- ============================================================================

grant usage on schema public to anon, authenticated, service_role;

-- Backend server-side role (never exposed to browser)
grant all on all tables in schema public to service_role;
grant all on all sequences in schema public to service_role;
grant all on all routines in schema public to service_role;

-- Authenticated users (strictly gated by RLS policies)
grant select, insert, update, delete on all tables in schema public to authenticated;
grant usage, select on all sequences in schema public to authenticated;
grant execute on function public.match_policy_chunks_hybrid(uuid, text, vector, integer, integer)
  to authenticated, service_role;

-- Anonymous role: read-only on demo/public benchmark tables (RLS restricts to is_demo=true)
grant select on table
  public.organizations,
  public.cameras,
  public.camera_zones,
  public.camera_rules,
  public.video_assets,
  public.incidents,
  public.incident_evidence,
  public.investigations,
  public.eval_runs
to anon;

-- >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
-- Private Storage Bucket for Incident Evidence
-- >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
insert into storage.buckets (id, name, public)
values ('incident-evidence', 'incident-evidence', false)
on conflict (id) do nothing;
