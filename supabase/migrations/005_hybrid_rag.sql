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
        order by ts_rank_cd(c.tsv, websearch_to_tsquery('english', query_text)) desc
      )::integer as f_rank
    from public.policy_chunks c
    join public.security_policies p on p.id = c.policy_id
    where c.organization_id = target_org_id
      and p.organization_id = target_org_id
      and p.is_active = true
      and c.tsv @@ websearch_to_tsquery('english', query_text)
    order by ts_rank_cd(c.tsv, websearch_to_tsquery('english', query_text)) desc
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
