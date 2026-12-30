#!/usr/bin/env bash
# Run in a disposable self-linked framework checkout at 5725b6f8.
set -euo pipefail
root=$PWD
output=$(realpath -m "${1:?fresh output directory}")
receipts=$(realpath "${2:?path to .git/local-receipts}")
mkdir "$output"
export PATH TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
[[ $(git rev-parse HEAD) == 5725b6f8571eedd91f4adad4bbd65be7d1ad2a65 ]]
[[ $(realpath node_modules/@absolutejs/absolute) == "$root" ]]
git show 393efd1d1d281cab775a6faa883d5027cba0b884:scripts/testMixedAot.sh >"$output/original.sh"
grep -qx 'for mode in jit aot; do' "$output/original.sh"
sed -e '/^for mode in jit aot; do/,$d' -e 's|^work=$(mktemp -d)$|work=$FIXTURE_ROOT|' -e '/^trap cleanup EXIT/d' "$output/original.sh" >"$output/fixture.sh"
test ! -e dist
export FIXTURE_ROOT="$output/fixed"
for version in baseline staged current; do
    case "$version" in
        baseline) commit=393efd1d1d281cab775a6faa883d5027cba0b884; hash=04d5be8989a5d270447d4e6ba220ec350a8dca4241e8ff7a970795ee7c98ff41 ;;
        staged) commit=a76df54d27a64f06efdc1badfd66a6ca8d815a77; hash=d2ff59fd55bddf0e410b9bee450d690c8dc2af3c55d12d0d5ef26a3fc71d0d80 ;;
        current) commit=5725b6f8571eedd91f4adad4bbd65be7d1ad2a65; hash=bf7306be544844dcb1c39bc20162a5bbc549ecb709064d45754855cf24ebb55f ;;
    esac
    archive=("$receipts/$commit/"*.tgz)
    echo "$hash  ${archive[0]}" | sha256sum -c
    tar xzf "${archive[0]}" --strip-components=1 package/dist
    bash "$output/fixture.sh"
    (
        cd "$FIXTURE_ROOT/site"
        find . -type f -print0 | sort -z | xargs -0 sha256sum >../inputs
        if [[ $version != baseline ]];then cmp ../inputs "$output/baseline/inputs";fi
        for mode in aot jit;do
            if [[ $mode == jit && $version != current ]];then continue;fi
            /usr/bin/time -f '%e %M' -o "../$mode.time" bun "$root/dist/cli/index.js" compile server.ts --outdir build --outfile "../$mode" --"$mode"
            mv build "../$mode-build"
        done
    )
    mv "$FIXTURE_ROOT" "$output/$version"
    if [[ $version != current ]]; then mv dist "$output/$version/dist";fi
done
