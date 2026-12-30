#!/usr/bin/env bash
# Fresh scratch directory with a pinned CRM source tree and patched Bun on PATH.
set -euo pipefail
archive=$(realpath "$1")
hash=d6ab84f37aaed0d5d99ca4d23520bd04524c11e2893a0b9aaf4363bb5458196f
if [[ ${2:-} == hooks ]]; then hash=e334b209b0bb0d5d7cab9e07f4bfb15faa153570744aef3cb2c33ec108c9c43e; fi
if [[ ${2:-} == protocol ]]; then hash=6be4c115ec46ed3d66082f62050a65ab81ff33e4b67272a1fbade44d1e680b25; fi
echo "$hash  $archive" | sha256sum -c
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
(cd crm && bun add --ignore-scripts "$archive" elysia@2.0.0-rc.1)
mv crm template
for mode in jit aot; do
    mkdir "crm-$mode"
    cp -a template crm
    (cd crm && bun node_modules/@absolutejs/absolute/dist/cli/index.js compile src/backend/server.ts --outdir dist --outfile "../crm-$mode/site" --"$mode") >"crm-$mode.log" 2>&1
    mv crm "crm-$mode/tree"
done
