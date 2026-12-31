export NEXT_TELEMETRY_DISABLED=1
exec .tools/runtime/node_modules/node-bin-darwin-arm64/bin/node node_modules/next/dist/bin/next dev --webpack -H 127.0.0.1 -p 3200
