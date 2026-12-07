#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if ! command -v apt-get >/dev/null 2>&1; then
  echo "Script ini untuk Ubuntu/Debian PRoot. Install Python 3, Node.js/npm, dan FFmpeg secara manual pada distro lain."
  exit 1
fi
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y python3 python3-venv python3-pip nodejs npm ffmpeg git unzip
python3 "$ROOT/scripts/generate-icons.py"
python3 -m venv "$ROOT/backend/.venv"
"$ROOT/backend/.venv/bin/python" -m pip install --upgrade pip
"$ROOT/backend/.venv/bin/pip" install -r "$ROOT/backend/requirements.txt"
(cd "$ROOT/frontend" && if [ -f package-lock.json ]; then npm ci; else npm install; fi && npm run build)
echo
echo "Setup selesai."
echo "Opsional: jalankan bash scripts/configure-gemini.sh untuk memasukkan key secara tersembunyi."
echo "Jalankan: bash $ROOT/scripts/start-local.sh"
