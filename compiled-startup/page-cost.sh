#!/usr/bin/env bash
# Run from a disposable framework checkout after frozen install and self-link.
set -euo pipefail
root=$PWD
out=$(realpath -m "$1")
old=$(realpath "$2")
fixed=$(realpath "$3")
runtime=$(realpath "$(command -v bun)")
test ! -e "$root/dist"
test "$(git rev-parse HEAD)" = 541e5c1e56a7eddc1d90e2889b05e74bd49d5cb6
test "$(realpath node_modules/@absolutejs/absolute)" = "$root"
sha256sum -c <<SUMS
3e2f17786366c9f8e5a77288d5d269693b71be5fec49e7da24d3e4deccc65436  $runtime
0208f7492a41f2e57b15bed3749ae5cd7d2b24d6a2bcdeb319a3ecde6cb25e2e  $old
8cadbe52ee640eee6feed8e9eb2e7a1893356871a56e58f51dac62c89acde7e1  $fixed
SUMS
mkdir -m 700 "$out"
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
for rev in old fixed; do
    tar -xzf "${!rev}" --strip-components=1 package/dist
    mkdir "$out/$rev"
    for mode in jit aot; do
        site=$(mktemp -d "$out/build.XXXXXXXX")
        ln -s "$root/node_modules" "$site/node_modules"
        cd "$site"
        mkdir public
        printf 'body{color:navy}\n' >public/style.css
        echo '{"name":"page-cost","type":"module"}' >package.json
        cat >absolute.config.ts <<'TS'
export default {
    buildDirectory: './out', publicDirectory: './public',
    static: {routes: ['/page']}, compile: {elysiaAot: true}
};
TS
        cat >server.ts <<'TS'
import { Elysia } from 'elysia';
import { networking, prepare } from '@absolutejs/absolute';
const { absolutejs } = await prepare();
let renders = 0;
export const server = new Elysia().use(absolutejs)
    .get('/page', () => {
        renders++;
        return new Response('<!doctype html><html><body>stored-page</body></html>',
            {headers: {'content-type':'text/html; charset=utf-8'}});
    })
    .get('/state', () => ({ renders }))
    .use(networking);
TS
        bun "$root/dist/cli/index.js" compile server.ts --config absolute.config.ts \
            --outdir out --outfile out/site "--$mode" >"$out/$rev/$mode.log" 2>&1
        test -s out/_prerendered/page.html
        test -s out/style.css
        cp out/site "$out/$rev/$mode"
        if [[ $mode == aot ]]; then
            cp out/site.aot "$out/$rev/shared"
            cp out/site.aot.json "$out/$rev/manifest.json"
        fi
        cd "$root"
    done
    mv dist "$out/$rev/dist"
done
