#!/usr/bin/env bash
# ============================================================================
# SentinelAI — Zero-Docker EC2 Deploy / Update Script
# Usage: /opt/sentinelai/deploy/aws/deploy.sh
# ============================================================================
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/sentinelai}"
APP_USER="${APP_USER:-ubuntu}"

if [[ ! -f "${APP_DIR}/backend/.env" ]]; then
  echo "ERROR: Missing ${APP_DIR}/backend/.env. Create it from .env.example first."
  exit 1
fi

echo "==> Pulling latest code from GitHub..."
sudo -u "${APP_USER}" git -C "${APP_DIR}" fetch origin main
sudo -u "${APP_USER}" git -C "${APP_DIR}" pull --ff-only origin main

echo "==> Syncing backend dependencies..."
sudo -u "${APP_USER}" bash -c "
  cd '${APP_DIR}/backend'
  if [[ ! -x .venv/bin/python ]]; then
    uv venv --python 3.12 .venv || uv venv .venv
  fi
  uv pip install --python .venv/bin/python -e .
"

echo "==> Building Next.js frontend (with 1 GB heap cap + swap)..."
sudo -u "${APP_USER}" bash -c "
  cd '${APP_DIR}/frontend'
  npm ci
  NODE_OPTIONS='--max-old-space-size=1024' npm run build
"

echo "==> Updating service configs & restarting..."
sudo cp "${APP_DIR}/deploy/aws/sentinelai-backend.service" /etc/systemd/system/
sudo cp "${APP_DIR}/deploy/aws/sentinelai-frontend.service" /etc/systemd/system/
sudo cp "${APP_DIR}/deploy/aws/Caddyfile" /etc/caddy/Caddyfile
sudo systemctl daemon-reload

sudo systemctl restart sentinelai-backend
sudo systemctl restart sentinelai-frontend
sudo systemctl reload-or-restart caddy

echo "==> Verifying local health endpoints..."
for i in {1..15}; do
  if curl -sf http://127.0.0.1:8000/api/v1/health >/dev/null; then
    echo "Backend OK: $(curl -s http://127.0.0.1:8000/api/v1/health)"
    break
  fi
  if [[ "${i}" -eq 15 ]]; then
    echo "ERROR: Backend failed health check!"
    sudo journalctl -u sentinelai-backend -n 40 --no-pager
    exit 1
  fi
  sleep 2
done

for i in {1..15}; do
  if curl -sf http://127.0.0.1:3000 >/dev/null; then
    echo "Frontend OK (HTTP 200 on 127.0.0.1:3000)"
    break
  fi
  if [[ "${i}" -eq 15 ]]; then
    echo "ERROR: Frontend failed health check!"
    sudo journalctl -u sentinelai-frontend -n 40 --no-pager
    exit 1
  fi
  sleep 2
done

echo "==> Deploy complete!"
