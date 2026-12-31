"""Profile Linux JIT restarts without instrumenting the executable."""
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
from pathlib import Path
from statistics import median
import sys
import tempfile
import threading
import time

from crm_init import profile
from crm_load import fields, memory
from first_burst import WORK, launch, request
from signed_maps import BUILDS, VARIANTS, builds, paired

PAIRS = BUILDS * 8


def snapshot(pid):
    s = fields(Path(f"/proc/{pid}/status"))
    return dict(rss=s["VmRSS"], anon=s["RssAnon"], file=s["RssFile"],
                shared=s["RssShmem"], hwm=s["VmHWM"])


def wave(folder, tmp, paths, *, logs=None, heap_gc=None):
    result = {}
    with launch(folder, "jit", result, logs, runtime_tmp=tmp, heap_gc=heap_gc) as (pid, port), ThreadPoolExecutor(len(paths)) as pool:
        clients = [http.client.HTTPConnection("127.0.0.1", port, timeout=20) for _ in paths]
        try:
            for client in clients:
                client.connect()
            result["ready"] = memory(pid)
            barrier = threading.Barrier(len(paths))
            tasks = [pool.submit(request, c, p, barrier) for c,p in zip(clients, paths)]
            samples = []
            while True:
                samples.append(snapshot(pid))
                if all(t.done() for t in tasks):
                    break
                time.sleep(.002)
            starts, ends = zip(*(task.result() for task in tasks))
            if max(starts) >= min(ends):
                raise ValueError("requests did not overlap")
            result.update(samples=len(samples), client_ns=max(ends)-min(starts),
                          high=max(samples, key=lambda r: r["rss"]), end=memory(pid))
        finally:
            for client in clients:
                client.close()
        time.sleep(.65 if heap_gc else .5)
        result["idle"] = memory(pid)
    return result


def marker(tmp):
    ready, = Path(tmp).glob("absolutejs-compiled-runtime-*/.ready")
    s = ready.stat()
    return s.st_ino, s.st_mtime_ns


def run(root):
    artifacts = list(builds(root))
    rows, controls = [], []
    paths = WORK["mixed"]
    for build in range(BUILDS):
        with tempfile.TemporaryDirectory() as work:
            stamps = {}
            for variant in VARIANTS:
                tmp = Path(work)/variant
                tmp.mkdir()
                profile(root/str(build)/variant, "jit", paths, str(tmp), True, instrumented=False)
                stamps[variant] = marker(tmp)
            for offset in range(len(paths)):
                pair = build*len(paths)+offset
                order = VARIANTS[::-1] if (offset+build)%2 else VARIANTS
                for variant in order:
                    tmp = Path(work)/variant
                    result = wave(root/str(build)/variant, str(tmp), paths[offset:]+paths[:offset])
                    if marker(tmp) != stamps[variant]:
                        raise ValueError("runtime replaced")
                    rows.append(dict(pair=pair, variant=variant, **result))
            # Replay without polling or the post-request idle period.
            for offset in range(4):
                order = VARIANTS[::-1] if (offset+build)%2 else VARIANTS
                for variant in order:
                    tmp = Path(work)/variant
                    result = profile(root/str(build)/variant, "jit", paths[offset:]+paths[:offset],
                                     str(tmp), False, instrumented=False)
                    if marker(tmp) != stamps[variant]:
                        raise ValueError("runtime replaced")
                    controls.append(dict(pair=4*build+offset, variant=variant, **result))
        print("finished build pair", build, file=sys.stderr, flush=True)
    return dict(builds=artifacts, rows=rows, controls=controls)


def report(data):
    rows = data["rows"]
    for stage in ("ready", "high", "end", "idle"):
        for field in rows[0][stage]:
            flat = [dict(pair=r["pair"], variant=r["variant"], value=r[stage][field]) for r in rows]
            print(stage, field, *(round(x, 2) for x in paired(flat, PAIRS, "value", 1024)))
    print("wait4", paired(rows, PAIRS, "peak_kib", 1024))
    print("wave ms", paired(rows, PAIRS, "client_ns", 1e6))
    print("control peak", paired(data["controls"], BUILDS*4, "peak_kib", 1024))
    print("median samples", median(r["samples"] for r in rows))


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    if path.is_dir():
        print(json.dumps(run(path), indent=2))
    else:
        report(json.loads(path.read_text()))
