#!/usr/bin/env bash
# Run after crm-pair.sh. Copy the candidate into an isolated source tree.
set -eu
root=$PWD
bench=$(dirname "$(realpath "$0")")
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cp -a template/. "$work/"
cp -a modules "$work/node_modules"
cp -a "${1:-after}/package" "$work/node_modules/@absolutejs/absolute"
cd "$work"
export PORT=$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])')
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
bun node_modules/@absolutejs/absolute/dist/cli/index.js start src/backend/server.ts --outdir dist &
pid=$!
trap 'kill -TERM "$pid" 2>/dev/null || true;wait "$pid" || true;rm -rf -- "$work"' EXIT
base=http://127.0.0.1:$PORT
for i in {1..300}; do
    if curl -fs --max-time 5 "$base/api/recent-contacts" >/dev/null;then break;fi
    kill -0 "$pid"
    sleep .5
done
curl -fsS --max-time 10 "$base/api/recent-contacts" >/dev/null
echo "Testing start"
node "$bench/crm-browser.mjs" "$root/app" "$base" start
