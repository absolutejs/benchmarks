#!/usr/bin/env bash
# Run from a fresh api-build.sh routes directory made with the original candidate.
set -euo pipefail
umask 077
bench=$(dirname "$(realpath "$0")")
original=$(realpath "$(command -v bun)")
updated=$(realpath "${1:?rebuilt bun}")
app=$(realpath "${2:?absolutejs with Playwright}")
echo "0a879d426a206a753394fb6fc922511a1f19b932bba880a3f9c8762112909e12  $original" | sha256sum -c
echo "3e2f17786366c9f8e5a77288d5d269693b71be5fec49e7da24d3e4deccc65436  $updated" | sha256sum -c
test "$("$updated" --revision)" = "$("$original" --revision)"
test -d template
test ! -e crm
export PATH="$(dirname "$updated"):$PATH" TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
test "$(realpath "$(command -v bun)")" = "$updated"
ulimit -c 0
for mode in rebuilt trim; do
    mkdir "$mode"
    cp -a template crm
    (
        cd crm
        preload=()
        if [[ $mode == trim ]]; then
            export SIZE_PROBE=trim
            preload=(--preload "$bench/size-probe.js")
        fi
        bun "${preload[@]}" node_modules/@absolutejs/absolute/dist/cli/index.js compile \
            src/backend/server.ts --outdir dist --outfile "../$mode/site" --aot
    ) >"$mode.log" 2>&1
    mv crm "$mode/tree"
    cmp crm-aot/tree/dist/server.js "$mode/tree/dist/server.js"
done
grep -q 'size probe: trim standalone' trim.log
PYTHONPATH="$bench" python3 -B - "$original" "$updated" <<'PY'
import json
from pathlib import Path
import sys
from size_probe import digest, measure, summarize

old, new = map(Path, sys.argv[1:])
if digest(old) == digest(new):
    raise ValueError("same runtime")
results = {"original": digest(old), "rebuilt": digest(new),
           "server": digest(Path("crm-aot/tree/dist/server.js")),
           "bytes": {name: measure(Path(name), runtime) for name, runtime in
                     (("crm-aot", old), ("rebuilt", new), ("trim", new))},
           "report_lines": summarize(Path("trim.log").read_text())}
Path("sizes.json").write_text(json.dumps(results, indent=2)+"\n")
PY
for mode in crm-aot rebuilt trim; do
    ln -s site "$mode/aot"
    ln -s site.aot "$mode/aot.aot"
    (
        if [[ $mode == crm-aot ]]; then export PATH="$(dirname "$original"):$PATH"; fi
        python3 -B "$bench/crm_browser.py" "$mode" "$app" --aot-pair
    ) >"$mode.browser" 2>&1
done
cat sizes.json
