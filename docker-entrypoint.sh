#!/bin/sh
set -eu
: "${POSTGRES_HOST:?PostgreSQL requis}"
python manage.py migrate --noinput
python manage.py check_timezone
if [ -n "${IMPORT_FILE:-}" ]; then
    python manage.py import_schedule "$IMPORT_FILE"
elif [ "${DEMO_SEED:-0}" = 1 ]; then
    if [ "${DEMO_TODAY:-0}" = 1 ]; then
        python manage.py seed_demo --days 2 --include-today
    else
        python manage.py seed_demo
    fi
fi
exec "$@"
