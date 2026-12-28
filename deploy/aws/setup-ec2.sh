#!/usr/bin/env bash
# ============================================================================
# SentinelAI — One-Shot AWS EC2 Bootstrap Script (Ubuntu 24.04, ZERO Docker)
# Usage:
#   chmod +x setup-ec2.sh
#   SENTINEL_DOMAIN=sentinel.example.com ./setup-ec2.sh
# ============================================================================
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/codingsexpert/Sentinel-AI.git}"
APP_DIR="${APP_DIR:-/opt/sentinelai}"
APP_USER="${APP_USER:-ubuntu}"
SENTINEL_DOMAIN="${SENTINEL_DOMAIN:-}"

if [[ -z "${SENTINEL_DOMAIN}" ]]; then
  echo "ERROR: Please pass SENTINEL_DOMAIN, e.g.:"
  echo "  SENTINEL_DOMAIN=sentinel.pixlexpert.com ./setup-ec2.sh"
  echo "  SENTINEL_DOMAIN=my-sentinel.duckdns.org ./setup-ec2.sh"
  exit 1
fi

echo "==> 1/7 Configuring 2 GB swapfile (prevents OOM during Next.js build on 1 GB RAM)..."
if ! swapon --show | grep -q '/swapfile'; then
  sudo fallocate -l 2G /swapfile || sudo dd if=/dev/zero of=/swapfile bs=1M count=2048
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  if ! grep -q '^/swapfile ' /etc/fstab; then
    echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
  fi
fi

echo "==> 2/7 Installing base system packages..."
sudo apt-get update -y
sudo apt-get install -y --no-install-recommends \
  ca-certificates curl git gnupg debian-keyring debian-archive-keyring apt-transport-https

echo "==> 3/7 Installing Node.js 22 LTS..."
if ! command -v node >/dev/null 2>&1 || [[ "$(node -v | sed 's/v//' | cut -d. -f1)" -lt 20 ]]; then
  curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
  sudo apt-get install -y nodejs
fi

echo "==> 4/7 Installing uv (fast Python 3.12 virtualenv & package manager)..."
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sudo env UV_INSTALL_DIR=/usr/local/bin sh
fi

echo "==> 5/7 Installing Caddy (automatic Let's Encrypt HTTPS)..."
if ! command -v caddy >/dev/null 2>&1; then
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
    | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' \
    | sudo tee /etc/apt/sources.list.d/caddy-stable.list >/dev/null
  sudo apt-get update -y
  sudo apt-get install -y caddy
fi
sudo mkdir -p /var/log/caddy
sudo chown -R caddy:caddy /var/log/caddy

echo "==> 6/7 Cloning/updating SentinelAI in ${APP_DIR}..."
if [[ ! -d "${APP_DIR}/.git" ]]; then
  sudo mkdir -p "${APP_DIR}"
  sudo chown -R "${APP_USER}:${APP_USER}" "${APP_DIR}"
  sudo -u "${APP_USER}" git clone "${REPO_URL}" "${APP_DIR}"
else
  sudo -u "${APP_USER}" git -C "${APP_DIR}" pull --ff-only
fi

echo "==> Installing Python backend dependencies..."
sudo -u "${APP_USER}" bash -c "
  cd '${APP_DIR}/backend'
  uv venv --python 3.12 .venv || uv venv .venv
  uv pip install --python .venv/bin/python -e .
"

echo "==> Installing Node frontend dependencies..."
sudo -u "${APP_USER}" bash -c "
  cd '${APP_DIR}/frontend'
  npm ci
"

echo "==> 7/7 Installing systemd services & Caddyfile..."
sudo cp "${APP_DIR}/deploy/aws/sentinelai-backend.service" /etc/systemd/system/
sudo cp "${APP_DIR}/deploy/aws/sentinelai-frontend.service" /etc/systemd/system/
sudo cp "${APP_DIR}/deploy/aws/Caddyfile" /etc/caddy/Caddyfile

# Write domain into Caddy systemd override so restarts keep it automatically
sudo mkdir -p /etc/systemd/system/caddy.service.d
sudo tee /etc/systemd/system/caddy.service.d/override.conf >/dev/null <<EOF
[Service]
Environment="SENTINEL_DOMAIN=${SENTINEL_DOMAIN}"
EOF

sudo systemctl daemon-reload
sudo systemctl enable sentinelai-backend sentinelai-frontend caddy

if [[ ! -f "${APP_DIR}/backend/.env" ]]; then
  echo ""
  echo "=================================================================="
  echo " Bootstrap complete! Next steps:"
  echo " 1. Create ${APP_DIR}/backend/.env (use ${APP_DIR}/.env.example)"
  echo "    - APP_ENV=production"
  echo "    - CORS_ORIGINS=https://${SENTINEL_DOMAIN}"
  echo "    - SUPABASE_*, VLM_*, EMBEDDING_*, LANGFUSE_*"
  echo " 2. Create ${APP_DIR}/frontend/.env.local:"
  echo "    - NEXT_PUBLIC_API_BASE_URL="
  echo "    - NEXT_PUBLIC_SUPABASE_URL=..."
  echo "    - NEXT_PUBLIC_SUPABASE_ANON_KEY=..."
  echo " 3. Build & start everything with:"
  echo "      ${APP_DIR}/deploy/aws/deploy.sh"
  echo "=================================================================="
else
  echo "==> Running deploy.sh to build & start services..."
  "${APP_DIR}/deploy/aws/deploy.sh"
fi
