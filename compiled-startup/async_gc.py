"""Linux private-map CRM traffic after a single post-import GC request."""
from concurrent.futures import ThreadPoolExecutor
import http.client
import itertools
import json
import math
from pathlib import Path
from statistics import median
import sys
import tempfile
import threading
import time

from first_burst import WORK, launch, measure, request
from restart_rss import marker
from signed_maps import builds

MODES = ("auto", "async", "sync")
ORDERS = tuple(itertools.permutations(MODES))
SECONDS = 4
BUILD_COUNT = 2


def stream(client, paths, barrier):
    samples = []
    barrier.wait(timeout=15)
    deadline = time.perf_counter_ns() + SECONDS * 10**9
    while time.perf_counter_ns() < deadline:
        for path in paths:
            samples.append(request(client, path, None))
    return samples


def summarize(samples):
    elapsed = max(b for _,b in samples)-min(a for a,_ in samples)
    times = sorted(b-a for a,b in samples)
    return dict(requests=len(times), elapsed_ns=elapsed, rps=len(times)*1e9/elapsed,
                p50_ns=median(times), p95_ns=times[math.ceil(.95*len(times))-1],
                p99_ns=times[math.ceil(.99*len(times))-1])


def sample(folder, tmp, mode, paths):
    row = {}
    width = len(paths)
    with launch(folder, "jit", row, runtime_tmp=tmp, heap_gc=mode) as (pid,port), ThreadPoolExecutor(width) as pool:
        clients = [http.client.HTTPConnection("127.0.0.1",port,timeout=20) for _ in paths]
        try:
            for client in clients:
                client.connect()
            barrier = threading.Barrier(width)
            tasks = [pool.submit(request,c,p,barrier) for c,p in zip(clients,paths)]
            starts, ends = zip(*(task.result() for task in tasks))
            if max(starts) >= min(ends):
                raise ValueError("first wave did not overlap")
            high, rss, _, _ = measure(pid)
            row.update(first_ns=max(ends)-min(starts), first_peak_kib=high, first_rss_kib=rss)
            tasks = [pool.submit(stream,c,paths[i:]+paths[:i],barrier) for i,c in enumerate(clients)]
            samples = [s for t in tasks for s in t.result()]
            row["end_rss_kib"] = measure(pid)[1]
            row.update(summarize(samples))
        finally:
            for client in clients:
                client.close()
    return row


def run(root):
    data = dict(builds=list(builds(root,BUILD_COUNT,("private",))),rows=[])
    paths = WORK["mixed"]
    for i,order in enumerate(ORDERS):
        folder = root/str(0 if i in (0,3,4) else 1)/"private"
        for mode in order:
            with tempfile.TemporaryDirectory() as tmp:
                for cold in (True,False):
                    row = sample(folder,tmp,mode,paths[i:]+paths[:i])
                    if cold:
                        stamp = marker(tmp)
                    elif marker(tmp) != stamp:
                        raise ValueError("unexpected extraction")
                    data["rows"].append(dict(pair=i, mode=mode, cold=cold, **row))
        print("finished",i+1,file=sys.stderr,flush=True)
    return data


def report(data):
    print("responses",sum(r["requests"]+len(WORK["mixed"]) for r in data["rows"]))
    for cold in (True,False):
        print("fresh" if cold else "restart", "auto async sync / async-auto sync-auto / lower counts")
        groups = [{r["pair"]:r for r in data["rows"] if r["mode"]==m and r["cold"]==cold} for m in MODES]
        for f in ("first_peak_kib","first_rss_kib","peak_kib","end_rss_kib","first_ns","rps","p50_ns","p95_ns","p99_ns"):
            scale = 1024 if f.endswith("kib") else 1e6 if f.endswith("ns") else 1
            med = [median(r[f] for r in g.values())/scale for g in groups]
            ds = [[(g[i][f]-a[f])/scale for i,a in groups[0].items()] for g in groups[1:]]
            print(f, *(round(v,3) for v in med+[median(d) for d in ds]),
                  *(sum(v<0 for v in d) for d in ds))


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    if path.is_dir():
        print(json.dumps(run(path),indent=2))
    else:
        report(json.loads(path.read_text()))
