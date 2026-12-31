"""Report medians and within-round differences from the live guard run."""
import json
from pathlib import Path
from statistics import median
import sys

from live_guard import CASES, MODES, PATHS

FIELDS = dict(first_ns=1e6, second_ns=1e6, page_ns=1e3, other_ns=1e3, pages_kib=1024)


def report(data):
    samples = data["samples"]
    rows = {}
    rounds = range(data["rounds"])
    for s in samples:
        key = (s["mode"], s["first"], s["case"], s["round"])
        if key in rows:
            raise ValueError("duplicate observation")
        rows[key] = s
        if s["fallback"] != int(s["mode"] != "jit" and s["case"] in ("allow", "deny")):
            raise ValueError("unexpected fallback count")
    if len(rows) != len(MODES) * len(PATHS) * len(CASES) * len(rounds):
        raise ValueError("incomplete run")
    print("mode first case first_ms second_ms page_us other_us rss_MiB paired delta (positive counts) vs public")
    for mode in MODES:
        for first in PATHS:
            for case in CASES:
                values, changes = [], []
                for field, scale in FIELDS.items():
                    raw = [rows[mode, first, case, i][field] for i in rounds]
                    diff = [v - rows[mode, first, "public", i][field] for i, v in enumerate(raw)]
                    values.append("%.2f" % (median(raw)/scale))
                    changes.append("%.2f(%d)" % (median(diff)/scale, sum(d > 0 for d in diff)))
                print(mode, first, case, *values, *changes)


def public_pairs(data):
    for mode in MODES:
        rows = {(s["round"], s["first"], s["case"]): s
                for s in data["samples"] if s["mode"] == mode}
        for field in ("first_ns", "first_kib", "pages_kib", "page_ns", "other_ns"):
            diff = [rows[i, path, "public"][field] - rows[i, path, "old"][field]
                    for i in range(data["rounds"]) for path in PATHS]
            print(mode, field, "public minus old, raw units", median(diff), "positive", sum(d > 0 for d in diff))


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text())
    report(data)
    public_pairs(data)
    print("routes mixed live_ns snapshot_ns cached_ns")
    for row in json.loads(Path(sys.argv[2]).read_text()):
        print(row["routes"], row["mixed"], *(round(median(s[k] for s in row["samples"]), 2)
              for k in ("scanAndLookupNs", "snapshotAndLookupNs", "lookupNs")))
