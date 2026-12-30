"""Report paired deltas in milliseconds. Negative means the newer package was faster."""
import json
from math import comb, ceil
from pathlib import Path
from statistics import median

from crm_warm import GROUPS, ROUNDS, VERSIONS, schedule


def median_interval(values):
    """Two-sided sign interval with at least 95% coverage for independent continuous pairs."""
    ordered = sorted(values)
    n = len(values)
    tail = 0
    for index in range(n):
        tail += comb(n, index)
        if 40*tail > 2**n:
            if not index:
                raise ValueError("insufficient pairs")
            return ordered[index-1], ordered[-index]
    raise ValueError("missing data")


def summary(rows):
    expected = [(i,g,v) for i,g,order in schedule() for v in order]
    if [(r["iteration"],r["group"],r["version"]) for r in rows] != expected:
        raise ValueError("incomplete or reordered samples")
    output = {}
    for group in GROUPS:
        series = [r for r in rows if r["group"] == group]
        before, after = [[r for r in series if r["version"] == v] for v in VERSIONS]
        delta = [b["first_ms"]-a["first_ms"] for a,b in zip(before,after,strict=True)]
        result = dict(faster=sum(d < 0 for d in delta), delta=median(delta),
                      interval=median_interval(delta),
                      by_order=[median(delta[i::2]) for i in (0,1)])
        for key in ("first_ms","tcp_ms","rss_kib","peak_rss_kib"):
            scale = 1024 if key.endswith("kib") else 1
            result[key] = [median(row[key] for row in revision)/scale for revision in (before,after)]
        tcp = [b["tcp_ms"]-a["tcp_ms"] for a,b in zip(before,after,strict=True)]
        request = [d-t for d,t in zip(delta,tcp,strict=True)]
        result["tcp_delta"] = median(tcp)
        result["tcp_interval"] = median_interval(tcp)
        result["request_delta"] = median(request)
        result["request_interval"] = median_interval(request)
        result["lower_peak"] = sum(b["peak_rss_kib"] < a["peak_rss_kib"]
                                   for a,b in zip(before,after,strict=True))
        result["p95_ms"] = [sorted(row["first_ms"] for row in revision)[ceil(.95*ROUNDS)-1]
                            for revision in (before,after)]
        output[group] = result
    return output


if __name__ == "__main__":
    data = json.loads((Path(__file__).parent/"results/crm-warm.json").read_text())
    for row in data["builds"]:
        print(row["version"], row["mode"], row["state"], row["seconds"],
              round(row["peak_kib"]/1024,1), row["assets_seconds"], row["compile_seconds"])
    for name, result in summary(data["samples"]).items():
        print(name)
        for k, v in result.items():
            print(k, [round(x,2) for x in v] if isinstance(v,(list,tuple)) else round(v,2))

    extra = Path(__file__).parent/"results/crm-jit-repeat.json"
    if extra.exists() and extra.stat().st_size:
        rows = json.loads(extra.read_text())["builds"]
        print("Additional unchanged JIT pairs")
        for key in ("seconds","cpu_seconds","peak_kib","assets_seconds","compile_seconds"):
            divisor = 1024 if key == "peak_kib" else 1
            a,b = [[r[key]/divisor for r in rows if r["version"] == v] for v in VERSIONS]
            paired = [y-x for x,y in zip(a,b,strict=True)]
            print(key, round(median(a),2), round(median(b),2), round(median(paired),2),
                  [round(n,2) for n in paired])
