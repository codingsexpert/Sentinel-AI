"""Idempotent seed script: seeds demo org + 4 SOP policies with real 768-dim Gemini embeddings.

Run from backend/:
    .venv/bin/python scripts/seed_demo_policies.py
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core.config import get_settings  # noqa: E402
from app.rag.gemini_embeddings import close_embedding_client, embed_text_gemini  # noqa: E402

DEMO_POLICIES = [
    (
        "SOP-104",
        "After-Hours Restricted Area Protocol",
        "Zone A is restricted between 22:00 and 06:00 UTC. Any person detected inside the marked "
        "polygon requires human reviewer confirmation before escalation.",
    ),
    (
        "SOP-010",
        "General Warehouse Safety Access",
        "All staff entering warehouse storage and loading bays must wear high-visibility vests "
        "and closed-toe footwear during active shifts.",
    ),
    (
        "SOP-208",
        "Loading Bay Vehicle Staging",
        "Authorized delivery trucks may remain staged in Loading Bay B for up to 45 minutes "
        "with hazard lights enabled. Unattended staging beyond 45 minutes triggers triage.",
    ),
    (
        "SOP-315",
        "Emergency Exit Door Propping",
        "Emergency exit doors must never remain propped open longer than 60 seconds outside "
        "an active evacuation or supervised maintenance window.",
    ),
]


def _headers(service_key: str) -> dict[str, str]:
    h = {
        "apikey": service_key,
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }
    if not service_key.startswith("sb_secret_"):
        h["Authorization"] = f"Bearer {service_key}"
    return h


async def main() -> None:
    cfg = get_settings()
    if not cfg.supabase_configured or not cfg.embedding_api_key:
        raise SystemExit("Configure Supabase and EMBEDDING_API_KEY in backend/.env first.")

    base_rest = f"{cfg.supabase_url.rstrip('/')}/rest/v1"
    headers = _headers(cfg.supabase_service_role_key)
    embed_model = cfg.embedding_model or "gemini-embedding-001"

    async with httpx.AsyncClient(timeout=20.0, headers=headers) as client:
        # 1. Check for an existing demo org (organizations.created_by requires a real profile row)
        org_res = await client.get(
            f"{base_rest}/organizations",
            params={"is_demo": "eq.true", "select": "id,slug", "limit": "1"},
        )
        orgs = org_res.json() if org_res.status_code == 200 else []
        if not orgs:
            print(
                "No demo organization found yet (organizations.created_by references profiles). "
                "Create a demo user in Supabase Auth + demo org row, then re-run this script."
            )
            return

        org_id = orgs[0]["id"]
        print(f"Using demo org: {orgs[0]['slug']} ({org_id})")

        for code, title, content in DEMO_POLICIES:
            existing = await client.get(
                f"{base_rest}/security_policies",
                params={
                    "organization_id": f"eq.{org_id}",
                    "policy_code": f"eq.{code}",
                    "select": "id",
                },
            )
            if existing.status_code == 200 and existing.json():
                print(f"  [skip] {code} already indexed")
                continue

            p_res = await client.post(
                f"{base_rest}/security_policies",
                json={
                    "organization_id": org_id,
                    "title": title,
                    "policy_code": code,
                    "content": content,
                    "version": 1,
                    "is_active": True,
                    "indexing_status": "indexed",
                },
            )
            p_res.raise_for_status()
            policy_id = p_res.json()[0]["id"]

            vec, _ = await embed_text_gemini(
                text=f"{code} {title}: {content}",
                api_key=cfg.embedding_api_key,
                model_name=embed_model,
                dimensions=768,
            )
            c_res = await client.post(
                f"{base_rest}/policy_chunks",
                json={
                    "policy_id": policy_id,
                    "organization_id": org_id,
                    "chunk_index": 0,
                    "content": content,
                    "embedding": vec,
                    "metadata": {"version": 1, "embedding_model": embed_model},
                },
            )
            c_res.raise_for_status()
            print(f"  [ok] indexed {code} (768-dim {embed_model})")

    await close_embedding_client()


if __name__ == "__main__":
    asyncio.run(main())
