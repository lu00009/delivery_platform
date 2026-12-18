#!/usr/bin/env bash
# Start command of the API service on Render's free plan (render.yaml).
#
# The free plan has no background workers and no pre-deploy command, so this
# one service applies the migrations, then runs the Celery worker (with beat
# embedded) next to the API. If either process exits, the other is stopped
# and the container exits, so Render restarts the whole service.
set -euo pipefail

# Render gives postgres://... URLs; the app's async engine needs the asyncpg driver.
if [[ "${DATABASE_URL:-}" =~ ^postgres(ql)?:// ]]; then
  export DATABASE_URL="postgresql+asyncpg://${DATABASE_URL#*://}"
fi

# One Key Value (Redis) instance: cache, Celery broker and Celery results in
# databases 0, 1 and 2. Explicitly set REDIS_URL / CELERY_* still win.
if [[ -n "${KEY_VALUE_URL:-}" ]]; then
  base="${KEY_VALUE_URL%/}"
  export REDIS_URL="${REDIS_URL:-$base/0}"
  export CELERY_BROKER_URL="${CELERY_BROKER_URL:-$base/1}"
  export CELERY_RESULT_BACKEND="${CELERY_RESULT_BACKEND:-$base/2}"
fi

alembic upgrade head

celery -A app.worker:celery_app worker --beat \
  --loglevel=INFO \
  --concurrency="${WORKER_CONCURRENCY:-1}" \
  --schedule=/tmp/celerybeat-schedule &
worker=$!

python -m app.server --port "${PORT:-8000}" &
api=$!

trap 'kill -TERM "$api" "$worker" 2>/dev/null || true' TERM INT

status=0
wait -n "$api" "$worker" || status=$?
kill -TERM "$api" "$worker" 2>/dev/null || true
wait || true
exit "$status"
