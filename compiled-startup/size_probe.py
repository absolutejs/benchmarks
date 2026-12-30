"""Verify local pairs and report sizes. Do not include paths or compiler output."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def measure(root, runtime):
    manifest = json.loads((root/"site.aot.json").read_text())
    if manifest["runtime"]["sha256"] != digest(runtime):
        raise ValueError("runtime mismatch")
    sizes = {"server": (root/"tree/dist/server.js").stat().st_size}
    for key, name in (("standalone", "site"), ("shared", "site.aot")):
        record = manifest[key]
        path = root/name
        if record["file"] != name or record["sha256"] != digest(path):
            raise ValueError(f"{key} mismatch")
        sizes[key] = path.stat().st_size
    return sizes


def summarize(log):
    lines = log.splitlines()
    blocked = Counter(line.split(":", 2)[1].strip().removeprefix("blocked by ")
                      for line in lines if line.startswith("trim: blocked by "))
    counts = {key: sum(line.startswith(f"trim: {key} ") for line in lines)
              for key in ("kept", "removed")}
    if not all(counts.values()):
        raise ValueError("missing trim explanation")
    return {**counts, "blocked": dict(sorted(blocked.items()))}


if __name__ == "__main__":
    patched, stock = map(Path, sys.argv[1:])
    runs = {name: measure(Path(name), runtime) for name, runtime in (
        ("crm-aot", patched), ("unshaken", patched), ("stock", stock), ("trim", stock))}
    print(json.dumps({"bytes": runs, "report_lines": summarize(Path("trim.log").read_text())}, indent=2))
