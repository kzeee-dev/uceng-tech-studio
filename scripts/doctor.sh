#!/usr/bin/env bash
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PASS=0
WARN=0
FAIL=0

ok(){ printf 'PASS  %s\n' "$1"; PASS=$((PASS+1)); }
warn(){ printf 'WARN  %s\n' "$1"; WARN=$((WARN+1)); }
fail(){ printf 'FAIL  %s\n' "$1"; FAIL=$((FAIL+1)); }

[ -x "$ROOT/backend/.venv/bin/python" ] && ok "Backend virtualenv" || fail "Backend virtualenv missing; run bash scripts/setup-ubuntu.sh"
[ -d "$ROOT/frontend/node_modules" ] && ok "Frontend dependencies" || fail "frontend/node_modules missing; run bash scripts/setup-ubuntu.sh"
[ -s "$ROOT/frontend/dist/index.html" ] && ok "Frontend production build" || fail "frontend/dist/index.html missing; run npm run build in frontend/"
command -v ffmpeg >/dev/null 2>&1 && ok "FFmpeg available" || warn "FFmpeg missing; Video Factory rendering is unavailable"
[ -d "$ROOT/backend/data" ] && [ -w "$ROOT/backend/data" ] && ok "Backend data directory writable" || warn "Backend data directory will be created on startup"

if [ -f "$ROOT/backend/.env" ]; then
  ok "Local backend .env exists (contents intentionally not displayed)"
  if grep -Eq '^WHISPER_CLI=.+$' "$ROOT/backend/.env" && grep -Eq '^WHISPER_MODEL_PATH=.+$' "$ROOT/backend/.env"; then
    ok "Whisper CLI/model paths configured (values hidden)"
  else
    warn "Whisper CLI/model path not fully configured"
  fi
else
  warn "backend/.env missing; configure local settings before AI/transcription use"
fi

printf '\nSummary: %s pass, %s warning, %s fail\n' "$PASS" "$WARN" "$FAIL"
[ "$FAIL" -eq 0 ]
