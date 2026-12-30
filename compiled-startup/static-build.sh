#!/usr/bin/env bash
# Use only with disposable checkouts and verified archives.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$(realpath -m "${1:?new output directory}")
framework=$(realpath "${2:?framework checkout}")
examples=$(realpath "${3:?examples checkout}")
previous=$(realpath "${4:?baseline framework package}")
current=$(realpath "${5:?candidate framework package}")
install_bun=$(realpath "${6:?Bun 1.4.4 executable}")
echo "d2ff59fd55bddf0e410b9bee450d690c8dc2af3c55d12d0d5ef26a3fc71d0d80  $previous" | sha256sum -c
echo "bf7306be544844dcb1c39bc20162a5bbc549ecb709064d45754855cf24ebb55f  $current" | sha256sum -c
mkdir "$work"
cd "$work"
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
mkdir app profiles optimized
git -C "$framework" archive a76df54d27a64f06efdc1badfd66a6ca8d815a77 | tar -x -C app
git -C "$examples" archive 4353fe87d47b9cdd4238fa39890e53d3790b1756 crm | tar -x
(cd app && "$install_bun" install --frozen-lockfile --ignore-scripts && ln -sfn ../.. node_modules/@absolutejs/absolute)
(cd crm && bun add --ignore-scripts "$previous" elysia@2.0.0-rc.1)
grep -qx 'for mode in jit aot; do' app/scripts/testMixedAot.sh
sed '/^for mode in jit aot; do/,$d' app/scripts/testMixedAot.sh >fixture.sh
echo 'bun "$CLI" compile server.ts --outdir build --outfile "$OUTFILE" --jit' >>fixture.sh
export CLI="$work/app/dist/cli/index.js"
for variant in profiles optimized; do
    archive="$previous"
    if [[ $variant == optimized ]]; then archive="$current"; fi
    for package in app crm/node_modules/@absolutejs/absolute; do
        tar -xzf "$archive" --strip-components=1 -C "$package" package/dist
        python3 -B "$here/static-instrument.py" "$package/dist/index.js"
    done
    (cd app && OUTFILE="$work/$variant/mixed" bash ../fixture.sh)
    (cd crm && bun "$CLI" compile src/backend/server.ts --outfile "../$variant/crm" --jit)
done
