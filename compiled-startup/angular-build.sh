#!/usr/bin/env bash
# Use a disposable, self-linked framework checkout without dist.
set -euo pipefail
root=$PWD
bench=$(dirname "$(realpath "$0")")
work=$(realpath "${1:?scratch directory}")
receipts=$(realpath "${2:?verified local receipts}")
before=("$receipts/26dc1059362dd4fa580209221547593a10c9a659/"*.tgz)
after=("$receipts/452ed0e6dced2c23134f3ed115f133b1c843d6c3/"*.tgz)
[[ $(git rev-parse HEAD) == 452ed0e6dced2c23134f3ed115f133b1c843d6c3 ]]
[[ $(realpath node_modules/@absolutejs/absolute) == "$root" ]]
echo "e87e2211f1130d50f96148815aea6c359669be790039366c68ce68b91190dd21  ${before[0]}" | sha256sum -c
echo "55ef5fa91178272df90f87554eef6a9579095ee3bb682c1aee248a0276bd85ee  ${after[0]}" | sha256sum -c
export FIXTURE_ROOT="$work/fixed" ABSOLUTE_BUILD_WORKERS=2 TELEMETRY_OFF=1
grep -qx 'for mode in jit aot; do' scripts/testMixedAot.sh
sed -e '/^for mode in jit aot; do/,$d' -e 's|^work=$(mktemp -d)$|work=$FIXTURE_ROOT|' -e '/^trap cleanup EXIT/d' scripts/testMixedAot.sh >"$work/fixture"
sample() {
    local name=$1 archive=$2
    test ! -e dist
    test ! -e "$work/$name"
    test ! -e "$FIXTURE_ROOT"
    tar -xzf "$archive" --strip-components=1 package/dist
    if [[ $name != before* && $name != after* ]];then
        python3 -B "$bench/angular_probe.py" "$name"
    fi
    bash "$work/fixture"
    (
        cd "$FIXTURE_ROOT/site"
        find . -type f -print0 | sort -z | xargs -0 sha256sum >../inputs
        export ABSOLUTE_BUILD_TRACE=1
        /usr/bin/time -f '%e %M' -o ../cost bun "$root/dist/cli/index.js" compile server.ts --outdir build --outfile ../jit --jit
    )
    mv dist "$FIXTURE_ROOT/dist"
    mv "$FIXTURE_ROOT" "$work/$name"
    cat "$work/$name/cost"
}
if [[ ${3:-all} == all ]]; then
    for name in base1 gc1 serial1 gcserial1 doublegc1 gc2 base2 doublegc2;do
        sample "$name" "${before[0]}"
    done
fi
for name in before1 after1 after2 before2 before3 after3;do
    if [[ $name == before* ]];then sample "$name" "${before[0]}";else sample "$name" "${after[0]}";fi
done
tar -xzf "${after[0]}" --strip-components=1 package/dist
AOT_TEST_OUTPUT="$work/smoke" AOT_TEST_CLI="$root/dist/cli/index.js" bash scripts/testMixedAot.sh
