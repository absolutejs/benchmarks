#!/usr/bin/env bash
# Run in a disposable, self-linked framework checkout with no dist directory.
set -euo pipefail
root=$PWD
work=$(realpath "${1:?empty output directory}")
receipts=$(realpath "${2:?verified local receipts}")
test ! -e dist
[[ $(realpath node_modules/@absolutejs/absolute) == "$root" ]]
[[ $(git rev-parse HEAD) == 26dc1059362dd4fa580209221547593a10c9a659 ]]
[[ -z $(ls -A "$work") ]]
export FIXTURE_ROOT="$work/fixed" ABSOLUTE_BUILD_WORKERS=2 TELEMETRY_OFF=1
grep -qx 'for mode in jit aot; do' scripts/testMixedAot.sh
sed -e '/^for mode in jit aot; do/,$d' -e 's|^work=$(mktemp -d)$|work=$FIXTURE_ROOT|' -e '/^trap cleanup EXIT/d' scripts/testMixedAot.sh >"$work/fixture"
before=("$receipts/7ec75915c5a45b06cc54c9522f590040e4bd5ca6/"*.tgz)
after=("$receipts/$(git rev-parse HEAD)/"*.tgz)
echo "26f01cf91c439f45de764921aee1dbc25aa06bf1f9fa0fa55c7cdbe0af1bf0c3  ${before[0]}" | sha256sum -c
echo "e87e2211f1130d50f96148815aea6c359669be790039366c68ce68b91190dd21  ${after[0]}" | sha256sum -c

sample() {
    local version=$1 run=$2 archive=$3
    test ! -e dist
    tar -xzf "$archive" --strip-components=1 package/dist
    bash "$work/fixture"
    (
        cd "$FIXTURE_ROOT/site"
        find . -type f -print0 | sort -z | xargs -0 sha256sum >../inputs
        /usr/bin/time -f '%e %M' -o ../cost bun "$root/dist/cli/index.js" compile server.ts --outdir build --outfile ../jit --jit
    )
    mkdir -p "$work/$version"
    mv dist "$FIXTURE_ROOT/dist"
    mv "$FIXTURE_ROOT" "$work/$version/$run"
}
for n in 1 2;do sample before "$n" "${before[0]}";done
for n in 1 2;do sample after "$n" "${after[0]}";done
tar -xzf "${after[0]}" --strip-components=1 package/dist
AOT_TEST_OUTPUT="$work/smoke" AOT_TEST_CLI="$root/dist/cli/index.js" bash scripts/testMixedAot.sh
mv dist "$work/browserdist"
export ABSOLUTE_BUILD_TRACE=1
sample before trace "${before[0]}"
sample after trace "${after[0]}"
mv "$work/browserdist" dist
