"""Summarize paired times in milliseconds and memory in MiB."""
import json
from pathlib import Path
from statistics import median
import sys

from crm_init_stats import metrics
from private_maps import ROUNDS, VARIANTS


def pairs(data, cold):
    groups = {key: [] for key in VARIANTS}
    for row in data["rows"]:
        if row["cold"] != cold:
            continue
        rows = groups[row["variant"]]
        if row["pair"] != len(rows) or len(row["marks"]["fetch"]) != 8:
            raise ValueError("wrong pairing or wave")
        values = metrics(row)
        rows.append([values[k] for k in ("client", "extract", "inflate", "load", "dispatch")]
                    + [row["peak_kib"]/1024])
    if any(len(g) != ROUNDS for g in groups.values()):
        raise ValueError("missing runs")
    return list(zip(*groups.values(), strict=True))


def report(data):
    print("client extract inflate load dispatch peak")
    for cold in (True, False):
        rows = pairs(data, cold)
        print("fresh" if cold else "restart")
        for index, key in enumerate(VARIANTS):
            print(key, *(round(median(v), 2) for v in zip(*(row[index] for row in rows))))
        changes = list(zip(*([b-a for a,b in zip(x,y)] for x,y in rows)))
        print("delta", *(round(median(v), 2) for v in changes))
        print("lower", *(sum(x < 0 for x in v) for v in changes))


if __name__ == "__main__":
    report(json.loads(Path(sys.argv[1]).read_text()))
