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
