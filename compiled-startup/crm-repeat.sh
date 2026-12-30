#!/usr/bin/env bash
# Rebuild the earlier production-entry comparison from its actual revisions.
set -euo pipefail
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
receipts=$(realpath "${1:?verified package directory}")
examples=$(realpath "${2:?examples checkout}")
mkdir historical
cd historical
git -C "$examples" archive 859677f56bd6f1636516c5aa550e720e3df08a07 crm | tar x
before=("$receipts"/a76df54d27a64f06efdc1badfd66a6ca8d815a77/*.tgz)
after=("$receipts"/21ad466c30d82790c6130ab4a4f833ecd35d3d31/*.tgz)
echo "d2ff59fd55bddf0e410b9bee450d690c8dc2af3c55d12d0d5ef26a3fc71d0d80  ${before[0]}" | sha256sum -c
echo "0ee0b43c310fd3151dc15e40194f9abc013d7ceb5305adf0c70dd754a4e918de  ${after[0]}" | sha256sum -c
(cd crm && bun add --ignore-scripts "${before[0]}" elysia@2.0.0-rc.1)
mv crm template
mv template/node_modules/@absolutejs/absolute original
for variant in after before;do
    echo "Building historical $variant"
    cp -a template crm
    declare -n package="$variant"
    mkdir -p "$variant" crm/node_modules/@absolutejs/absolute
    tar xzf "${package[0]}" -C crm/node_modules/@absolutejs/absolute --strip-components=1
    (
        cd crm
        find src -type f -print0 | sort -z | xargs -0 sha256sum >"../$variant/inputs"
        bun node_modules/@absolutejs/absolute/dist/cli/index.js compile src/backend/server.ts --outdir dist --outfile "../$variant/aot" --aot >"../$variant/log" 2>&1
    )
    mv crm "$variant/tree"
done
cmp before/inputs after/inputs
