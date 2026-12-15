"""Check samples and report paired throughput ratios."""

import json
import math
import sys
from pathlib import Path
from statistics import median


def validate(data):
    legacy = "dataset" not in data and "compute" not in data
    expected = {"dashboard": [47631], "noise": [1550014, 1550570, 1548838, 1548830]}
    dataset = "noise" if legacy else data["dataset"]
    if not legacy and data["compute"] not in ("0.3.0", "0.4.0"):
        raise ValueError("Unexpected Compute version")
    if data["smoke"] or data["expected"] != expected[dataset]:
        raise ValueError("Smoke run or unexpected edge counts")
    modes = ["ts", "rust", "wasm", "go"]
    if not legacy:
        modes.append("napi")
    order = []
    for block in range(2 * len(modes)):
        i = block % len(modes)
        rotated = modes[i:] + modes[:i]
        if block >= len(modes):
            rotated.reverse()
        order.extend((block, mode) for mode in rotated)
    rows = data["rows"]
    if [(r["block"], r["mode"]) for r in rows] != order:
        raise ValueError("Incomplete or reordered samples")
    rates = {mode: [] for mode in modes}
    for row in rows:
        if not legacy and not 0 < row["p95Ms"] <= row["ms"]:
            raise ValueError("Bad p95")
        fps = row["count"] * 1000 / row["ms"]
        if row["ms"] < 1200 or fps <= 0 or not math.isclose(fps, row["fps"]):
            raise ValueError("Bad sample")
        rates[row["mode"]].append(fps)
    for mode, values in rates.items():
        mid = median(values)
        if median(abs(v - mid) for v in values) > 0.1 * mid:
            raise ValueError(mode + " median absolute deviation exceeds 10%")
    return rates


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text())
    rates = validate(data)
    print(data.get("dataset", "noise"), data["peakKiB"], "KiB peak RSS")
    for mode, values in rates.items():
        ratios = [v / b for v, b in zip(values, rates["ts"], strict=True)]
        p95 = [r["p95Ms"] for r in data["rows"] if r["mode"] == mode and "p95Ms" in r]
        latency = f", median p95 {median(p95):.2f} ms" if p95 else ""
        print(
            f"{mode}: {median(values):.1f} fps, paired {median(ratios):.2f}x ({min(ratios):.2f}–{max(ratios):.2f}){latency}"
        )
