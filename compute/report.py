"""Check samples and report paired throughput ratios."""

import json
import math
import sys
from pathlib import Path
from statistics import median


def validate(data):
    if data["smoke"] or data["expected"] != [1550014, 1550570, 1548838, 1548830]:
        raise ValueError("Smoke run or unexpected edge counts")
    modes = ["ts", "rust", "wasm", "go"]
    order = []
    for block in range(8):
        i = block % 4
        rotated = modes[i:] + modes[:i]
        if block >= 4:
            rotated.reverse()
        order.extend((block, mode) for mode in rotated)
    rows = data["rows"]
    if [(r["block"], r["mode"]) for r in rows] != order:
        raise ValueError("Incomplete or reordered samples")
    rates = {mode: [] for mode in modes}
    for row in rows:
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
    rates = validate(json.loads(Path(sys.argv[1]).read_text()))
    for mode, values in rates.items():
        ratios = [v / b for v, b in zip(values, rates["ts"], strict=True)]
        print(
            f"{mode}: {median(values):.1f} fps, paired {median(ratios):.2f}x ({min(ratios):.2f}–{max(ratios):.2f})"
        )
