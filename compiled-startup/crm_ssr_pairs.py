"""Repeat dynamic SSR alone in adjacent pairs to reduce long-run host drift."""
import json
from pathlib import Path
from statistics import median
import sys

from crm_load import WORK, api, driver, server
from crm_stats import median_interval
from run import digest

ROUNDS = 8
SECONDS = 6
MODES = ("jit", "after1")


def order():
    for i in range(ROUNDS):
        for mode in MODES[::(-1 if i % 2 else 1)]:
            yield i, mode


def run(root):
    artifacts = {mode: digest(root/mode/"site") for mode in MODES}
    rows = []
    for i, mode in order():
        print(i, mode, file=sys.stderr, flush=True)
        with server(root, mode) as (pid, port):
            api(port)
            phase = driver(root, pid, port, WORK["ssr"][1], SECONDS)
            rows.append(dict(round=i, mode=mode, phase=phase))
    return dict(artifacts=artifacts, rows=rows)


def summarize(data):
    rows = data["rows"]
    if [(r["round"], r["mode"]) for r in rows] != list(order()):
        raise ValueError("incomplete or reordered comparison")
    for label, metric in [
        ("req/s", lambda p: p["rps"]),
        ("p95 ms", lambda p: p["all"]["p95_us"]/1000),
        ("p99 ms", lambda p: p["all"]["p99_us"]/1000),
        ("CPU us/req", lambda p: 1000*p["server_cpu_ms"]/p["all"]["count"]),
    ]:
        a, b = [[metric(r["phase"]) for r in rows if r["mode"] == mode] for mode in MODES]
        delta = [y-x for x, y in zip(a,b,strict=True)]
        yield label, median(a), median(b), median(delta), *median_interval(delta), sum(d>0 for d in delta)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        print(json.dumps(run(Path(sys.argv[1]).resolve()), indent=2))
    else:
        result = Path(__file__).parent/"results/crm-ssr-pairs.json"
        for label, *values in summarize(json.loads(result.read_text())):
            print(label, *(round(x, 3) for x in values))
