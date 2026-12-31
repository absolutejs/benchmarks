#!/usr/bin/env bash
# Run from a fresh private directory with the verified package and candidate.
set -euo pipefail
umask 077
archive=$(realpath "$1")
sha256sum -c <<SUMS
3e2f17786366c9f8e5a77288d5d269693b71be5fec49e7da24d3e4deccc65436  $(command -v bun)
df10dd8012aa77fb2c8636d7605a4b2503d05aa2503cbdc36db11e2ca68de983  $archive
SUMS
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
for release in blue green; do
    mkdir -p "$release/crm" "$release/release"
    (
        cd "$release/crm"
        echo '{"name":"edge-probe","type":"module","private":true}' >package.json
        echo 'export default {buildDirectory:"./build"}' >absolute.config.ts
        bun add --ignore-scripts "$archive" elysia@2.0.0-rc.13 >../install.log 2>&1
        cat >server.ts <<APP
import { Elysia } from 'elysia';
import { networking, prepare } from '@absolutejs/absolute';
const { absolutejs } = await prepare();
export const server = new Elysia().use(absolutejs)
    .get('/', () => '$release')
    .get('/version/:id', () => '$release-' + process.env.PORT)
    .use(networking);
APP
        bun node_modules/@absolutejs/absolute/dist/cli/index.js compile server.ts --outdir build \
            --outfile ../release/site --aot >../compile.log 2>&1
        echo "Built $release"
    )
done
