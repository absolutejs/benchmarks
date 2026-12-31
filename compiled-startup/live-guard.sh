#!/usr/bin/env bash
# Run in an exported dcb9ceba tree after installing its locked dependencies.
set -euo pipefail
root=$PWD
out=$(realpath -m "$1")
old=$(realpath "$2")
fixed=$(realpath "$3")
test "$(realpath node_modules/@absolutejs/absolute)" = "$root"
test ! -e dist
sha256sum -c <<SUMS
3e2f17786366c9f8e5a77288d5d269693b71be5fec49e7da24d3e4deccc65436  $(command -v bun)
6ade7fff208ea4c54ad5a7b491568eea73f633ac85919df427882d6b8207f17e  $old
07c5dfd73002580fe3906f7bfd0182ce4d1e610adad0a92644660e20db43cb39  $fixed
SUMS
mkdir -m700 "$out"
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
unset GUARD
revisions=(fixed old)
if [[ ${PROFILE_GC:-0} == 1 ]]; then
    test "${ROUTE_PROBE:-0}" = 0
    profiler=$(realpath "$(dirname "$0")/guard_gc_probe.py")
    JIT_ONLY=1
fi
if [[ ${ROUTE_PROBE:-0} == 1 ]]; then
    revisions=(old)
    probe=$(realpath "$(dirname "$0")/route_probe.py")
    JIT_ONLY=1
fi
for rev in "${revisions[@]}"; do
    tar -xzf "${!rev}" --strip-components=1 package/dist
    if [[ ${PROFILE_GC:-0} == 1 ]]; then python3 -B "$profiler" dist "$rev"; fi
    if [[ ${ROUTE_PROBE:-0} == 1 ]]; then python3 -B "$probe" dist; fi
    mkdir "$out/$rev"
    modes=(jit aot)
    if [[ ${JIT_ONLY:-0} == 1 ]]; then modes=(jit); fi
    for mode in "${modes[@]}"; do
        site=$(mktemp -d "$out/build.XXXXXXXX")
        ln -s "$root/node_modules" "$site/node_modules"
        cd "$site"
        echo '{"name":"live-guard","type":"module"}' >package.json
        cat >absolute.config.ts <<'TS'
export default {
    buildDirectory: './out',
    static: {routes: ['/page','/other']}, compile: {elysiaAot: true}
};
TS
        cat >server.ts <<'TS'
import { Elysia } from 'elysia';
import { networking, prepare } from '@absolutejs/absolute';
const { absolutejs } = await prepare();
const policy = process.env.GUARD;
let guards = 0, renders = 0;
function render() {
    renders++;
    return new Response('<!doctype html><html><body>stored-page</body></html>',
        {headers: {'content-type':'text/html; charset=utf-8'}});
}
const app = new Elysia().use(absolutejs).get('/other', () => render());
for (let i = 0; i < 128; i++) app.get('/api/' + i, () => i);
export const server = app.get('/page', policy ? {
    beforeHandle() {
        guards++;
        if (policy === 'deny') return new Response('denied', {status:403});
    }
} : {}, render).get('/state', () => ({guards, renders})).use(networking);
TS
        bun "$root/dist/cli/index.js" compile server.ts --config absolute.config.ts \
            --outdir out --outfile out/site "--$mode" >"$out/$rev/$mode.log" 2>&1
        for path in page other; do
            test -s "out/_prerendered/$path.html"
            test ! -e "out/_prerendered/$path.guarded"
        done
        cp out/site "$out/$rev/$mode"
        if [[ $mode == aot ]]; then
            cp out/site.aot "$out/$rev/shared"
            cp out/site.aot.json "$out/$rev/manifest.json"
        fi
        cd "$root"
    done
    mv dist "$out/$rev/dist"
done
