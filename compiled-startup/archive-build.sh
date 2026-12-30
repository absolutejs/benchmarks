#!/usr/bin/env bash
# Run from an empty directory with local signed npm archives.
set -euo pipefail
receipts=$(realpath "$1")
examples=$(realpath "$2")
before="$receipts/63bf76e59c7b7cf9df4e9676b449b55adafc1120"
after="$receipts/b291a57f3661cf9ebda860c18c9c455c9f1e37ad"
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
git -C "$examples" archive be13ab9574ec20b685b433862b3e23967d026728 crm | tar x
(cd crm && bun add --ignore-scripts "$before"/*.tgz elysia@2.0.0-rc.1)
mv crm/node_modules modules
mv modules/@absolutejs/absolute base
mv crm template
build_pair() {
    local build=$1 mode=${4:-aot}
    echo "Building $build ($mode)"
    echo "$3  $2" | sha256sum -c
    cp -a template crm
    cp -a modules crm/node_modules
    mkdir crm/node_modules/@absolutejs/absolute
    tar xzf "$2" --strip-components=1 -C crm/node_modules/@absolutejs/absolute
    (cd crm && bun node_modules/@absolutejs/absolute/dist/cli/index.js compile src/backend/server.ts --outdir dist --outfile ../site --"$mode") >"$build.log" 2>&1
    mv crm "$build"
    mv site "$build/"
    if [[ $mode == aot ]]; then mv site.aot site.aot.json "$build/"; fi
}
build_pair before1 "$before"/*.tgz 5e91455ddf446c0ba6ec3e29bdfe9f3ef6140bb25938ff60183a95edf2820ab7
build_pair after1 "$after"/*.tgz d6ab84f37aaed0d5d99ca4d23520bd04524c11e2893a0b9aaf4363bb5458196f
if [[ ${3:-} == --load ]]; then
    build_pair jit "$after"/*.tgz d6ab84f37aaed0d5d99ca4d23520bd04524c11e2893a0b9aaf4363bb5458196f jit
    build_pair after2 "$after"/*.tgz d6ab84f37aaed0d5d99ca4d23520bd04524c11e2893a0b9aaf4363bb5458196f
    build_pair before2 "$before"/*.tgz 5e91455ddf446c0ba6ec3e29bdfe9f3ef6140bb25938ff60183a95edf2820ab7
fi
