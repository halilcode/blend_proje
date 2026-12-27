#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
mode=fresh
demo=
while [ "$#" -gt 0 ]; do
    case "$1" in
        --mode) shift; mode="${1:?supply fresh or restore}" ;;
        --demo) demo=--demo ;;
        *) printf '%s\n' "Unknown option: $1" >&2; exit 2 ;;
    esac
    shift
done
case "$mode" in fresh|restore) ;; *) exit 2 ;; esac
if [ "$mode" = restore ] && [ -n "$demo" ]; then
    printf '%s\n' "Demo is available only for a fresh database." >&2
    exit 2
fi
python_exe="${OUTCOMIA_PYTHON:-python3}"
"$python_exe" -c "import sys; raise SystemExit(0 if sys.version_info >= (3,12) else 'Install Python 3.12 or newer first.')"
if [ ! -x .venv/bin/python ]; then
    "$python_exe" -m venv .venv
fi
.venv/bin/python -m pip install -r requirements.txt
if [ -n "$demo" ]; then
    exec .venv/bin/python scripts/configure_local.py --mode "$mode" --demo
fi
exec .venv/bin/python scripts/configure_local.py --mode "$mode"

