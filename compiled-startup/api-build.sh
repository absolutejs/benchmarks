#!/usr/bin/env bash
# Fresh scratch directory with a pinned CRM source tree and patched Bun on PATH.
set -euo pipefail
archive=$(realpath "$1")
echo "d6ab84f37aaed0d5d99ca4d23520bd04524c11e2893a0b9aaf4363bb5458196f  $archive" | sha256sum -c
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
(cd crm && bun add --ignore-scripts "$archive" elysia@2.0.0-rc.1)
mv crm template
for mode in jit aot; do
    mkdir "crm-$mode"
    cp -a template crm
    (cd crm && bun node_modules/@absolutejs/absolute/dist/cli/index.js compile src/backend/server.ts --outdir dist --outfile "../crm-$mode/site" --"$mode") >"crm-$mode.log" 2>&1
    mv crm "crm-$mode/tree"
done
