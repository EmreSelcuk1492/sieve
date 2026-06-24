#!/usr/bin/env bash
#
# Sieve — one-shot deploy for a fresh Ubuntu 24.04 box (e.g. a Hetzner CCX33).
# Reproduces the exact local setup: Ollama + a model + the FastAPI app, both on
# this machine, app served on port 80. Ollama stays bound to localhost, so the
# model is never exposed to the internet — only the app is.
#
# Run as root on the server:
#   curl -fsSL https://raw.githubusercontent.com/EmreSelcuk1492/sieve/master/deploy/setup.sh | sudo bash
#
# Pick a different model (smaller = faster):
#   curl -fsSL .../deploy/setup.sh | sudo SIEVE_MODEL=llama3.2:3b bash
#
set -euo pipefail

MODEL="${SIEVE_MODEL:-llama3.1:latest}"
REPO="${SIEVE_REPO:-https://github.com/EmreSelcuk1492/sieve.git}"
APP_DIR="${SIEVE_DIR:-/opt/sieve}"
PORT="${SIEVE_PORT:-80}"

echo "==> Sieve deploy · model=$MODEL · port=$PORT"

# 1. Base packages (Ubuntu 24.04 ships Python 3.12 — perfect for baml-py).
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y python3 python3-venv python3-pip git curl

# 2. Ollama — the install script also registers & starts a systemd service.
if ! command -v ollama >/dev/null 2>&1; then
  curl -fsSL https://ollama.com/install.sh | sh
fi
systemctl enable --now ollama
echo "==> waiting for Ollama to come up…"
for _ in $(seq 1 60); do
  curl -sf http://localhost:11434/api/tags >/dev/null 2>&1 && break || sleep 1
done
echo "==> pulling model $MODEL (this is the big download)…"
ollama pull "$MODEL"

# 3. App — clone (or update) and install into a venv.
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" pull --ff-only
else
  git clone "$REPO" "$APP_DIR"
fi
cd "$APP_DIR"

# If a non-default model was chosen, point the BAML client at it before generate.
if [ "$MODEL" != "llama3.1:latest" ]; then
  sed -i "s|model \"llama3.1:latest\"|model \"$MODEL\"|" baml_src/clients.baml
fi

python3 -m venv .venv
. .venv/bin/activate
pip install -U pip
pip install -e .
baml-cli generate          # builds baml_client/ from baml_src/

# Warm the model so the first real request isn't slow.
echo "==> warming the model…"
ollama run "$MODEL" "ok" >/dev/null 2>&1 || true

# 4. systemd service for the app (auto-restart, starts on boot, after Ollama).
cat >/etc/systemd/system/sieve.service <<EOF
[Unit]
Description=Sieve API
After=network-online.target ollama.service
Wants=network-online.target ollama.service

[Service]
WorkingDirectory=$APP_DIR
Environment=SIEVE_BACKEND=baml
Environment=BAML_LOG=off
ExecStart=$APP_DIR/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port $PORT
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now sieve

IP="$(curl -s4 ifconfig.me 2>/dev/null || echo '<server-ip>')"
echo
echo "==> Done. Sieve is live at:  http://$IP/"
echo "    logs:    journalctl -u sieve -f"
echo "    restart: systemctl restart sieve"
