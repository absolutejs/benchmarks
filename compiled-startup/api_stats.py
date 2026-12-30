"""Paired changes in throughput, tail response time and process CPU per request."""
import json
import math
from pathlib import Path
from statistics import median

from api_pairs import LAYERS, MODES, ROUNDS, SECONDS, WORK, name, order
from crm_load_stats import check_sample
from crm_stats import median_interval


def validate(data):
    expected = {name(layer, mode) for layer in LAYERS for mode in MODES}
    if set(data["artifacts"]) != expected or len(set(data["artifacts"].values())) != len(expected):
        raise ValueError("missing or duplicate binary")
    if [(r["round"], r["layer"], r["mode"]) for r in data["rows"]] != list(order()):
        raise ValueError("missing or reordered pair")
    for row in data["rows"]:
        phase = row["phase"]
        check_sample(phase["all"])
        if phase["routes"] != {WORK["api"][1][0]: phase["all"]}:
            raise ValueError("unexpected workload")
        duration = SECONDS[row["layer"]]
        if not (duration <= phase["seconds"] < duration+5
                and math.isclose(phase["all"]["count"]/phase["seconds"], phase["rps"])
                and min(phase["client_cpu_ms"], phase["server_cpu_ms"]) > 0):
            raise ValueError("invalid measurement")


def paired(a, b):
    if len(a) != ROUNDS or len(b) != ROUNDS:
        raise ValueError("incomplete comparison")
    changes = [100*(y/x-1) for x, y in zip(a,b,strict=True)]
    return dict(jit=median(a), aot=median(b), pct=median(changes),
                interval=median_interval(changes), positive=sum(v > 0 for v in changes),
                by_order=[median(changes[::2]), median(changes[1::2])])


def summarize(data):
    validate(data)
    report = {}
    for layer in LAYERS:
        groups = [[r["phase"] for r in data["rows"] if r["layer"] == layer and r["mode"] == mode]
                  for mode in MODES]
        values = report[layer] = {}
        for field, fn in (
            ("rps", lambda p: p["rps"]),
            ("p50", lambda p: p["all"]["p50_us"]),
            ("p95", lambda p: p["all"]["p95_us"]),
            ("p99", lambda p: p["all"]["p99_us"]),
            ("cpu_us", lambda p: p["server_cpu_ms"]*1000/p["all"]["count"]),
        ):
            values[field] = paired(*[[fn(p) for p in group] for group in groups])
        values["client_cores_max"] = max(p["client_cpu_ms"]/1000/p["seconds"] for g in groups for p in g)
    return report


if __name__ == "__main__":
    path = Path(__file__).parent/"results/api-pairs.json"
    print(json.dumps(summarize(json.loads(path.read_text())), indent=2))
