#!/usr/bin/env bash
# Run from an api-build.sh routes output directory. Outputs include private reports.
set -euo pipefail
umask 077
bench=$(dirname "$(realpath "$0")")
stock=$(realpath "${1:?stock bun binary}")
app=$(realpath "${2:?absolutejs with Playwright installed}")
patched=$(realpath "$(command -v bun)")
echo "0a879d426a206a753394fb6fc922511a1f19b932bba880a3f9c8762112909e12  $patched" | sha256sum -c
echo "323303f7f3d43ff465f76d452a6a3a4a95c1493f76a4441b3f819f9a4e197f63  $stock" | sha256sum -c
test -f crm-aot/site.aot.json
test -d template
test ! -e crm
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
ulimit -c 0
for mode in unshaken trim stock; do
    mkdir "$mode"
    cp -a template crm
    (
        cd crm
        preload=()
        if [[ $mode != unshaken ]]; then export PATH="$(dirname "$stock"):$PATH"; fi
        if [[ $mode != stock ]]; then
            export SIZE_PROBE=$mode
            preload=(--preload "$bench/size-probe.js")
        fi
        bun "${preload[@]}" node_modules/@absolutejs/absolute/dist/cli/index.js compile \
            src/backend/server.ts --outdir dist --outfile "../$mode/site" --aot
    ) >"$mode.log" 2>&1
    mv crm "$mode/tree"
done
test "$(grep -c 'size probe: disable shaking' unshaken.log)" -ge 4
grep -q 'size probe: trim standalone' trim.log
python3 -B "$bench/size_probe.py" "$patched" "$stock"
export PATH="$(dirname "$stock"):$PATH"
for mode in trim stock; do
    ln -s site "$mode/aot"
    ln -s site.aot "$mode/aot.aot"
    python3 -B "$bench/crm_browser.py" "$mode" "$app" --aot-pair
done
