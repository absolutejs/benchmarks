"""Compare static startup phases of instrumented Linux JIT builds."""
import json
import os
from pathlib import Path
import platform
import re
import sys
import tempfile
import run


def static_phases(log, mode):
    marks = {k: float(v) for k, v in re.findall(r"ABS_PHASE (\w+) ([\d.]+)", log)}
    return dict(mount=marks["mounted"] - marks["mount"],
                compression_scan=marks["done"] - marks["compress"])


def main():
    workload = sys.argv[1]
    binaries = [Path(name).resolve() for name in sys.argv[2:]]
    if not binaries or workload not in run.ROUTES:
        raise ValueError("expected workload and one or more binary paths")
    samples = []
    hashes = {p.parent.name: run.digest(p) for p in binaries}
    if len(hashes) != len(binaries):
        raise ValueError("use separate, distinctly named directories for variants")
    for i in range(4):
        for binary in binaries:
            with tempfile.TemporaryDirectory() as cwd:
                for cache in ("fresh", "restart"):
                    row = run.measure(workload, binary.parent.name, [binary], cwd, static_phases)
                    if not list(Path(cwd).glob("absolutejs-compiled-runtime-*/.ready")):
                        raise ValueError("missing extraction marker")
                    samples.append(dict(row, cache=cache, iteration=i))
        binaries.reverse()
    print(json.dumps(dict(workload=workload, kernel=platform.release(),
                          cpus=sorted(os.sched_getaffinity(0)), sha256=hashes, samples=samples), indent=2))


if __name__ == "__main__":
    main()
