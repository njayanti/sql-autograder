#!/usr/bin/env bash
# Jalankan aplikasi (pastikan MySQL dan Ollama hidup).
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -d .venv ]] || { echo "Jalankan ./scripts/setup_mac.sh dulu."; exit 1; }
if command -v brew >/dev/null; then
  brew services start mysql >/dev/null 2>&1 || true
  # Ollama.app (atau server ollama lain) yang sudah jalan memakai port 11434; jangan bentrok dengan layanan Homebrew.
  if ! curl -fs http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    brew services start ollama >/dev/null 2>&1 || true
  fi
fi
.venv/bin/python manage.py check || true
exec .venv/bin/python app.py
