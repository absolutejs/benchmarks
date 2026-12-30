"""Balanced paired AOT launches with identical mixed-island application inputs."""
import itertools
import json
import os
from pathlib import Path
import platform
import shutil
import sys
import tempfile

from run import digest, measure

VERSIONS = ("baseline", "staged", "current")
MODES = ("standalone", "shared")


def orders():
    # Balance positions and both directions of every ordered pair.
    for cycle in range(2):
        for i, order in enumerate(itertools.permutations(VERSIONS)):
            modes = MODES if (cycle + i) % 2 == 0 else MODES[::-1]
            yield [(version, mode) for mode in modes for version in order]


def command(root, bun, version, mode):
    if mode == "shared":
        return [bun, "--aot-program-file", root/version/"aot.aot"]
    return [root/version/"aot"]


def main():
    root = Path(sys.argv[1]).resolve()
    bun = Path(shutil.which("bun")).resolve()
    inputs = {digest(root/v/"inputs") for v in VERSIONS}
    if len(inputs) != 1:
        raise ValueError("fixture inputs differ")
    files = [root/v/f for v in VERSIONS for f in ("aot", "aot.aot", "aot.aot.json")]
    hashes = {str(f.relative_to(root)): digest(f) for f in files}
    hashes["runtime"] = digest(bun)
    sizes = {str(f.relative_to(root)): f.stat().st_size for f in files}
    costs = {}
    for v in VERSIONS:
        seconds, rss = (root/v/"aot.time").read_text().split()
        costs[v] = dict(seconds=float(seconds), max_rss_kib=int(rss))
    samples = []
    for iteration, order in enumerate(orders()):
        for version, mode in order:
            with tempfile.TemporaryDirectory() as cwd:
                row = measure("mixed", mode, command(root, bun, version, mode), cwd)
                if not list(Path(cwd).glob("absolutejs-compiled-runtime-*/.ready")):
                    raise ValueError("missing extraction marker")
                samples.append(dict(row, iteration=iteration, version=version))
    print(json.dumps(dict(workload="mixed", kernel=platform.release(),
                          cpus=sorted(os.sched_getaffinity(0)), inputs=inputs.pop(),
                          sha256=hashes, bytes=sizes, builds=costs, samples=samples), indent=2))


if __name__ == "__main__":
    main()
