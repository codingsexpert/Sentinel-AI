# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in **SentinelAI** (for example: authentication/RBAC bypass, cross-organization data leakage, prompt-injection escape, SSRF, or exposed credentials), please **do not** open a public GitHub issue with exploit details.

Instead, report it privately via:
- **GitHub Security Advisories:** Use the **Security → Report a vulnerability** tab on this repository (if enabled), or
- **Direct Contact:** Reach out through [github.com/codingsexpert](https://github.com/codingsexpert) or [LinkedIn](https://www.linkedin.com/in/mukesh-singh-36b025326) with a concise description, reproduction steps, and impact.

Please allow reasonable time for investigation and remediation before any public disclosure.

## Built-In Security & Privacy Practices

- **No Secrets in Git:** API keys, service-role keys, and `.env` files are strictly gitignored and stored with `chmod 600` permissions on AWS EC2.
- **Same-Origin TLS:** Traffic terminates at Caddy with automated Let's Encrypt HTTPS; FastAPI and Next.js bind only to `127.0.0.1`.
- **Tenant Isolation:** PostgreSQL Row-Level Security (RLS) enforces organization boundaries across queries and Hybrid RAG RPC calls.
- **Input & Payload Guards:** Magic-byte validation for uploads (`JPEG`/`PNG`/`MP4`/`WebM`), size caps (`750 KB` snapshots), rate limits, daily VLM spend caps, and prompt-injection scanning.
- **Responsible AI Scope:** No facial recognition, identity matching, emotion/intent inference, or raw image logging to Langfuse.
