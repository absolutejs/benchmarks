#!/usr/bin/env bash
# Isolate process.execPath relaunch from framework and FFI code.
set -euo pipefail
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
echo 'console.log("server")' >site.js
echo 'console.log("child")' >child.js
for mode in jit aot trim keep; do
    MODE=$mode bun -e '
        const mode = process.env.MODE;
        const compile = {outfile:"site", aot:mode!=="jit"};
        if (mode==="trim") compile.trim=true;
        if (mode==="keep") compile.trim={allow:["run","interpreter"]};
        await Bun.build({entrypoints:["site.js"],target:"bun",compile});'
    test "$(./site)" = server
    if result=$(BUN_BE_BUN=1 ./site --no-env-file child.js 2>&1); then
        test "$result" = child
        echo "$mode child"
    else
        [[ $result == *"BUN_BE_BUN is set"* ]] || { echo "$result"; exit 1; }
        echo "$mode $result"
    fi
done
