#!/usr/bin/env bash
# Use an isolated 0372f51f checkout. The test resolves helpers relative to its file.
set -euo pipefail
archive=$(realpath "$1")
echo "f95edc7052bed5dace744fe7ab888c8ca6627eae2d623b170ead33aa02f28d07  $archive" | sha256sum -c
fixture=$(mktemp tests/integration/route-native-XXXXXXXX.test.ts)
trap 'rm -f -- "$fixture"' EXIT
sed -e '/^export default defineConfig({$/a\    compile: { elysiaAot: true },' \
    -e "s/elysia: packageJson.peerDependencies.elysia/elysia: '2.0.0-rc.13'/" \
    -e '/const outputs = await Promise.all/i\            expect(await readFile(join(appRoot,"dist","server.js"),"utf8")).toContain("Compiled.register(");' \
    tests/integration/compile-published.test.ts >"$fixture"
grep -q 'elysiaAot: true' "$fixture"
grep -q 'Compiled.register(' "$fixture"
export ABSOLUTE_TEST_PUBLISHED_BETA=1 ABSOLUTE_TEST_PACKAGE_SPEC="$archive"
export ABSOLUTE_TEST_OMIT_OPTIONAL=1 ABSOLUTE_TEST_AOT=1
export CARGO_BUILD_JOBS=2 TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
bun test "./$fixture"
