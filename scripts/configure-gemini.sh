#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
mkdir -p "$ROOT/backend"
if [ -f "$ROOT/backend/.env" ]; then
  read -r -p "backend/.env sudah ada. Ganti konfigurasi Gemini? [y/N] " CONFIRM
  case "$CONFIRM" in y|Y|yes|YES) ;; *) echo "Tidak ada perubahan."; exit 0 ;; esac
fi
printf "Masukkan Gemini API key (input disembunyikan): "
read -r -s GEMINI_API_KEY
printf "\n"
if [ -z "$GEMINI_API_KEY" ]; then
  echo "Key kosong; konfigurasi dibatalkan."
  exit 1
fi
umask 077
printf 'GEMINI_API_KEY=%s\nGEMINI_MODEL=gemini-3.8-flash\n' "$GEMINI_API_KEY" > "$ROOT/backend/.env"
unset GEMINI_API_KEY
chmod 600 "$ROOT/backend/.env"
echo "Konfigurasi lokal tersimpan. Nilai key tidak ditampilkan."
