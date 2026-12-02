#!/usr/bin/env bash
# VekTrade - macOS/Linux başlatma (ilk çalıştırmada kurulumu da yapar). Ctrl+C ile ikisi de kapanır.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -d .venv ]; then
  python3.11 -m venv .venv
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
  .venv/bin/pip install -r requirements.txt
fi
[ -d web/node_modules ] || (cd web && npm install)

.venv/bin/uvicorn services.api_gateway.main:app --port 8000 &
API_PID=$!
trap 'kill $API_PID 2>/dev/null' EXIT
(cd web && npm run dev)
