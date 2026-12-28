#!/usr/bin/env sh
# Production start: apply migrations, add demo accounts once if they are allowed, then serve.
set -eu
cd "$(dirname "$0")"
python manage.py migrate --noinput
if [ "${OUTCOMIA_ALLOW_DEMO:-0}" = 1 ]; then
    python manage.py seed_role_demo --if-empty
fi
exec gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-8000}" --workers "${WEB_CONCURRENCY:-2}" --threads 8
