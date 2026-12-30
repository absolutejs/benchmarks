#!/usr/bin/env bash
# Continue in the disposable checkout and output directory from aot-build.sh.
set -euo pipefail
root=$PWD
output=$(realpath "${1:?output from aot-build.sh}")
archive=$(realpath "${2:?verified packed-dependency framework archive}")
echo "26f01cf91c439f45de764921aee1dbc25aa06bf1f9fa0fa55c7cdbe0af1bf0c3  $archive" | sha256sum -c
test ! -e "$output/packed"
test ! -e "$output/fixed"
test -x "$output/current/jit"
mv dist "$output/current/dist"
tar -xzf "$archive" --strip-components=1 package/dist
export FIXTURE_ROOT="$output/fixed" TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
bash "$output/fixture.sh"
(
    cd "$FIXTURE_ROOT/site"
    find . -type f -print0 | sort -z | xargs -0 sha256sum >../inputs
    cmp ../inputs "$output/current/inputs"
    /usr/bin/time -f '%e %M' -o ../jit.time bun "$root/dist/cli/index.js" compile server.ts --outdir build --outfile ../jit --jit
    mv build ../jit-build
)
mv "$FIXTURE_ROOT" "$output/packed"
