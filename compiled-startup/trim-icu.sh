#!/usr/bin/env bash
# Run with the absolute path to a trusted Bun executable. No dependencies.
set -euo pipefail
ulimit -c 0
bun=$(realpath "${1:?path to bun}")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
"$bun" --revision
cat >host.js <<'JS'
console.log(new Intl.PluralRules("en").select(42));
await import(process.argv[2]);
JS
tail -1 host.js >bare.js
for mode in untrimmed bare allow trimmed; do
    rm -f late.mjs
    case $mode in
        untrimmed) opts=(host.js) ;;
        bare) opts=(--trim bare.js) ;;
        trimmed) opts=(--trim --explain=trim host.js) ;;
        allow)
            "$bun" -e 'await Bun.build({entrypoints:["host.js"],target:"bun",
              compile:{aot:true,aotAllowCodeFromDisk:true,trim:{allow:["intl"]},outfile:"example"}})'
            ;;
    esac
    if [[ $mode != allow ]]; then
        "$bun" build --compile --aot --aot-allow-code-from-disk "${opts[@]}" --outfile example >build.log 2>&1 ||
            { cat build.log; exit 1; }
    fi
    cat >late.mjs <<'JS'
try {
  console.log(new Intl.NumberFormat("en", { style: "unit", unit: "meter" }).format(42));
} catch (e) {
  console.log("caught", e.code);
}
JS
    code=0
    ./example "$PWD/late.mjs" >output 2>&1 || code=$?
    echo "$mode exit=$code"
    cat output
    if [[ $mode == trimmed ]]; then
        grep -E 'trim: (kept Intl.NumberFormat|removed units in Intl)' build.log || true
    fi
    if [[ $mode == untrimmed || $mode == allow ]]; then
        [[ $code == 0 && $(cat output) == $'other\n42 m' ]]
    else
        [[ $code == 0 ]] || exit "$code"
        grep -Fxq -e 'caught ERR_FEATURE_REMOVED' -e '42 m' output
    fi
done
