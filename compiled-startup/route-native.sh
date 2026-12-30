#!/usr/bin/env bash
# Use the isolated checkout matching the pinned archive. The test resolves helpers relative to its file.
set -euo pipefail
case ${2:-default} in default|trim|worker|jit) ;; *) echo 'Unknown native test mode' >&2; exit 2;; esac
archive=$(realpath "$1")
case $(git rev-parse HEAD) in
    0372f51fc5e7341842529b0e368dbf5d47989072) hash=f95edc7052bed5dace744fe7ab888c8ca6627eae2d623b170ead33aa02f28d07 ;;
    c17bfed5eaef49070814bb38a4a1a9d07a81aba8) hash=70e1fa409baa420fa640aed5122ce730d08458cd4c7beae26c8a6cebd2286847 ;;
    c91096a8e5c5076974b3251e3cb76b598b8454f8) hash=7a4af891cf3715dd8c5cffc6afd5f8f1158c237aaa8fe99391c3242739df21a0 ;;
    a7ebe6d8db4d77898900827e2602c343a752d202) hash=344f2dd4e7c039eb0e99a92e7442dff4fe1bdb4710c64930933e7a76b1f33e53 ;;
    bf9113736349ef38d3399abb9e0f4a4a35567b40) hash=0208f7492a41f2e57b15bed3749ae5cd7d2b24d6a2bcdeb319a3ecde6cb25e2e ;;
    *) echo 'Unexpected AbsoluteJS revision' >&2; exit 1 ;;
esac
echo "$hash  $archive" | sha256sum -c
fixture=$(mktemp tests/integration/route-native-XXXXXXXX.test.ts)
trap 'rm -f -- "$fixture"' EXIT
sed -e '/^export default defineConfig({$/a\    compile: { elysiaAot: true },' \
    -e "s/elysia: packageJson.peerDependencies.elysia/elysia: '2.0.0-rc.13'/" \
    -e '/const outputs = await Promise.all/i\            if (aot) expect(await readFile(join(appRoot,"dist","server.js"),"utf8")).toContain("Compiled.register(");' \
    tests/integration/compile-published.test.ts >"$fixture"
grep -q 'elysiaAot: true' "$fixture"
grep -q 'Compiled.register(' "$fixture"
if [[ -n ${2:-} ]]; then
    export TRIM_PRELOAD="$(dirname "$(realpath "$0")")/trim-native.js"
    export TRIM_CASE="$2"
    python3 - "$fixture" "$2" <<'PYTHON'
from pathlib import Path
import sys

path, mode = Path(sys.argv[1]), sys.argv[2]
src = path.read_text()


def replace_once(old, new):
    global src
    if src.count(old) != 1:
        raise ValueError("native fixture has changed: "+old)
    src = src.replace(old, new)


cmd = "['bun', 'run', 'compile', ...(aot ? ['--aot'] : [])]"
if mode == "jit":
    replace_once(cmd, "['bun', 'run', 'compile', '--jit']")
elif mode in ("worker", "trim"):
    replace_once(cmd, '''['bun', '--preload', process.env.TRIM_PRELOAD!,
                    'node_modules/@absolutejs/absolute/dist/cli/index.js',
                    'compile', 'server.ts', '--config', 'absolute.config.ts', '--aot']''')
    replace_once('const outputs = await Promise.all(', '''
            const removed = Number(await readFile(join(appRoot,'trim-confirmed'),'utf8'));
            expect(removed).toBeGreaterThan(0);
            console.log('Confirmed trim removals', removed);
            const outputs = await Promise.all(''')

# Complete shared verification even if a standalone control fails.
replace_once("['compiled-server', 'compiled-server.aot']", "['compiled-server.aot', 'compiled-server']")
loop = "for (const { command, runRoot } of outputs) {"
replace_once(loop, loop+'''
                console.log("native launch", command.length === 1 ? "standalone" : "shared");''')
before, after = src.split(loop)
after = after.replace('await stopProcess(proc);', '''await stopProcess(proc);
                    if ((await new Response(proc.stderr).text()).includes("BUN_BE_BUN is set"))
                        console.error("worker CLI removed");''', 1)
path.write_text(before+loop+after)
PYTHON
fi
if [[ -n ${NATIVE_AUDIT_DIR:-} ]]; then
    python3 -B "$(dirname "$0")/native_instrument.py" "$fixture"
fi
export ABSOLUTE_TEST_PUBLISHED_BETA=1 ABSOLUTE_TEST_PACKAGE_SPEC="$archive"
export ABSOLUTE_TEST_OMIT_OPTIONAL=1 ABSOLUTE_TEST_AOT=1
if [[ ${2:-} == jit ]]; then export ABSOLUTE_TEST_AOT=0; fi
export CARGO_BUILD_JOBS=2 TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
bun test "./$fixture"
