#!/usr/bin/env bash
# Run in an isolated self-linked compiler checkout with signed dist.
set -euo pipefail
root=$PWD
runtime=$(bun -e 'console.log(process.execPath)')
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
mkdir -p "$work/site"/{html,htmx}/pages
cd "$work/site"
ln -s "$root/node_modules" node_modules
echo '{"private":true,"type":"module"}' >package.json
cat >absolute.config.ts <<'TS'
import { defineConfig } from "@absolutejs/absolute";
export default defineConfig({
  buildDirectory:'./build', htmlDirectory:'./html', htmxDirectory:'./htmx',
  compile: {elysiaAot:true}
});
TS
echo '<!doctype html><html><head><title>Full</title></head><body><h1>Full مرحبا</h1></body></html>' >html/pages/Full.html
echo '<!doctype html><html><head><title>Partial</title></head><body><p>Partial مرحبا</p></body></html>' >htmx/pages/Partial.html
cat >server.ts <<'TS'
import { Elysia } from 'elysia';
import { prepare, networking, asset, handleHTMLPageRequest, handleHTMXPageRequest } from '@absolutejs/absolute';
const {absolutejs,manifest} = await prepare();
const app = new Elysia().use(absolutejs)
    .get('/page/:id', () => handleHTMLPageRequest(asset(manifest,'Full')))
    .get('/partial/:id', () => handleHTMXPageRequest(asset(manifest,'Partial')))
    .get('/runtime/:id', ({params}) => process.env.RUNTIME_LABEL + '-' + params.id);
if (process.env.EXTRA_HOOK === "1") app.onBeforeHandle(() => 'changed');
app.get('/variant', () => 'original');
export const server = networking(app);
TS
bun "$root/dist/cli/index.js" compile server.ts --aot --outdir build --outfile ../site-bin
for path in /page/:id /partial/:id /runtime/:id /variant; do
    grep -Fq "\"$path\": _w" build/server.js
done
for suffix in '' .aot; do
    mounts=()
    if [[ $suffix == .aot ]]; then mounts=(-v "$runtime:/bun:ro"); fi
    docker run --rm --network none --memory 768m --user "$(id -u):$(id -g)" \
        -e HOME=/tmp -e PORT=3199 -e TELEMETRY_OFF=1 -e RUNTIME_LABEL=isolated \
        -v "$work/site-bin$suffix:/site:ro" "${mounts[@]}" -w /tmp "${AOT_TEST_IMAGE:-node:22-bookworm}" bash -ec '
        base=http://127.0.0.1:3199
        for variant in original changed; do
            if [[ $variant == changed ]]; then export EXTRA_HOOK=1; fi
            cmd=(/site)
            if [[ -f /bun ]]; then cmd=(/bun --aot-program-file /site); fi
            "${cmd[@]}" >server.log 2>&1 &
            pid=$!
            trap "cat server.log; kill $pid 2>/dev/null || true" EXIT
            curl -fsS --retry-connrefused --retry 6 --retry-delay 1 "$base/variant" >result
            test "$(cat result)" = "$variant"
            if [[ $variant == original ]]; then
                curl -fsS -D headers "$base/page/42" | grep -q "Full مرحبا"
                grep -iq "charset=utf-8" headers
                curl -fsS -H "HX-Request: true" "$base/partial/42" | grep -q "Partial مرحبا"
                test "$(curl -fsS "$base/runtime/42")" = isolated-42
                test "$(curl -s -o missing -w "%{http_code}" "$base/absent")" = 404
                if grep -Fq "[elysia-aot]" server.log; then exit 1; fi
            else
                grep -Fq "/variant differs from the AOT build, compiled at runtime" server.log
            fi
            kill "$pid"
            wait "$pid" || test "$?" = 143
            trap - EXIT
        done'
    echo "markup site$suffix passed"
done
