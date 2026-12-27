-- ============================================================================
-- SentinelAI — Migration 009: Match policy_code & policy_title in Hybrid FTS
-- Ensures exact codes like "SOP-104" always contribute to fts_rank in RRF.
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
