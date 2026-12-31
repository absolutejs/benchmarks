"""Measure uninstrumented production JIT outputs and signed diagnostics on Linux."""
import json
from pathlib import Path
from statistics import median
import sys
import tempfile

from crm_init import profile
from first_burst import WORK
from private_maps import VARIANTS
from run import digest

BUILDS = 4
ROUNDS = 2 * BUILDS


def builds(root, count=BUILDS, variants=VARIANTS):
    for i in range(count):
        for variant in variants:
            folder = root/str(i)/variant
            binary = folder/"jit/site"
            seconds, peak = (folder/"time").read_text().split()
            sha = digest(binary)
            extra = 0
            if variant == "private":
                maps = folder/"maps"
                receipt = json.loads((maps/"receipt.json").read_text())
                if (receipt["binary"] != sha or receipt["count"] != 6491
                        or receipt["archive"] != digest(maps/"dependency-maps.tar.gz")):
                    raise ValueError("unexpected private artifact")
                extra = sum(p.stat().st_size for p in maps.iterdir())
            yield dict(pair=i, variant=variant, seconds=float(seconds), peak_kib=int(peak),
                       sha256=sha, binary=binary.stat().st_size, diagnostics=extra)


def run(root):
    artifacts = list(builds(root))
    rows = []
    paths = WORK["mixed"]
    for i in range(ROUNDS):
        build = i % BUILDS
        reverse = (i + i//BUILDS) % 2
        for variant in VARIANTS[::-1] if reverse else VARIANTS:
            with tempfile.TemporaryDirectory() as tmp:
                for cold in (True, False):
                    result = profile(root/str(build)/variant, "jit", paths[i:]+paths[:i],
                                     tmp, cold, instrumented=False)
                    marker, = Path(tmp).glob("absolutejs-compiled-runtime-*/.ready")
                    stamp = marker.stat()
                    identity = stamp.st_ino, stamp.st_mtime_ns
                    if cold:
                        first = identity
                    elif first != identity:
                        raise ValueError("runtime replaced on restart")
                    rows.append(dict(pair=i, build=build, variant=variant, cold=cold, **result))
        print("round", i+1, file=sys.stderr, flush=True)
    return dict(builds=artifacts, rows=rows)


def paired(rows, n, field, scale=1):
    values = {(r["pair"], r["variant"]): r[field]/scale for r in rows}
    if len(rows) != 2*n or set(values) != {(i,v) for i in range(n) for v in VARIANTS}:
        raise ValueError("incomplete or duplicate pairs")
    full, private = [[values[i,v] for i in range(n)] for v in VARIANTS]
    changes = [p-f for f,p in zip(full, private)]
    return median(full), median(private), median(changes), sum(d < 0 for d in changes)


def report(data):
    for field, scale in (("seconds", 1), ("peak_kib", 1024), ("binary", 2**20),
                         ("diagnostics", 2**20)):
        print("build", field, paired(data["builds"], BUILDS, field, scale))
    for cold in (True, False):
        rows = [r for r in data["rows"] if r["cold"] is cold]
        for field, scale in (("client_ns", 1e6), ("peak_kib", 1024)):
            print("fresh" if cold else "restart", field, paired(rows, ROUNDS, field, scale))


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    if path.is_dir():
        print(json.dumps(run(path), indent=2))
    else:
        report(json.loads(path.read_text()))
