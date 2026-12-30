#!/usr/bin/env bash
# Rebuild from empty fixture directories, without a preceding AOT pass.
set -euo pipefail
root=$PWD
output=$(realpath "${1:?work directory from jit-build.sh}")
receipts=$(realpath "${2:?verified local-receipts directory}")
export FIXTURE_ROOT="$output/fixed" TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
test ! -e "$FIXTURE_ROOT"
mkdir "$output/costs"
mv dist "$output/costs/saved"
restore() {
    if [[ -d dist ]]; then mv dist "$output/costs/partial"; fi
    mv "$output/costs/saved" dist
}
trap restore EXIT
n=0
for version in current packed packed current;do
    n=$((n+1))
    case "$version" in
        current) commit=5725b6f8571eedd91f4adad4bbd65be7d1ad2a65; hash=bf7306be544844dcb1c39bc20162a5bbc549ecb709064d45754855cf24ebb55f ;;
        packed) commit=7ec75915c5a45b06cc54c9522f590040e4bd5ca6; hash=26f01cf91c439f45de764921aee1dbc25aa06bf1f9fa0fa55c7cdbe0af1bf0c3 ;;
    esac
    archive=("$receipts/$commit/"*.tgz)
    echo "$hash  ${archive[0]}" | sha256sum -c
    tar xzf "${archive[0]}" --strip-components=1 package/dist
    bash "$output/fixture.sh"
    (
        cd "$FIXTURE_ROOT/site"
        find . -type f -print0 | sort -z | xargs -0 sha256sum >../inputs
        cmp ../inputs "$output/current/inputs"
        /usr/bin/time -f '%e %M' -o ../jit.time bun "$root/dist/cli/index.js" compile server.ts --outdir build --outfile ../jit --jit
        printf '%s %s %s %s\n' "$n" "$version" "$(cat ../jit.time)" "$(stat -c %s ../jit)" >>"$output/costs/builds.txt"
    )
    mv dist "$FIXTURE_ROOT/dist"
    mv "$FIXTURE_ROOT" "$output/costs/$n"
done
