#!/usr/bin/env bash
# Run from a fresh private directory with the verified package and candidate.
set -euo pipefail
umask 077
archive=$(realpath "$2")
sha256sum -c <<SUMS
3e2f17786366c9f8e5a77288d5d269693b71be5fec49e7da24d3e4deccc65436  $(command -v bun)
df10dd8012aa77fb2c8636d7605a4b2503d05aa2503cbdc36db11e2ca68de983  $archive
SUMS
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
git -C "$1" archive be13ab9574ec20b685b433862b3e23967d026728 crm | tar x
(cd crm && bun add --ignore-scripts "$archive" elysia@2.0.0-rc.13) >install.log 2>&1
sed -i '/export default defineConfig({/a\  static: { routes: ["/html", "/htmx"] },' crm/absolute.config.ts
mkdir release
(cd crm && bun node_modules/@absolutejs/absolute/dist/cli/index.js compile src/backend/server.ts \
    --outdir dist --outfile ../release/site --aot) >compile.log 2>&1
sha256sum release/site.aot.json | cut -d' ' -f1 >manifest.pin
