#!/usr/bin/env bash
# Alternative to Docker Compose: run the Flask API against a local Postgres.
# Assumes macOS Homebrew PostgreSQL 16 (Apple Silicon paths below).
# Prefer: docker compose up --build  (see README)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

if [[ ! -f "$ROOT/.env" ]]; then
  echo "Copy .env.example to .env and add Plaid sandbox keys first."
  exit 1
fi

export PATH="/opt/homebrew/opt/postgresql@16/bin:${PATH}"
if ! command -v pg_isready >/dev/null 2>&1; then
  echo "pg_isready not found. Install Homebrew postgresql@16, or use: docker compose up --build"
  exit 1
fi
if ! pg_isready -h localhost -p 5432 >/dev/null 2>&1; then
  echo "Starting PostgreSQL..."
  pg_ctl -D /opt/homebrew/var/postgresql@16 -l /tmp/pg16-financial-copilot.log start || true
  sleep 1
fi

cd "$ROOT/backend"
if [[ ! -d .venv ]]; then
  python3 -m venv .venv
  source .venv/bin/activate
  pip install -r requirements.txt
else
  source .venv/bin/activate
fi

alembic upgrade head
echo "API on http://127.0.0.1:5001"
exec flask --app wsgi:app run --host=127.0.0.1 --port=5001 --reload
