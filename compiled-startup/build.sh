#!/usr/bin/env bash
# Run with patched Bun 1.5 on PATH. No edits to the input repositories.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$(realpath -m "${1:?provide a new work directory}")
framework=$(realpath "${2:?AbsoluteJS git checkout}")
examples=$(realpath "${3:?examples git checkout}")
archive=$(realpath "${4:?verified framework tarball}")
install_bun=$(realpath "${5:?Bun 1.4.4 executable}")
case ${6:-baseline} in
    baseline)
        revision=393efd1d1d281cab775a6faa883d5027cba0b884
        checksum=04d5be8989a5d270447d4e6ba220ec350a8dca4241e8ff7a970795ee7c98ff41 ;;
    followup)
        revision=a76df54d27a64f06efdc1badfd66a6ca8d815a77
        checksum=d2ff59fd55bddf0e410b9bee450d690c8dc2af3c55d12d0d5ef26a3fc71d0d80 ;;
    *) echo 'Expected baseline or followup' >&2; exit 2 ;;
esac
echo "$checksum  $archive" | sha256sum --check
mkdir "$work"
cd "$work"
mkdir app crm-output
git -C "$framework" archive "$revision" | tar -x -C app
git -C "$examples" archive 4353fe87d47b9cdd4238fa39890e53d3790b1756 crm | tar -x
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
(
    cd app
    "$install_bun" install --frozen-lockfile --ignore-scripts
    tar -xzf "$archive" --strip-components=1 package/dist
    AOT_TEST_CLI="$PWD/dist/cli/index.js" AOT_TEST_OUTPUT="$work/mixed" bash scripts/testMixedAot.sh
)
(
    cd crm
    bun add --ignore-scripts "$archive" elysia@2.0.0-rc.1
    bun node_modules/@absolutejs/absolute/dist/cli/index.js compile src/backend/server.ts --outfile ../crm-output/jit --jit
)
if [[ ${6:-baseline} == followup ]]; then
    (cd crm && bun node_modules/@absolutejs/absolute/dist/cli/index.js compile src/backend/server.ts --outfile ../crm-output/aot --aot)
    exit 0
fi
python3 -B "$here/instrument.py" app/dist app/trace
python3 -B "$here/buffered.py" app/trace app/buffered
python3 -B "$here/directories.py" app/trace app/dirs
# Reuse exactly the fixture creation block from the pinned browser test.
grep -qx 'for mode in jit aot; do' app/scripts/testMixedAot.sh
sed '/^for mode in jit aot; do/,$d' app/scripts/testMixedAot.sh >fixture.sh
echo 'bun "$CLI" compile server.ts --outdir build --outfile "$OUTFILE" --jit' >>fixture.sh
for variant in profile directory; do
    kind=trace
    if [[ $variant == directory ]]; then kind=dirs; fi
    export CLI="$work/app/$kind/cli/index.js"
    (cd app && OUTFILE="$work/mixed/$variant" bash ../fixture.sh)
    (cd crm && bun "$CLI" compile src/backend/server.ts --outfile "../crm-output/$variant" --jit)
done
