#!/usr/bin/env bash
# ============================================================================
# SentinelAI — One-Shot AWS EC2 Bootstrap Script (ZERO Docker)
# Supports BOTH:
#   - Amazon Linux 2023 (ec2-user, dnf)
#   - Ubuntu 22.04 / 24.04 (ubuntu, apt-get)
# Usage:
#   chmod +x setup-ec2.sh
#   SENTINEL_DOMAIN=sentinelai-mukesh.duckdns.org ./setup-ec2.sh
# ============================================================================
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/codingsexpert/Sentinel-AI.git}"
APP_DIR="${APP_DIR:-/opt/sentinelai}"
SENTINEL_DOMAIN="${SENTINEL_DOMAIN:-}"

if [[ -z "${SENTINEL_DOMAIN}" ]]; then
  echo "ERROR: Please pass SENTINEL_DOMAIN, e.g.:"
  echo "  SENTINEL_DOMAIN=sentinelai-mukesh.duckdns.org ./setup-ec2.sh"
  exit 1
fi

# Detect OS family & default SSH user
OS_ID="unknown"
if [[ -f /etc/os-release ]]; then
  # shellcheck disable=SC1091
  . /etc/os-release
  OS_ID="${ID:-unknown}"
fi

if [[ "${OS_ID}" == "amzn" ]]; then
  PKG_MGR="dnf"
  APP_USER="${APP_USER:-ec2-user}"
else
  PKG_MGR="apt"
  APP_USER="${APP_USER:-ubuntu}"
fi

ARCH="$(uname -m)"
if [[ "${ARCH}" == "aarch64" || "${ARCH}" == "arm64" ]]; then
  NODE_ARCH="arm64"
  CADDY_ARCH="arm64"
else
  NODE_ARCH="x64"
  CADDY_ARCH="amd64"
fi

echo "==> Detected OS: ${OS_ID} (${PKG_MGR}), Arch: ${ARCH}, User: ${APP_USER}"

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
if [[ "${PKG_MGR}" == "dnf" ]]; then
  sudo dnf install -y git tar xz findutils shadow-utils
  if ! command -v curl >/dev/null 2>&1; then
    sudo dnf install -y curl-minimal
  fi
else
  sudo apt-get update -y
  sudo apt-get install -y --no-install-recommends \
    ca-certificates curl git gnupg debian-keyring debian-archive-keyring apt-transport-https
fi

echo "==> 3/7 Installing Node.js 22 LTS..."
if ! command -v node >/dev/null 2>&1 || [[ "$(node -v | sed 's/v//' | cut -d. -f1)" -lt 20 ]]; then
  if [[ "${PKG_MGR}" == "dnf" ]]; then
    NODE_VER="v22.14.0"
    curl -fsSL "https://nodejs.org/dist/${NODE_VER}/node-${NODE_VER}-linux-${NODE_ARCH}.tar.xz" -o /tmp/node.tar.xz
    sudo tar -xJf /tmp/node.tar.xz -C /usr/local --strip-components=1
    rm -f /tmp/node.tar.xz
  else
    curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
    sudo apt-get install -y nodejs
  fi
fi
echo "    Node: $(node -v), npm: $(command -v npm)"

echo "==> 4/7 Installing uv (fast Python 3.12 virtualenv & package manager)..."
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sudo env UV_INSTALL_DIR=/usr/local/bin sh
fi
echo "    uv: $(command -v uv)"

echo "==> 5/7 Installing Caddy (automatic Let's Encrypt HTTPS)..."
if ! command -v caddy >/dev/null 2>&1; then
  if [[ "${PKG_MGR}" == "dnf" ]]; then
    curl -fsSL "https://caddyserver.com/api/download?os=linux&arch=${CADDY_ARCH}" -o /tmp/caddy
    sudo install -m 755 /tmp/caddy /usr/local/bin/caddy
    rm -f /tmp/caddy
    if ! id caddy >/dev/null 2>&1; then
      sudo groupadd --system caddy || true
      sudo useradd --system --gid caddy --create-home --home-dir /var/lib/caddy \
        --shell /sbin/nologin --comment "Caddy web server" caddy
    fi
    sudo mkdir -p /etc/caddy /var/lib/caddy
    sudo chown -R caddy:caddy /var/lib/caddy
    sudo tee /etc/systemd/system/caddy.service >/dev/null <<'EOF'
[Unit]
Description=Caddy HTTPS Reverse Proxy
After=network.target network-online.target
Requires=network-online.target

[Service]
Type=notify
User=caddy
Group=caddy
ExecStart=/usr/local/bin/caddy run --environ --config /etc/caddy/Caddyfile
ExecReload=/usr/local/bin/caddy reload --config /etc/caddy/Caddyfile --force
TimeoutStopSec=5s
LimitNOFILE=1048576
PrivateTmp=true
ProtectSystem=full
AmbientCapabilities=CAP_NET_ADMIN CAP_NET_BIND_SERVICE

[Install]
WantedBy=multi-user.target
EOF
  else
    curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
      | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
    curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' \
      | sudo tee /etc/apt/sources.list.d/caddy-stable.list >/dev/null
    sudo apt-get update -y
    sudo apt-get install -y caddy
  fi
fi
sudo mkdir -p /var/log/caddy /etc/caddy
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
  set -e
  export PATH=/usr/local/bin:\$PATH
  cd '${APP_DIR}/backend'
  uv venv --python 3.12 .venv || uv venv .venv
  uv pip install --python .venv/bin/python -e .
"

echo "==> Installing Node frontend dependencies..."
sudo -u "${APP_USER}" bash -c "
  set -e
  export PATH=/usr/local/bin:\$PATH
  cd '${APP_DIR}/frontend'
  npm ci
"

echo "==> 7/7 Installing systemd services & Caddyfile..."
NPM_BIN="$(command -v npm)"
sudo sed -e "s/^User=ubuntu$/User=${APP_USER}/" -e "s/^Group=ubuntu$/Group=${APP_USER}/" \
  "${APP_DIR}/deploy/aws/sentinelai-backend.service" | sudo tee /etc/systemd/system/sentinelai-backend.service >/dev/null
sudo sed -e "s/^User=ubuntu$/User=${APP_USER}/" -e "s/^Group=ubuntu$/Group=${APP_USER}/" \
  -e "s|/usr/bin/npm|${NPM_BIN}|g" \
  "${APP_DIR}/deploy/aws/sentinelai-frontend.service" | sudo tee /etc/systemd/system/sentinelai-frontend.service >/dev/null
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
  echo " 1. Copy/fill ${APP_DIR}/backend/.env (with APP_ENV=production,"
  echo "    CORS_ORIGINS=https://${SENTINEL_DOMAIN})"
  echo " 2. Copy/fill ${APP_DIR}/frontend/.env.local"
  echo " 3. Build & start everything with:"
  echo "      ${APP_DIR}/deploy/aws/deploy.sh"
  echo "=================================================================="
else
  echo "==> Running deploy.sh to build & start services..."
  "${APP_DIR}/deploy/aws/deploy.sh"
fi
