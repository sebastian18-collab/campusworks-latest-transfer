#!/bin/sh
set -eu
if [ -z "${DATABASE_URL:-}" ]; then
  export DATABASE_URL="postgresql+psycopg://campus:$(cat /run/campus/dbpass)@db/campus"
fi
exec python -m "$@"
