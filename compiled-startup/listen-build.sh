#!/usr/bin/env bash
set -euo pipefail
receipts=${1:?verified archive directory}
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
for build in before1 after1 after2 before2;do
 case "$build" in
 before*) rev=a76df54d27a64f06efdc1badfd66a6ca8d815a77; hash=d2ff59fd55bddf0e410b9bee450d690c8dc2af3c55d12d0d5ef26a3fc71d0d80 ;;
 after*) rev=f8206aee450ea104b01c6e218eb2146c59b2f00c; hash=6fed04c73ddbfd64a85ba8d577e182b9dfe58d88872b5c1f6f0a9e6fd077b3bb ;;
 esac
 archive=("$receipts/$rev/"*.tgz)
 echo "$hash  ${archive[0]}" | sha256sum -c
 echo "$build"
 cp -a template crm
 cp -a modules crm/node_modules
 mkdir crm/node_modules/@absolutejs/absolute
 tar xzf "${archive[0]}" --strip-components=1 -C crm/node_modules/@absolutejs/absolute
 (cd crm && bun node_modules/@absolutejs/absolute/dist/cli/index.js compile src/backend/server.ts --outdir dist --outfile ../site --aot) >"$build.log" 2>&1
 mv crm "$build"
 mv site site.aot site.aot.json "$build/"
done
