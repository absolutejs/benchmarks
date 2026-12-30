#!/usr/bin/env bash
# Continue from native-reuse.sh in the same directory.
set -euo pipefail
bench=$(dirname "$(realpath "$0")")
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2 PAGE_DATA="$PWD/content.txt"
cd fixture
sed -i 's/static:{routes/static:{revalidate:60,routes/' absolute.config.ts
previous=0
for run in timed timed-repeat; do
    /usr/bin/time -f '%e %M' -o "../$run.cost" bun node_modules/@absolutejs/absolute/dist/cli/index.js compile server.ts --config absolute.config.ts --outdir dist --outfile ../output/aot --aot --aot-reuse-key ../local.pem >"../$run.log" 2>&1
    if grep -q 'Reusing verified AOT pair' "../$run.log"; then exit 1; fi
    test -s dist/_prerendered/docs/detail.meta
    stamp=$(cat dist/_prerendered/index.meta)
    test "$stamp" -gt "$previous"
    previous=$stamp
    sha256sum ../output/{aot,aot.aot,aot.aot.json,aot.aot.receipt.sig} >"../$run.sha"
    cd ..
    mv fixture hidden
    python3 -B "$bench/native_reuse.py" "$run"
    mv hidden fixture
    cd fixture
done
