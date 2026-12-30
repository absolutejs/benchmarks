#!/usr/bin/env bash
# Run from an empty scratch directory with the candidate Bun first on PATH.
set -euo pipefail
bench=$(dirname "$(realpath "$0")")
archive=$(realpath "$1")
examples=$(realpath "$2")
app=$(realpath "$3")
mkdir after
git -C "$examples" archive be13ab9574ec20b685b433862b3e23967d026728 crm | tar x
openssl genpkey -algorithm ED25519 -out trial.pem
cd crm
bun add --ignore-scripts "$archive" elysia@2.0.0-rc.1
for run in initial repeat1 repeat2 repeat3 edited; do
    echo "$run"
    if [[ $run == edited ]]; then
        sed -i 's/^export const PAGE_TAGLINE =$/export const PAGE_TAGLINE = "Warm edit " +/' src/shared/demo.ts
    fi
    /usr/bin/time -f '%e %M' -o "../$run.cost" bun node_modules/@absolutejs/absolute/dist/cli/index.js compile src/backend/server.ts --outdir dist --outfile ../after/aot --aot --aot-reuse-key ../trial.pem >"../$run.log" 2>&1
    test -s ../after/aot.aot.receipt.sig
    sha256sum ../after/{aot,aot.aot,aot.aot.json,aot.aot.receipt.sig} >"../$run.sha"
    if [[ $run == repeat* ]]; then
        grep -q 'Reusing verified AOT pair' "../$run.log"
        cmp ../initial.sha "../$run.sha"
    elif grep -q 'Reusing verified AOT pair' "../$run.log"; then
        exit 1
    fi
    if [[ $run == repeat3 || $run == edited ]]; then
        (cd .. && python3 -B "$bench/crm_browser.py" after "$app" --aot-pair)
        (cd .. && PYTHONPATH="$bench" python3 -B - "$run" <<'PY'
from crm_warm import check_page, command, Path, sys
for mode in ("aot", "shared"):
    check_page(command(Path("after").resolve(), mode), sys.argv[1] == "edited")
PY
        )
    fi
done
if cmp -s ../initial.sha ../edited.sha; then exit 1; fi
