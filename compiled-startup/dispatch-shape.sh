#!/usr/bin/env bash
# Disposable copies only. Start after api-controls.sh in a fresh work directory.
set -euo pipefail
bench=$(cd "$(dirname "$0")" && pwd)
bash "$bench/api-dispatch.sh" --source-only
python3 -B "$bench/dispatch_shape.py"
cd controls
for mode in jit aot; do
    flags=()
    if [[ $mode == aot ]]; then flags+=(--aot); fi
    bun build --compile --production "${flags[@]}" shape.js --outfile "../shape-$mode" >"../shape-$mode.log" 2>&1
done
