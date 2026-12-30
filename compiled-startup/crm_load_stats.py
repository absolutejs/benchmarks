"""Summarize balanced CRM process runs. Percentiles are medians across runs."""
import json
import math
from pathlib import Path
from statistics import median

from crm_load import MODES, BUILDS, WORK, PAIRS, order
from crm_stats import median_interval


def check_sample(sample):
    if not (sample["count"] > 0 and 0 < sample["p50_us"] <= sample["p95_us"] <= sample["p99_us"]):
        raise ValueError("invalid latency sample")


def check_run(run):
    if set(run["phases"]) != set(WORK):
        raise ValueError("missing workload")
    for name, (duration, routes) in WORK.items():
        phase = run["phases"][name]
        check_sample(phase["all"])
        for sample in phase["routes"].values():
            check_sample(sample)
        count = sum(s["count"] for s in phase["routes"].values())
        if set(phase["routes"]) != set(routes) or count != phase["all"]["count"]:
            raise ValueError("invalid route coverage")
        if not (duration <= phase["seconds"] < duration+5
                and math.isclose(count/phase["seconds"], phase["rps"])):
            raise ValueError("duration or rate mismatch")


def memory_summary(rows):
    indexed = {(r["mode"], r["state"], r["round"]): r for r in rows}
    if len(indexed) != len(rows) or len(rows) != PAIRS*2*len(BUILDS):
        raise ValueError("missing or duplicate memory samples")
    result = {}
    for state in ("fresh", "retained"):
        result[state] = summary = {}
        for stage in ("ready", "first", "settled"):
            summary[stage] = {}
            for field in ("peak", "rss", "anon", "binary", "pss"):
                def series(mode):
                    return [indexed[mode, state, i][stage][field] for i in range(PAIRS)]
                pairs = [[b-a for a, b in zip(series("before"+n), series("after"+n), strict=True)]
                         for n in ("1", "2")]
                values = pairs[0]+pairs[1]
                summary[stage][field] = dict(pairs=list(map(median, pairs)),
                                             delta=median(values), interval=median_interval(values))
    return result


def summary(data):
    runs = data["runs"]
    if [(r["round"], r["mode"]) for r in runs] != list(order()):
        raise ValueError("incomplete or unbalanced run order")
    for run in runs:
        check_run(run)
    report = {}
    for mode in MODES:
        group = [r for r in runs if r["mode"] == mode]
        metrics = report[mode] = {}
        for name, (_, routes) in WORK.items():
            rows = [r["phases"][name] for r in group]
            rps = [row["rps"] for row in rows]
            def latency(route):
                samples = [(r["routes"][route] if route else r["all"]) for r in rows]
                return [median(s[key] for s in samples)/1000 for key in ("p50_us", "p95_us", "p99_us")]
            metrics[name] = dict(rps=median(rps), span=[min(rps), max(rps)], ms=latency(None),
                                 cpu_us=median(1000*r["server_cpu_ms"]/r["all"]["count"] for r in rows),
                                 client_cores=max(r["client_cpu_ms"]/r["seconds"]/1000 for r in rows),
                                 routes={path: latency(path) for path in routes})
        metrics["memory_mib"] = {
            "idle": median(r["idle"]["rss"] for r in group)/1024,
            "peak": median(r["settled"]["peak"] for r in group)/1024,
            "settled": median(r["settled"]["rss"] for r in group)/1024,
            "settled_anon": median(r["settled"]["anon"] for r in group)/1024,
        }
        metrics["idle_cpu_ms"] = median(r["idle_cpu_ms"] for r in group)
    return dict(modes=report, memory_kib=memory_summary(data["launches"]))


if __name__ == "__main__":
    path = Path(__file__).parent/"results/crm-load.json"
    print(json.dumps(summary(json.loads(path.read_text())), indent=2))
