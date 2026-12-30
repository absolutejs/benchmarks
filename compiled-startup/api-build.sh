#!/usr/bin/env bash
# Fresh scratch directory with a pinned CRM source tree and patched Bun on PATH.
set -euo pipefail
archive=$(realpath "$1")
hash=d6ab84f37aaed0d5d99ca4d23520bd04524c11e2893a0b9aaf4363bb5458196f
if [[ ${2:-} == hooks ]]; then hash=e334b209b0bb0d5d7cab9e07f4bfb15faa153570744aef3cb2c33ec108c9c43e; fi
if [[ ${2:-} == protocol ]]; then hash=6be4c115ec46ed3d66082f62050a65ab81ff33e4b67272a1fbade44d1e680b25; fi
elysia=2.0.0-rc.1
if [[ ${2:-} == dispatch ]]; then
    hash=43a3fac3bc3a48d34ac506477800ddf62e1c753109048553a78fe90b65f0480a
    elysia=2.0.0-rc.13
fi
if [[ ${2:-} == routes || ${2:-} == production-debug || ${2:-} == process-workers ]]; then
    hash=f95edc7052bed5dace744fe7ab888c8ca6627eae2d623b170ead33aa02f28d07
    elysia=2.0.0-rc.13
    if [[ $2 == process-workers ]]; then hash=70e1fa409baa420fa640aed5122ce730d08458cd4c7beae26c8a6cebd2286847; fi
    if [[ $2 == production-debug ]]; then hash=7a4af891cf3715dd8c5cffc6afd5f8f1158c237aaa8fe99391c3242739df21a0; fi
    sed -i '/export default defineConfig({/a\  compile: { elysiaAot: true },' crm/absolute.config.ts
    grep -q 'elysiaAot: true' crm/absolute.config.ts
fi
echo "$hash  $archive" | sha256sum -c
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
(cd crm && bun add --ignore-scripts "$archive" "elysia@$elysia")
if [[ ${2:-} == dispatch || ${2:-} == production-debug || ${2:-} == process-workers || ${2:-} == routes ]]; then
    (cd crm && bun -e 'if (require("./node_modules/elysia/package.json").version !== "2.0.0-rc.13") throw Error("unexpected Elysia")')
fi
mv crm template
for mode in jit aot; do
    mkdir "crm-$mode"
    cp -a template crm
    (cd crm && bun node_modules/@absolutejs/absolute/dist/cli/index.js compile src/backend/server.ts --outdir dist --outfile "../crm-$mode/site" --"$mode") >"crm-$mode.log" 2>&1
    mv crm "crm-$mode/tree"
done
