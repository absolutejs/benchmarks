#!/usr/bin/env bash
# Run in a fresh, self-linked checkout with dependencies installed.
set -euo pipefail
root=$PWD
bench=$(dirname "$(realpath "$0")")
work=$(realpath "${1:?empty output directory}")
receipts=$(realpath "${2:?trusted verified local archives}")
test ! -e dist
[[ -z $(ls -A "$work") ]]
[[ $(git rev-parse HEAD) == 21ad466c30d82790c6130ab4a4f833ecd35d3d31 ]]
[[ $(realpath node_modules/@absolutejs/absolute) == "$root" ]]
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2 FIXTURE_ROOT="$work/fixed"
grep -qx 'for mode in jit aot; do' scripts/testMixedAot.sh
sed -e '/^for mode in jit aot; do/,$d' -e 's|^work=$(mktemp -d)$|work=$FIXTURE_ROOT|' -e '/^trap cleanup EXIT/d' scripts/testMixedAot.sh >"$work/fixture"
for version in before after;do
    case $version in
        before) rev=452ed0e6dced2c23134f3ed115f133b1c843d6c3; hash=55ef5fa91178272df90f87554eef6a9579095ee3bb682c1aee248a0276bd85ee ;;
        after) rev=$(git rev-parse HEAD); hash=0ee0b43c310fd3151dc15e40194f9abc013d7ceb5305adf0c70dd754a4e918de ;;
    esac
    archive=("$receipts/$rev/"*.tgz)
    echo "$hash  ${archive[0]}" | sha256sum -c
    tar -xzf "${archive[0]}" --strip-components=1 package/dist
    bash "$work/fixture"
    (
        cd "$FIXTURE_ROOT/site"
        find . -type f -print0 | sort -z | xargs -0 sha256sum >../inputs
        bun "$root/dist/cli/index.js" compile server.ts --outdir build --outfile ../jit --jit
    )
    mv "$FIXTURE_ROOT" "$work/$version"
    if [[ $version == before ]];then mv dist "$work/before/dist";fi
done
python3 -B "$bench/runtime-entry.py" "$work" >"$work/runtime-entry.json"
AOT_TEST_OUTPUT="$work/smoke" AOT_TEST_CLI="$root/dist/cli/index.js" bash scripts/testMixedAot.sh
export FIXTURE_ROOT="$work/start"
bash "$work/fixture"
python3 -B "$bench/runtime-start.py" "$FIXTURE_ROOT/site"
bash "$bench/runtime-pages.sh"
