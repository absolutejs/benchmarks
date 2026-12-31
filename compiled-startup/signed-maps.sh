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
mkdir template
git -C "$1" archive be13ab9574ec20b685b433862b3e23967d026728 crm | tar x
(cd crm && bun add --ignore-scripts "$archive" elysia@2.0.0-rc.13) >install.log 2>&1
sed -i '/export default defineConfig({/a\  static: { routes: ["/html", "/htmx"] },' crm/absolute.config.ts
mv crm/node_modules modules
mv crm template/crm
openssl genpkey -algorithm ed25519 -out key.pem
openssl pkey -in key.pem -pubout -out trusted.pem
cli=node_modules/@absolutejs/absolute/dist/cli/index.js
rounds=(0 1 2 3)
if [[ ${CRM_RESTART_HEAP:-0} == async ]]; then
    python3 -B "$(dirname "$(realpath "$0")")/restart_heap_probe.py" modules --async-gc
    rounds=(0 1)
elif [[ ${CRM_RESTART_HEAP:-0} == minimal ]]; then
    python3 -B "$(dirname "$(realpath "$0")")/restart_heap_probe.py" modules --minimal
    rounds=(0 1)
elif [[ ${CRM_RESTART_HEAP:-0} == 1 ]]; then
    python3 -B "$(dirname "$(realpath "$0")")/restart_heap_probe.py" modules
    rounds=(0 1)
fi
for round in "${rounds[@]}"; do
    order=(full private)
    if (( round % 2 )); then order=(private full); fi
    if [[ ${CRM_RESTART_HEAP:-0} == async ]]; then order=(private); fi
    for variant in "${order[@]}"; do
        echo "Build $round $variant"
        dest="$round/$variant"
        mkdir -p "$dest/jit"
        cp -a template/crm .
        mv modules crm/node_modules
        args=()
        if [[ $variant == private ]]; then
            args=(--private-dependency-maps "../$dest/maps" --signing-key ../key.pem)
        fi
        (cd crm && /usr/bin/time -f '%e %M' -o "../$dest/time" bun "$cli" compile \
            src/backend/server.ts --outdir dist --outfile "../$dest/jit/site" --jit "${args[@]}") >"$dest/build.log" 2>&1
        for page in html htmx; do
            test -s "crm/dist/_prerendered/$page.html"
            test ! -e "crm/dist/_prerendered/$page.guarded"
        done
        if [[ $variant == private ]]; then
            (cd crm && bun "$cli" resolve-stack --binary "../$dest/jit/site" --diagnostics "../$dest/maps" --public-key ../trusted.pem)
        fi
        mv crm/node_modules modules
        mv crm "$dest/tree"
    done
done
