"""Summarize balanced within-pair changes in MiB, including direction counts."""
import json
from pathlib import Path
from statistics import median
import sys

from guard_memory import CHECKPOINTS, IDLE, PATHS, REVISIONS

FIELDS = ("Rss", "Anonymous", "Pss_Anon", "RssFile", "Pss_File", "VmRSS", "Private_Dirty")


def summarize(data):
    probe = "probe" in data["sha256"]
    names = ("control", "read") if probe else REVISIONS
    stages = ["connected", *map(str, CHECKPOINTS), *(f"idle{s}" for s in IDLE)]
    if probe:
        stages = stages[:4]
    elif data.get("early"):
        stages = stages[:3] + stages[-len(IDLE):]
    rows = data["rows"]
    if len(rows) != 16:
        raise ValueError("expected eight complete pairs")
    pairs = []
    for i in range(8):
        a, b = rows[i*2:i*2+2][::(-1 if i % 2 else 1)]
        for row, name in zip((a, b), names):
            if (row["pair"], row["revision"], row["first"]) != (i, name, PATHS[(i//2) % 2]):
                raise ValueError("unbalanced order")
            if set(row["points"]) != set(stages):
                raise ValueError("incomplete checkpoints")
            if probe and (row["routes"] < 131 if name == "read" else row["routes"] != 0):
                raise ValueError("invalid route read")
        pairs.append((a["points"], b["points"]))
    for stage in stages:
        for field in FIELDS:
            before, after = zip(*[(a[stage][field], b[stage][field]) for a, b in pairs])
            delta = [y-x for x, y in zip(before, after)]
            yield (stage, field, *(median(v)/1024 for v in (before, after, delta)),
                   min(delta)/1024, max(delta)/1024, sum(v > 0 for v in delta))


if __name__ == "__main__":
    for path in sys.argv[1:]:
        print(path, "stage field baseline comparison paired_delta min max increases")
        for row in summarize(json.loads(Path(path).read_text())):
            print(*row[:2], *(f"{v:.3f}" for v in row[2:-1]), row[-1])
