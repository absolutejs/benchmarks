#!/usr/bin/env bash
# From a disposable, self-linked AbsoluteJS 0372f51f checkout with signed dist.
set -euo pipefail
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
export AOT_TEST_CLI=$PWD/dist/cli/index.js
test -f "$AOT_TEST_CLI"
bun -e 'if (require("./node_modules/elysia/package.json").version !== "2.0.0-rc.13") throw Error("expected Elysia rc.13")'
case "$1" in
    mixed)
        sed '/^\s*compile: {$/a\        elysiaAot: true,
        /docker stop -t 1 "\$cid" >\/dev\/null$/i\        docker logs "$cid" 2>\&1 | tee "$work/server.log"\n        if grep -Fq "[elysia-aot]" "$work/server.log"; then exit 1; fi' scripts/testMixedAot.sh | bash ;;
    react|vue|svelte|angular)
        sed '/^    (cd "\$project" /i\    sed -i "/export default defineConfig({/a\\\\    compile: { elysiaAot: true }," "$project/absolute.config.ts"\n    grep -q "elysiaAot: true" "$project/absolute.config.ts"
        s|"$root/src/cli/index.ts"|"$AOT_TEST_CLI"|
        /^    for suffix in/i\    grep -Fq "Compiled.register(" "$project/build/server.js"
        ' scripts/testAotFrameworks.sh | bash -s -- "$1" ;;
    *) exit 2 ;;
esac
