#!/usr/bin/env bash
# Start in a disposable checkout of the signed compiler revision.
set -euo pipefail
bench=$(dirname "$(realpath "$0")")
archive=$(realpath "${1:?signed package}")
out=$(realpath -m "${2:?new private log directory}")
test "$(git rev-parse HEAD)" = 0372f51fc5e7341842529b0e368dbf5d47989072
test "$(bun --version)" = 1.5.0+absolute.1
echo "f95edc7052bed5dace744fe7ab888c8ca6627eae2d623b170ead33aa02f28d07  $archive" | sha256sum -c
test "$(realpath node_modules/@absolutejs/absolute)" = "$PWD"
python3 - "$archive" <<'PYTHON'
from pathlib import Path
import sys
import tarfile

root = Path("dist")
expected = set()
with tarfile.open(sys.argv[1]) as package:
    for member in package:
        if member.isfile() and member.name.startswith("package/dist/"):
            path = root/member.name.removeprefix("package/dist/")
            if path.read_bytes() != package.extractfile(member).read():
                raise ValueError(f"package mismatch: {path}")
            expected.add(path)
if not expected or expected != {p for p in root.rglob("*") if p.is_file()}:
    raise ValueError("unexpected distribution contents")
PYTHON
mkdir -m 700 "$out"
for name in react vue svelte angular mixed markup native; do
    case "$name" in
        native) cmd=(bash "$bench/route-native.sh" "$archive") ;;
        markup) cmd=(bash "$bench/route-markup.sh") ;;
        *) cmd=(bash "$bench/route-fixtures.sh" "$name") ;;
    esac
    echo "Checking $name"
    status=0
    timeout -k 10 640 "${cmd[@]}" >"$out/$name.log" 2>&1 || status=$?
    echo "$name $status" >>"$out/statuses"
done
python3 -B "$bench/route_matrix.py" "$out"
