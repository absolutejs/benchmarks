#!/usr/bin/env bash
# Fresh work directory with the CRM exported from examples be13ab95.
set -euo pipefail
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
receipts=$(realpath "${1:?verified archives}")
before=("$receipts"/a76df54d27a64f06efdc1badfd66a6ca8d815a77/*.tgz)
after=("$receipts"/f8206aee450ea104b01c6e218eb2146c59b2f00c/*.tgz)
echo "d2ff59fd55bddf0e410b9bee450d690c8dc2af3c55d12d0d5ef26a3fc71d0d80  ${before[0]}" | sha256sum -c
echo "6fed04c73ddbfd64a85ba8d577e182b9dfe58d88872b5c1f6f0a9e6fd077b3bb  ${after[0]}" | sha256sum -c
(cd crm && bun add --ignore-scripts "${before[0]}" elysia@2.0.0-rc.1)
mv crm template
mv template/node_modules modules
mv modules/@absolutejs/absolute original
for pair in before/aot after/aot after/jit before/jit; do
    variant=${pair%/*}
    mode=${pair#*/}
    mkdir -p "$pair"
    cp -a template crm
    cp -a modules crm/node_modules
    mkdir crm/node_modules/@absolutejs/absolute
    declare -n package="$variant"
    tar xzf "${package[0]}" --strip-components=1 -C crm/node_modules/@absolutejs/absolute
    for run in clean warm edited; do
        echo "Building $pair $run"
        out="$PWD/$pair/$run"
        mkdir "$out"
        if [[ "$run" == edited ]]; then
            sed -i 's/^export const PAGE_TAGLINE =$/export const PAGE_TAGLINE = "Warm edit " +/' crm/src/shared/demo.ts
            grep -q 'Warm edit ' crm/src/shared/demo.ts
        fi
        (
            cd crm
            find src -type f -print0 | sort -z | xargs -0 sha256sum >"$out/inputs"
            /usr/bin/time -f '%e %M %U %S' -o "$out/cost" bun node_modules/@absolutejs/absolute/dist/cli/index.js compile src/backend/server.ts --outdir dist --outfile "../$pair/$mode" --"$mode" >"$out/log" 2>&1
        )
        cp "$pair/$mode" "$out/"
        if [[ "$mode" == aot ]];then cp "$pair/aot.aot" "$pair/aot.aot.json" "$out/";fi
        cat "$out/cost"
    done
    mv crm "$pair/tree"
done
