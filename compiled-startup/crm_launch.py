"""Linux, local signed builds of the in-memory six-page CRM example."""
import json
import os
from pathlib import Path
import platform
import shutil
import sys
import tempfile

from run import digest, measure
from jit_compare import inventory

VERSIONS = ("before", "after")
MODES = ("jit", "aot", "shared")


def command(folder, mode):
    if mode == "shared":
        return [Path(shutil.which("bun")).resolve(), "--aot-program-file", folder/"aot.aot"]
    return [folder/mode]


def describe(folder):
    costs = {}
    for mode in ("jit", "aot"):
        seconds, peak = (folder/f"{mode}.cost").read_text().split()
        costs[mode] = dict(seconds=float(seconds), peak_kib=int(peak))
    server = folder/"jit-tree/dist/server.js"
    text = server.read_text()
    artifacts = {}
    manifest = json.loads((folder/"aot.aot.json").read_text())
    if manifest["runtime"]["sha256"] != digest(Path(shutil.which("bun"))):
        raise ValueError("different shared runtime")
    for mode in MODES:
        file = command(folder, mode)[-1]
        checksum = digest(file)
        if mode != "jit":
            record = manifest["standalone" if mode == "aot" else "shared"]
            if (record["file"], record["sha256"]) != (file.name, checksum):
                raise ValueError("different compiled artifact")
        artifacts[mode] = dict(bytes=file.stat().st_size, sha256=checksum)
    return dict(costs=costs, server_bytes=server.stat().st_size,
                angular_aot=text.count("aot/perform-compilation"),
                artifacts=artifacts)


def main():
    root = Path(sys.argv[1]).resolve()
    if len({digest(root/v/f"{m}.inputs") for v in VERSIONS for m in ("jit", "aot")}) != 1:
        raise ValueError("different source inputs")
    builds = {v: describe(root/v) for v in VERSIONS}
    rows = []
    for i in range(4):
        for m in MODES[i%3:] + MODES[:i%3]:
            for v in VERSIONS if i % 2 == 0 else VERSIONS[::-1]:
                with tempfile.TemporaryDirectory() as work:
                    for state in (("fresh", "restart") if m == "jit" else ("fresh",)):
                        row = measure("crm", m, command(root/v, m), work)
                        rows.append(dict(row, version=v, cache=state, iteration=i))
                    if m == "jit" and i == 3:
                        marker, = Path(work).glob("absolutejs-compiled-runtime-*/.ready")
                        builds[v]["tree"] = inventory(marker.parent, root/v/"jit-tree/dist",
                                                      baseline=v == "before", crm_baseline=v == "before")
    print(json.dumps(dict(kernel=platform.release(), cpus=sorted(os.sched_getaffinity(0)),
                          bun=digest(Path(shutil.which("bun"))), builds=builds, samples=rows), indent=2))


if __name__ == "__main__":
    main()
