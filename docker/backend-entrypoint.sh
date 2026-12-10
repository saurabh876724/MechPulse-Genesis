#!/bin/sh
# Applies pending Alembic migrations, then starts the API.
set -e
cd /app/backend
python -m alembic upgrade head
exec "$@"
