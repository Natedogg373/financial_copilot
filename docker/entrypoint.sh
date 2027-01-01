#!/bin/sh
# Idempotent schema migrate, then serve API + SPA on $PORT (default 3007).
set -eu

cd /app

echo "Running alembic upgrade head..."
alembic upgrade head

PORT="${PORT:-3007}"
echo "Starting gunicorn on 0.0.0.0:${PORT}"
exec gunicorn -b "0.0.0.0:${PORT}" \
  --workers "${WEB_CONCURRENCY:-2}" \
  --timeout "${GUNICORN_TIMEOUT:-120}" \
  --access-logfile - \
  --error-logfile - \
  --capture-output \
  wsgi:app
