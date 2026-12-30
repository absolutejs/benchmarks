"""Check concurrent cold starts and cache reuse on the mixed Linux fixture."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from threading import Barrier
import time

from jit_compare import inventory
from run import digest, measure


def wave(command, cwd, count, expected=None):
    start = Barrier(count)
    directory = Path(cwd)

    def launch():
        start.wait(timeout=10)
        return measure("mixed", "parallel", command, cwd)

    observed = 0
    with ThreadPoolExecutor(max_workers=count) as pool:
        jobs = [pool.submit(launch) for _ in range(count)]
        while not all(job.done() for job in jobs):
            paths = list(directory.glob("absolutejs-compiled-runtime-*"))
            observed = max(observed, sum(".tmp-" in p.name for p in paths))
            for path in paths:
                if ".tmp-" in path.name:
                    continue
                marker = path/".ready"
                if not marker.is_file():
                    raise ValueError("unfinished directory visible")
                state = (path.name, marker.stat().st_ino, marker.read_bytes())
                if expected is not None and state != expected:
                    raise ValueError("published runtime replaced")
                expected = state
            time.sleep(.005)
        rows = [job.result() for job in jobs]
    root, = directory.glob("absolutejs-compiled-runtime-*")
    if expected is None or root.name != expected[0]:
        raise ValueError("no stable runtime")
    for name in ("manifest.json", "conventions.json"):
        if (root/name).exists():
            data = (root/name).read_text()
            json.loads(data)
            if ".tmp-" in data:
                raise ValueError("temporary path leaked")
    return dict(max_staging=observed, rows=rows), expected


def check(command, build=None):
    with tempfile.TemporaryDirectory() as cwd:
        cold, published = wave(command, cwd, 3)
        warm, _ = wave(command, cwd, 2, published)
        if cold["max_staging"] < 2 or warm["max_staging"]:
            raise ValueError("expected overlapping extractions and a cached restart")
        result = dict(sha256=digest(command[-1]), cold=cold, warm=warm)
        if build:
            result["inventory"] = inventory(Path(cwd)/published[0], build)
        return result


def main():
    root = Path(sys.argv[1]).resolve()
    bun = Path(shutil.which("bun")).resolve()
    docs = dict(cpus=sorted(os.sched_getaffinity(0)), bun=digest(bun), builds=[])
    for version in ("before", "after"):
        for run in ("1", "2"):
            path = root/version/run
            seconds, peak = (path/"cost").read_text().split()
            if digest(path/"inputs") != digest(root/"before/1/inputs"):
                raise ValueError("different inputs")
            docs["builds"].append(dict(version=version, seconds=float(seconds),
                                       peak_kib=int(peak), size=(path/"jit").stat().st_size))
    docs["jit"] = check([root/"after/1/jit"], root/"after/1/site/build")
    docs["standalone"] = check([root/"smoke/aot"])
    docs["shared"] = check([bun, "--aot-program-file", root/"smoke/aot.aot"])
    print(json.dumps(docs, indent=2))


if __name__ == "__main__":
    main()
