set -eu
cd "${1:?build directory}"
d=$(mktemp -d)
trap 'rm -rf -- "$d"' EXIT
cp mixed/aot.aot{,.json} "$d"
pin=$(sha256sum "$d/aot.aot.json"|cut -d' ' -f1)
runtime=$(command -v bun)
reject() {
 local status=0
 timeout 6 bun app/buffered/cli/index.js run-aot --runtime "$1" --manifest "$d/aot.aot.json" --sha256 "$2" >"$d/rejection" 2>&1 || status=$?
 test "$status" = 1 && grep -F "$3" "$d/rejection" || exit 1
}
reject "$runtime" "$(printf %064d 0)" 'manifest SHA-256 mismatch'
reject /bin/false "$pin" 'runtime SHA-256 mismatch'
printf x >>"$d/aot.aot"
reject "$runtime" "$pin" 'program SHA-256 mismatch'
