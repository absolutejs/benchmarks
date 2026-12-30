#!/usr/bin/env bash
# Use a fresh working directory. Keep the private package and logs local.
set -euo pipefail
bench=$(dirname "$(realpath "$0")")
examples=$(realpath "${1:?examples repository}")
framework=$(realpath "${2:?installed framework checkout with Playwright}")
archive=$(realpath "${3:?verified local npm archive}")
revision=be13ab9574ec20b685b433862b3e23967d026728
hash=6fed04c73ddbfd64a85ba8d577e182b9dfe58d88872b5c1f6f0a9e6fd077b3bb
echo "$hash  $archive" | sha256sum -c
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
mkdir after
ln -s "$framework" app
git -C "$examples" archive "$revision" crm | tar x
(cd crm && bun add --ignore-scripts "$archive" elysia@2.0.0-rc.1)
mv crm template
mv template/node_modules modules
mv modules/@absolutejs/absolute after/package

status=0
bash "$bench/crm-start.sh" after >start.log 2>&1 || status=1
for mode in jit aot; do
    cp -a template crm
    cp -a modules crm/node_modules
    cp -a after/package crm/node_modules/@absolutejs/absolute
    (
        cd crm
        cli=node_modules/@absolutejs/absolute/dist/cli/index.js
        if [[ "$mode" == jit ]]; then
            bun "$cli" typecheck >../typecheck.log 2>&1 || exit 1
        fi
        /usr/bin/time -o "../after/$mode.cost" -f '%e %M' bun "$cli" compile src/backend/server.ts --outdir dist --outfile "../after/$mode" --"$mode"
    )
    mv crm "after/$mode-tree"
done
python3 -B "$bench/crm_browser.py" after app >browser.log 2>&1 || status=1
if grep -Ei 'unhandled rejection|fetch\(\) URL is invalid|server exited with code [1-9]' start.log browser.log; then
    status=1
fi
if [[ "$status" == 0 ]]; then
    python3 -B "$bench/crm_result.py" . "$archive" >crm-fixed.json
fi
exit "$status"
