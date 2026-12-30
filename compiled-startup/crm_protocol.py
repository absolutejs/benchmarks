"""Compare CSRF protocol lookup costs and the remaining AOT/JIT gap on Linux."""
import json
import math
from pathlib import Path
from statistics import median
import sys

from api_dispatch import sample
from api_hooks import REVISIONS, ROUNDS, artifacts, dependencies, metrics
from api_pairs import MODES, pressure
from crm_load import WORK, api, driver, server
from crm_load_stats import check_sample
from crm_stats import median_interval

DURATION = {"api": 3, "ssr": 5}
OMIT = ("request-context", "form-action-runtime", "asset-cache", "cache-tags")
CASES = ("full", "api", "off", "ssr", *OMIT)


def schedule():
    for i in range(ROUNDS):
        for case in CASES[i:]+CASES[:i]:
            for mode in MODES[::(-1 if i % 2 else 1)]:
                revisions = ("new",) if case in OMIT else REVISIONS[::(-1 if i % 2 else 1)]
                for rev in revisions:
                    yield i, case, mode, rev


def measure(root, case, mode):
    if case not in DURATION:
        return sample(root, case, mode)
    with server(root, "crm-"+mode) as (pid, port):
        api(port)
        start = pressure()
        phase = driver(root, pid, port, WORK[case][1], DURATION[case])
        phase["cpu_pressure_us"] = pressure()-start
        return phase


def run(root):
    if dependencies(root/"old") != dependencies(root/"new"):
        raise ValueError("different CRM dependencies")
    hashes = artifacts(root)
    rows = []
    for key in schedule():
        _, case, mode, rev = key
        print(*key, file=sys.stderr, flush=True)
        rows.append(dict(key=key, result=measure(root/rev, case, mode)))
        (root/"progress.json").write_text(json.dumps(rows))
    if artifacts(root) != hashes:
        raise ValueError("artifacts changed")
    return dict(artifacts=hashes, rows=rows)


def values(case, p):
    if case in OMIT:
        if p["omissions"] != 1:
            raise ValueError("expected a single omission")
        return metrics("full", dict(p, omissions=0))
    if case not in DURATION:
        return metrics(case, p)
    check_sample(p["all"])
    for route in p["routes"].values():
        check_sample(route)
    count = p["all"]["count"]
    if (set(p["routes"]) != set(WORK[case][1]) or
            count != sum(r["count"] for r in p["routes"].values()) or
            not DURATION[case] <= p["seconds"] < DURATION[case]+5 or
            not math.isclose(count/p["seconds"], p["rps"]) or
            min(p["server_cpu_ms"], p["client_cpu_ms"]) <= 0):
        raise ValueError("invalid load")
    return dict(rps=p["rps"], cpu=p["server_cpu_ms"]*1000/count,
                p95=p["all"]["p95_us"], peak=p["end"]["peak"]/1024)


def summary(data):
    hashes = data["artifacts"]
    if hashes["old"]["client"] != hashes["new"]["client"]:
        raise ValueError("client mismatch")
    for name in ("crm-jit", "crm-aot", "probe-jit", "probe-aot"):
        if hashes["old"][name] == hashes["new"][name]:
            raise ValueError("duplicate binary")
    if [tuple(r["key"]) for r in data["rows"]] != list(schedule()):
        raise ValueError("invalid schedule")
    rows = {tuple(r["key"]): values(r["key"][1], r["result"]) for r in data["rows"]}
    for case in CASES:
        comparisons = {"gap": (("jit", "new"), ("aot", "new"))}
        if case not in OMIT:
            for mode in MODES:
                comparisons[mode] = ((mode, "old"), (mode, "new"))
        for label, groups in comparisons.items():
            for field in rows[0, case, "jit", "new"]:
                a,b = [[rows[i,case,m,r][field] for i in range(ROUNDS)] for m,r in groups]
                delta = [100*(y/x-1) for x,y in zip(a,b,strict=True)]
                yield case, label, field, median(a), median(b), median(delta), *median_interval(delta)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        data = run(Path(sys.argv[1]).resolve())
        list(summary(data))
        print(json.dumps(data, indent=2))
    else:
        path = Path(__file__).parent/"results/crm-protocol.json"
        for line in summary(json.loads(path.read_text())):
            print(*line[:3], *(round(x, 2) for x in line[3:]))
