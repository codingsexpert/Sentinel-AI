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
