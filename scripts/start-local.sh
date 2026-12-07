#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_PY="$ROOT/backend/.venv/bin/python"
if [ ! -x "$BACKEND_PY" ]; then
  echo "Backend belum disiapkan. Jalankan: bash scripts/setup-ubuntu.sh"
  exit 1
fi
if [ ! -d "$ROOT/frontend/node_modules" ]; then
  echo "Frontend belum disiapkan. Jalankan: bash scripts/setup-ubuntu.sh"
  exit 1
fi
if [ ! -f "$ROOT/frontend/dist/index.html" ]; then
  echo "Production build belum ada; membuat build..."
  (cd "$ROOT/frontend" && python3 "$ROOT/scripts/generate-icons.py" && npm run build)
fi
if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "PERINGATAN: FFmpeg tidak ditemukan. Dashboard tetap bisa dibuka, tetapi Video Factory belum dapat merender."
fi
mkdir -p "$ROOT/backend/data" "$ROOT/backend/logs"
cd "$ROOT/backend"
"$BACKEND_PY" -m uvicorn app.main:app --host 127.0.0.1 --port 8765 > "$ROOT/backend/logs/api.log" 2>&1 &
API_PID=$!
cleanup(){ kill "$API_PID" 2>/dev/null || true; }
trap cleanup EXIT INT TERM
sleep 2
if ! kill -0 "$API_PID" 2>/dev/null; then
  echo "Backend gagal start. Lihat backend/logs/api.log"
  cat "$ROOT/backend/logs/api.log"
  exit 1
fi
cd "$ROOT/frontend"
echo "UCENG TECH STUDIO aktif: http://127.0.0.1:5173"
echo "Health API: http://127.0.0.1:8765/api/health"
echo "Tekan Ctrl+C untuk menghentikan server."
npm run preview -- --host 0.0.0.0 --port 5173
