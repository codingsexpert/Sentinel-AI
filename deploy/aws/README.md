# Deploy SentinelAI on AWS EC2 (Zero Docker)

Production deployment using **AWS EC2 (Ubuntu 24.04 Free Tier)** + **`systemd`** + **Caddy (Auto Let's Encrypt HTTPS)** — **no Docker required** on your laptop or on EC2.

## Architecture

```text
Browser / Phone (HTTPS)
        │
        ▼
  Caddy (:443 TLS)
   ├── /api/v1/*  ──►  FastAPI / uvicorn  (127.0.0.1:8000, systemd)
   └── /*         ──►  Next.js 15         (127.0.0.1:3000, systemd)
```

**Why this setup fits SentinelAI:**
- **Zero CORS issues:** frontend and backend share the exact same HTTPS origin.
- **Auto HTTPS:** required for phone camera access on `/live`.
- **Warm in-memory FinOps cache:** `dHash64` VLM cache, LRU embedding cache (`0.024 ms`), and rate limits stay alive 24/7 (unlike Lambda cold starts).
- **1 GB RAM safe:** `setup-ec2.sh` adds a 2 GB swapfile automatically.

---

## Step 1: Launch EC2 Instance (AWS Console)

1. Go to **EC2 → Launch Instance**
2. **Name:** `sentinelai-prod`
3. **AMI:** Ubuntu Server **24.04 LTS** (`x86_64` or `arm64`)
4. **Instance type:** `t3.micro` (or `t2.micro` — Free Tier eligible)
5. **Key pair:** Create & download `.pem` (e.g. `sentinelai.pem`)
6. **Security Group Inbound Rules:**
   - **SSH (`22`)** → *My IP*
   - **HTTP (`80`)** → `0.0.0.0/0` (needed for Let's Encrypt SSL challenge)
   - **HTTPS (`443`)** → `0.0.0.0/0`
7. **Storage:** `20 GB gp3` (Free Tier allows up to 30 GB)
8. **Launch Instance**, then allocate/note the **Public IPv4** (recommend attaching a free Elastic IP).

---

## Step 2: Point a Domain (for Auto HTTPS)

Pick either option:

- **Option A — Your own subdomain (best for resume):**
  Add a DNS **`A` record** pointing `sentinel.pixlexpert.com` → `<EC2_PUBLIC_IP>`.
- **Option B — Free subdomain (`duckdns.org`):**
  Create a free name like `sentinelai-mukesh.duckdns.org` and set its IP to `<EC2_PUBLIC_IP>`.

Wait 1–2 minutes until `ping <YOUR_DOMAIN>` resolves to your EC2 IP.

---

## Step 3: SSH & Run Bootstrap Script

```bash
chmod 400 ~/Downloads/sentinelai.pem
ssh -i ~/Downloads/sentinelai.pem ubuntu@<EC2_PUBLIC_IP>

# Run one-shot zero-Docker setup
curl -fsSL https://raw.githubusercontent.com/codingsexpert/Sentinel-AI/main/deploy/aws/setup-ec2.sh -o setup-ec2.sh
chmod +x setup-ec2.sh
SENTINEL_DOMAIN=sentinel.pixlexpert.com ./setup-ec2.sh
```

---

## Step 4: Configure Production Secrets (`.env`)

### Backend: `/opt/sentinelai/backend/.env`

```bash
nano /opt/sentinelai/backend/.env
```

Paste (fill real keys from your local `backend/.env`):

```env
APP_ENV=production
API_PREFIX=/api/v1
CORS_ORIGINS=https://sentinel.pixlexpert.com

SUPABASE_URL=https://YOUR_PROJECT.supabase.co
SUPABASE_ANON_KEY=YOUR_ANON_KEY
SUPABASE_SERVICE_ROLE_KEY=YOUR_SERVICE_ROLE_KEY
SUPABASE_STORAGE_BUCKET=incident-evidence

VISION_PROVIDER=mock
VLM_PROVIDER=gemini
VLM_MODEL_NAME=gemini-3.5-flash-lite
VLM_API_KEY=YOUR_GEMINI_KEY
VLM_DAILY_BUDGET_USD=0.05
VLM_ALLOW_ESCALATION=false

EMBEDDING_PROVIDER=gemini
EMBEDDING_MODEL=gemini-embedding-001
EMBEDDING_API_KEY=YOUR_GEMINI_KEY

LANGFUSE_PUBLIC_KEY=YOUR_PUBLIC_KEY
LANGFUSE_SECRET_KEY=YOUR_SECRET_KEY
LANGFUSE_HOST=https://cloud.langfuse.com
```

Lock permissions:
```bash
chmod 600 /opt/sentinelai/backend/.env
```

### Frontend: `/opt/sentinelai/frontend/.env.local`

```bash
nano /opt/sentinelai/frontend/.env.local
```

```env
# Leave empty so frontend calls same-origin /api/v1/* through Caddy (zero CORS)
NEXT_PUBLIC_API_BASE_URL=
NEXT_PUBLIC_SUPABASE_URL=https://YOUR_PROJECT.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=YOUR_ANON_KEY
NEXT_PUBLIC_DEMO_ORG_SLUG=sentinelai-demo
```

---

## Step 5: Build & Go Live

```bash
chmod +x /opt/sentinelai/deploy/aws/deploy.sh
/opt/sentinelai/deploy/aws/deploy.sh
```

Verify from your browser/phone:
- `https://<YOUR_DOMAIN>`
- `https://<YOUR_DOMAIN>/dashboard`
- `https://<YOUR_DOMAIN>/cameras`
- `https://<YOUR_DOMAIN>/live`
- `https://<YOUR_DOMAIN>/api/v1/health`

---

## Updating Later (1 Command)

```bash
ssh -i ~/Downloads/sentinelai.pem ubuntu@<EC2_PUBLIC_IP> "/opt/sentinelai/deploy/aws/deploy.sh"
```

### Optional: Auto-Deploy via GitHub Actions

A workflow is included at [`.github/workflows/deploy-ec2.yml`](../../.github/workflows/deploy-ec2.yml). Add these 3 GitHub repo secrets (**Settings → Secrets and variables → Actions**):
- `EC2_HOST` — EC2 Public IP or domain
- `EC2_USER` — `ubuntu`
- `EC2_SSH_KEY` — full contents of `sentinelai.pem`

Run it anytime from the **Actions → Deploy to AWS EC2** tab (or uncomment the `push:` trigger to auto-deploy on every push to `main`).

---

## Troubleshooting

```bash
# Service statuses
sudo systemctl status sentinelai-backend sentinelai-frontend caddy

# Live logs
sudo journalctl -u sentinelai-backend -f
sudo journalctl -u sentinelai-frontend -f
sudo journalctl -u caddy -f
```
