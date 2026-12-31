#!/bin/sh
set -eu
cd "$(dirname "$0")"
sh py32 -m pip install --only-binary=:all: --target .pg-deps -r requirements-trips.txt
if [ -z "${LIVEBEYOND_DATABASE_URL:-}" ]; then
  node=.tools/runtime/node_modules/node-bin-darwin-arm64/bin/node
  "$node" .tools/package/bin/npm-cli.js install --prefix .pg-local --ignore-scripts --no-audit --no-fund --save-exact '@embedded-postgres/darwin-arm64@17.12.0-beta.19'
  "$node" .pg-local/node_modules/@embedded-postgres/darwin-arm64/scripts/hydrate-symlinks.js
  sh local-postgres.sh
fi
