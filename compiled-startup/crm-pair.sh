#!/usr/bin/env bash
# Run only in a fresh disposable directory with a prepared crm tree.
set -euo pipefail
receipts=$(realpath "${1:?verified archive directory}")
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
test -d crm/node_modules
mkdir template
mv crm/node_modules ./modules
cp -a crm/. template/
mv crm initial
mv modules/@absolutejs/absolute initial/package
for variant in before after;do
    case "$variant" in
        before) rev=a76df54d27a64f06efdc1badfd66a6ca8d815a77; hash=d2ff59fd55bddf0e410b9bee450d690c8dc2af3c55d12d0d5ef26a3fc71d0d80 ;;
        after) rev=21ad466c30d82790c6130ab4a4f833ecd35d3d31; hash=0ee0b43c310fd3151dc15e40194f9abc013d7ceb5305adf0c70dd754a4e918de ;;
    esac
    archive=("$receipts/$rev/"*.tgz)
    echo "$hash  ${archive[0]}" | sha256sum -c
    mkdir "$variant"
    mkdir modules/@absolutejs/absolute
    tar xzf "${archive[0]}" -C modules/@absolutejs/absolute --strip-components=1
    for mode in jit aot;do
        echo "Building $variant $mode"
        cp -a template crm
        (cd crm && find . -type f -print0 | sort -z | xargs -0 sha256sum) >"$variant/$mode.inputs"
        cmp before/jit.inputs "$variant/$mode.inputs"
        mv modules crm/node_modules
        (
            cd crm
            /usr/bin/time -o "../$variant/$mode.cost" -f '%e %M' bun node_modules/@absolutejs/absolute/dist/cli/index.js compile src/backend/server.ts --outdir dist --outfile "../$variant/$mode" --"$mode"
        )
        mv crm/node_modules modules
        mv crm "$variant/$mode-tree"
    done
    mv modules/@absolutejs/absolute "$variant/package"
done
