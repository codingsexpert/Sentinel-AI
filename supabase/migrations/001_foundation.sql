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
