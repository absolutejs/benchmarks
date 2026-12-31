#!/usr/bin/env bash
# Run in a fresh disposable directory.
set -euo pipefail
bench=$(dirname "$(realpath "$0")")
examples=$(realpath "$1")
archive=$(realpath "$2")
sha256sum -c <<SUMS
3e2f17786366c9f8e5a77288d5d269693b71be5fec49e7da24d3e4deccc65436  $(command -v bun)
07c5dfd73002580fe3906f7bfd0182ce4d1e610adad0a92644660e20db43cb39  $archive
SUMS
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
mkdir jit after1
git -C "$examples" archive be13ab9574ec20b685b433862b3e23967d026728 crm | tar x
cd crm
bun add --ignore-scripts "$archive" elysia@2.0.0-rc.13 >../install.log 2>&1
sed -i '/export default defineConfig({/a\  static: { routes: ["/html", "/htmx"] },' absolute.config.ts
cd ..
mv crm template
mv template/node_modules modules
if [[ ${CRM_PREPARE_ONLY:-0} == 1 ]]; then exit 0; fi
for mode in jit aot; do
    dest=jit
    if [[ $mode == aot ]]; then dest=after1; fi
    cp -a template crm
    if [[ ${PROFILE_CRM_INIT:-0} == 1 ]]; then cp -a modules crm/node_modules; else mv modules crm/node_modules; fi
    if [[ ${PROFILE_CRM_INIT:-0} == 1 ]]; then python3 -B "$bench/crm_init_probe.py" crm; fi
    (cd crm && bun node_modules/@absolutejs/absolute/dist/cli/index.js compile src/backend/server.ts \
        --outdir dist --outfile "../$dest/site" --"$mode") >"$dest/build.log" 2>&1
    for page in html htmx; do
        test -s "crm/dist/_prerendered/$page.html"
        test ! -e "crm/dist/_prerendered/$page.guarded"
    done
    if [[ ${PROFILE_CRM_INIT:-0} != 1 ]]; then mv crm/node_modules modules; fi
    mv crm "$dest/tree"
done
