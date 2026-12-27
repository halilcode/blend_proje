#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
port="${1:-8000}"
if [ ! -x .venv/bin/python ]; then
    printf '%s\n' 'Run sh setup.sh first.' >&2
    exit 1
fi
exec .venv/bin/python manage.py runserver "127.0.0.1:$port"

