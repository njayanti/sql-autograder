#!/usr/bin/env bash
# Setup sekali jalan untuk macOS (Apple Silicon atau Intel): MySQL, Ollama, model kecil, virtualenv, akun sandbox.
set -euo pipefail
cd "$(dirname "$0")/.."

[[ "$(uname)" == "Darwin" ]] || { echo "Skrip ini khusus macOS."; exit 1; }
command -v brew >/dev/null || { echo "Homebrew belum terpasang. Pasang dari https://brew.sh lalu jalankan ulang."; exit 1; }
command -v python3 >/dev/null || { echo "Python 3 tidak ditemukan. Jalankan: brew install python"; exit 1; }

MODEL="${OLLAMA_MODEL:-llama3:8b}"

echo "==> Memasang MySQL dan Ollama (Homebrew)"
brew list mysql  >/dev/null 2>&1 || brew install mysql
brew services start mysql  >/dev/null
# Ollama.app (atau server ollama lain) yang sudah jalan memakai port 11434; jangan bentrok dengan layanan Homebrew.
if curl -fs http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  echo "    Ollama sudah berjalan di 127.0.0.1:11434, layanan Homebrew dilewati"
else
  command -v ollama >/dev/null || brew list ollama >/dev/null 2>&1 || brew install ollama
  brew services start ollama >/dev/null
fi

MYSQL_BIN="$(brew --prefix mysql)/bin"
echo "==> Menunggu MySQL"
for _ in $(seq 1 60); do "$MYSQL_BIN/mysqladmin" ping --silent 2>/dev/null && break; sleep 1; done
"$MYSQL_BIN/mysqladmin" ping --silent 2>/dev/null || { echo "MySQL tidak merespons. Cek: brew services list"; exit 1; }

# Pertahankan kata sandi yang sudah ada di .env supaya tidak berubah tiap setup.
getenv() { [[ -f .env ]] && grep -E "^$1=" .env | tail -1 | cut -d= -f2- || true; }
ADMIN_PW="$(getenv MYSQL_ADMIN_PASSWORD)"; ADMIN_PW="${ADMIN_PW:-$(openssl rand -hex 12)}"
RO_PW="$(getenv MYSQL_RO_PASSWORD)";       RO_PW="${RO_PW:-$(openssl rand -hex 12)}"
ADMIN_TOKEN="$(getenv ADMIN_TOKEN)";       ADMIN_TOKEN="${ADMIN_TOKEN:-$(openssl rand -hex 8)}"

echo "==> Membuat akun MySQL (ag_admin untuk skema, ag_ro hanya SELECT)"
# MySQL Homebrew: root tanpa kata sandi lewat socket. Bila root Anda berkata sandi, jalankan dengan MYSQL_ROOT_ARGS="-uroot -pSANDI".
"$MYSQL_BIN/mysql" ${MYSQL_ROOT_ARGS:--uroot} <<SQL
CREATE USER IF NOT EXISTS 'ag_admin'@'localhost' IDENTIFIED BY '${ADMIN_PW}';
ALTER USER 'ag_admin'@'localhost' IDENTIFIED BY '${ADMIN_PW}';
GRANT ALL PRIVILEGES ON \`ag\_%\`.* TO 'ag_admin'@'localhost';
CREATE USER IF NOT EXISTS 'ag_ro'@'localhost' IDENTIFIED BY '${RO_PW}';
ALTER USER 'ag_ro'@'localhost' IDENTIFIED BY '${RO_PW}';
GRANT SELECT ON \`ag\_%\`.* TO 'ag_ro'@'localhost';
FLUSH PRIVILEGES;
SQL

if [[ ! -f .env ]]; then if [[ -f .env.example ]]; then cp .env.example .env; else touch .env; fi; fi
setenv() { if grep -qE "^$1=" .env; then sed -i '' -E "s|^$1=.*|$1=$2|" .env; else echo "$1=$2" >> .env; fi; }
setenv MYSQL_ADMIN_PASSWORD "$ADMIN_PW"; setenv MYSQL_RO_PASSWORD "$RO_PW"
setenv ADMIN_TOKEN "$ADMIN_TOKEN"; setenv OLLAMA_MODEL "$MODEL"

echo "==> Mengunduh model Ollama: $MODEL (sekitar 4,7 GB untuk llama3:8b)"
for _ in $(seq 1 30); do curl -fs http://127.0.0.1:11434/api/tags >/dev/null && break; sleep 1; done
ollama pull "$MODEL"

echo "==> Membuat virtualenv dan memasang dependensi Python"
[[ -d .venv ]] || python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt

echo "==> Menyiapkan database demo"
.venv/bin/python manage.py init-db
.venv/bin/python manage.py check

cat <<MSG

Selesai.
  Jalankan aplikasi : ./scripts/run.sh   (http://127.0.0.1:5001)
  Panel instruktur  : http://127.0.0.1:5001/instructor   token: ${ADMIN_TOKEN}
  (token tersimpan di .env sebagai ADMIN_TOKEN)
MSG
