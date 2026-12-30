#!/usr/bin/env bash
# Run from the pinned framework checkout. Use an empty private output directory.
set -euo pipefail
bench=$(dirname "$(realpath "$0")")
archive=$(realpath "$1")
out=$(realpath -m "$2")
runtime=$(realpath "$(command -v bun)")
case $(git rev-parse HEAD) in
    a7ebe6d8db4d77898900827e2602c343a752d202) check=() ;;
    bf9113736349ef38d3399abb9e0f4a4a35567b40) check=(--require-replay) ;;
    *) echo 'Unexpected AbsoluteJS revision' >&2; exit 1 ;;
esac
echo "3e2f17786366c9f8e5a77288d5d269693b71be5fec49e7da24d3e4deccc65436  $runtime" | sha256sum -c
test -f "${NODE_INCLUDE:?Set NODE_INCLUDE to the Node headers directory}/node_api.h"
mkdir -m 700 "$out"
for kind in artifacts explicit; do
    export NATIVE_AUDIT_DIR="$out/$kind"
    mkdir -m 700 "$NATIVE_AUDIT_DIR"
    opts=()
    if [[ $kind == explicit ]]; then
        export NATIVE_AUDIT_STATIC=1
        opts+=(--static)
    else
        unset NATIVE_AUDIT_STATIC
        bash "$bench/route-native.sh" "$archive" jit
    fi
    bash "$bench/route-native.sh" "$archive" default
    bwrap --unshare-net --ro-bind / / --proc /proc \
        --bind "$NATIVE_AUDIT_DIR" "$NATIVE_AUDIT_DIR" --dev-bind /dev/null /dev/null \
        -- /usr/bin/python3 -B "$bench/native_audit.py" "$NATIVE_AUDIT_DIR" "$runtime" \
        "${opts[@]}" "${check[@]}" >"$out/$kind.json"
done
