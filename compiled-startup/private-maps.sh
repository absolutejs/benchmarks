#!/usr/bin/env bash
# Run in a fresh private directory with the verified candidate first on PATH.
set -euo pipefail
umask 077
bench=$(dirname "$(realpath "$0")")
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
CRM_PREPARE_ONLY=1 bash "$bench/first-burst.sh" "$@"
mv modules template/node_modules
python3 -B "$bench/private_maps_probe.py" template
mv template/node_modules modules
for variant in full private; do
    mkdir -p "$variant/jit"
    cp -a template crm
    mv modules crm/node_modules
    (cd crm && CRM_MAP_VARIANT="$variant" bun node_modules/@absolutejs/absolute/dist/cli/index.js compile \
        src/backend/server.ts --outdir dist --outfile "../$variant/jit/site" --jit) >"$variant/build.log" 2>&1
    mv crm/node_modules modules
    mv crm "$variant/tree"
done
