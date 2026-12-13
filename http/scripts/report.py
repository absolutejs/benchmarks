"""Recheck the raw samples before writing a comparison."""

import json
import sys
from pathlib import Path

from bench import MODES, PROFILE, pairs, summarize


def report(data):
    modes = MODES + (
        PROFILE if any(row["mode"] in PROFILE for row in data["rows"]) else []
    )
    candidate = "candidateSha" in data.get("versions", {})
    if candidate:
        modes = ["absolute", "candidate"]
    rows = data["rows"]
    order = [
        (i + 1, mode)
        for i in range(8 if candidate else 4)
        for mode in (modes if i % 2 == 0 else reversed(modes))
    ]
    if [(r["block"], r["mode"]) for r in rows] != order:
        raise ValueError("Incomplete or out-of-order sample blocks")
    result = summarize(rows)
    if not result["accepted"] or not data["accepted"]:
        raise ValueError("Rejected measurements: " + ", ".join(result["reasons"]))
    if (
        result["medians"] != data["medians"]
        or pairs(rows) != data["absoluteMinusVariantCpu"]
    ):
        raise ValueError("Sample summaries do not match")
    print(
        "| Configuration | Req/s | p50 µs | p95 µs | p99 µs | Server CPU µs/req | Peak MiB |"
    )
    print("|---|---:|---:|---:|---:|---:|---:|")
    for mode in modes:
        m = result["medians"][mode]
        print(
            f"| {mode} | {m['rps']:,.0f} | {m['p50us']:g} | {m['p95us']:g} | {m['p99us']:g} | {m['serverUsPerRequest']:.2f} | {m['serverPeakMiB']:.1f} |"
        )
    print("\n| AbsoluteJS minus variant | Median CPU µs/req | Block range |")
    print("|---|---:|---:|")
    for mode, d in pairs(rows).items():
        low, high = d["rangeUs"]
        print(f"| {mode} | {d['medianUs']:+.2f} | {low:+.2f} to {high:+.2f} |")


if __name__ == "__main__":
    report(json.loads(Path(sys.argv[1]).read_text()))
