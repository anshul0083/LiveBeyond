#!/bin/sh
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/.pg-deps:$PWD/.cache-deps:$PWD/.tools/api"
sh local-postgres.sh || exit 1
exec ../LiveBeyond-V3/.venv/bin/python -m uvicorn api:app --host 127.0.0.1 --port 8112 --no-access-log
