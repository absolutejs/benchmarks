"""Measure executable and extracted sizes, checking each dependency against its source."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import sys
import tempfile
from run import digest, measure


def tree(root):
    return {p.relative_to(root).as_posix(): p for p in root.rglob("*") if p.is_file()}


DEBUG_STUB = "a99845a83c762fb3f9b4b8b3d6b35afb636397830ca0a6be4d8e162750f5f290"
DEBUG_FILES = {"debug/" + name for name in (
    "LICENSE", "README.md", "package.json", "src/browser.js", "src/common.js",
    "src/index.js", "src/node.js")}


def inventory(root, build, *, baseline=False, crm_baseline=False):
    files = tree(root)
    expected = tree(build/"node_modules")
    deps = {name.removeprefix("node_modules/"): p for name, p in files.items()
            if name.startswith("node_modules/")}
    if not expected or expected.keys() != deps.keys():
        raise ValueError("runtime dependency path mismatch")
    fingerprint = hashlib.sha256()
    source = hashlib.sha256()
    mismatches = []
    for name in sorted(expected):
        actual = digest(deps[name])
        original = digest(expected[name])
        source.update(name.encode() + b"\0" + bytes.fromhex(original))
        if actual != original:
            legacy = crm_baseline and name in {
                "react-dom/cjs/react-dom-server-legacy.browser.development.js",
                "react-dom/cjs/react-dom-server-legacy.browser.production.js",
            } and actual == hashlib.sha256(b"[object Object]").hexdigest()
            if not (baseline and ((name in DEBUG_FILES and actual == DEBUG_STUB) or legacy)):
                raise ValueError(f"dependency bytes differ: {name}")
            mismatches.append(dict(path=name, expected_bytes=expected[name].stat().st_size,
                                   actual_bytes=deps[name].stat().st_size, sha256=actual))
        fingerprint.update(name.encode() + b"\0" + bytes.fromhex(actual))
    counts = Counter()
    sizes = Counter()
    for name, p in files.items():
        category = ("packages" if name.startswith("node_modules/") else
                    "client_graph" if name.startswith("_absolute/assets/") else
                    "server" if name == "server.js" else "other")
        counts[category] += 1
        sizes[category] += p.stat().st_size
    return dict(files=counts, bytes=sizes, dependencies_sha256=fingerprint.hexdigest(),
                source_sha256=source.hexdigest(), mismatches=mismatches)


def main():
    root = Path(sys.argv[1]).resolve()
    versions = ("current", "packed")
    if digest(root/"current/inputs") != digest(root/"packed/inputs"):
        raise ValueError("fixture inputs differ")
    bun = Path(shutil.which("bun")).resolve()
    hashes = {v: digest(root/v/"jit") for v in versions}
    sizes = {v: (root/v/"jit").stat().st_size for v in versions}
    costs = {}
    for v in versions:
        seconds, rss = (root/v/"jit.time").read_text().split()
        costs[v] = dict(seconds=float(seconds), max_rss_kib=int(rss))
    samples = []
    inventory_by_version = {}
    for iteration in range(6):
        for v in versions if iteration % 2 == 0 else versions[::-1]:
            with tempfile.TemporaryDirectory() as cwd:
                for cache in ("fresh", "restart"):
                    row = measure("mixed", "jit", [root/v/"jit"], cwd)
                    marker, = Path(cwd).glob("absolutejs-compiled-runtime-*/.ready")
                    samples.append(dict(row, iteration=iteration, version=v, cache=cache))
                if iteration == 5:
                    inventory_by_version[v] = inventory(marker.parent, root/v/"jit-build", baseline=v == "current")
    if inventory_by_version["current"]["source_sha256"] != inventory_by_version["packed"]["source_sha256"]:
        raise ValueError("dependency trees differ between builds")
    print(json.dumps(dict(workload="mixed", kernel=platform.release(),
                          cpus=sorted(os.sched_getaffinity(0)), runtime=digest(bun),
                          sha256=hashes, bytes=sizes, builds=costs, inventory=inventory_by_version,
                          samples=samples), indent=2))


if __name__ == "__main__":
    main()
