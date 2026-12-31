"""Display medians by arm and paired differences against normal policy."""
from collections import Counter
import json
from pathlib import Path
from statistics import median
import sys

from guard_gc import CASES, STAGES


def group(data):
    trace = data["trace"]
    n = 10 if trace else 12
    groups = {key: [] for key in (CASES if trace else CASES[2:])}
    for row in data["rows"]:
        group_rows = groups[row["case"]]
        if row["pair"] != len(group_rows) or bool(row["events"]) != trace:
            raise ValueError("wrong pair or trace")
        if set(row["rss"]) != {"connected", "idle", *map(str, STAGES)}:
            raise ValueError("incomplete memory series")
        group_rows.append(row)
    if any(len(rows) != n for rows in groups.values()):
        raise ValueError("incomplete series")
    return groups


def metrics(row):
    marks = row["marks"]
    rss = row["rss"]
    return {
        "getterKiB": (marks["after"][1]-marks["before"][1])/1024,
        "mapKiB": (marks["policy"][1]-marks["after"][1])/1024,
        "getterMs": (marks["after"][3]-marks["before"][3])/1e6,
        "gcMs": (marks["ready"][3]-marks["policy"][3])/1e6,
        **{k: row[k]/1e6 for k in ("first", "burst", "worst", "warm", "total")},
        **{k: rss[k]/1024 for k in ("1", "32", "64", "92", "128", "512", "idle")},
        "max": max(rss.values())/1024
    }


def report(data):
    groups = group(data)
    print("case", *metrics(groups["normal"][0]))
    for case, rows in groups.items():
        measurements = list(map(metrics, rows))
        print(case, *(round(median(m[key] for m in measurements), 3) for key in measurements[0]))
        if case in ("read", "async", "sync"):
            reference = "control" if case == "read" else "normal"
            base = list(map(metrics, groups[reference]))
            differences = [[m[key]-b[key] for m,b in zip(measurements, base)] for key in base[0]]
            print("paired vs", reference, *(round(median(d), 3) for d in differences))
            print("increases", *(sum(value > 0 for value in d) for d in differences))
        if data["trace"]:
            print("starts", Counter((e[0], e[2]) for r in rows for e in r["events"] if e[0] != "boot"))
            print("completions", Counter((e[1], e[2]) for r in rows for e in r["events"] if e[1] != "boot"))


if __name__ == "__main__":
    for path in sys.argv[1:]:
        report(json.loads(Path(path).read_text()))
