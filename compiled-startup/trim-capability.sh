#!/usr/bin/env bash
# Run in a new private scratch directory with a trusted compiler.
set -euo pipefail
compiler=$(realpath "${1:?path to bun}")
mkdir capability
cd capability
printf '%s\n' 'console.log(42)' > tiny.js
"$compiler" --revision
for mode in default trim; do
    options=()
    if [[ $mode == trim ]]; then options=(--trim --explain=trim); fi
    "$compiler" build --compile --aot "${options[@]}" tiny.js --outfile "$mode" >"$mode.log" 2>&1 || {
        tail -5 "$mode.log" >&2
        exit 1
    }
    test "$(./"$mode")" = 42
    stat -c '%n %s' "$mode"
done
grep -q 'trim: removed' trim.log
test "$(stat -c %s trim)" -lt "$(stat -c %s default)"
