#!/bin/sh
set -eu
cd "$(dirname "$0")"
[ -z "${LIVEBEYOND_DATABASE_URL:-}" ] || exit 0
bin="$PWD/.pg-local/node_modules/@embedded-postgres/darwin-arm64/native/bin"
db="$PWD/.pg-data"
umask 077
mkdir -p "$db"
if [ ! -e "$db/PG_VERSION" ]; then
  "$bin/initdb" -D "$db" -U livebeyond --auth-local=trust --auth-host=reject --locale=C -E UTF8
fi
if ! "$bin/pg_ctl" status -D "$db" >/dev/null; then
  "$bin/pg_ctl" -D "$db" -l "$db/server.log" -o "-h '' -k '$db' -p 55432" -w start
fi
