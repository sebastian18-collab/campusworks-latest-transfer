#!/bin/sh
set -eu
if [ -z "${DATABASE_URL:-}" ]; then
  DATABASE_URL="postgresql+psycopg://campus:$(cat /run/campus/dbpass)@db/campus"
  export DATABASE_URL
fi
alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port 8100 --forwarded-allow-ips="${TRUSTED_PROXY_IPS:-127.0.0.1}"
