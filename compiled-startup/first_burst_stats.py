"""Within-round comparisons of CRM cold wave completion and peak RSS."""
import json
from pathlib import Path
from statistics import median
import sys

from first_burst import MODES, ROUNDS, WORK


def groups(data):
    probe = "probe" in data["sha256"]
    modes = ("auto", "sync") if probe else tuple(MODES)
    loads = ("stored", "mixed") if probe else tuple(WORK)
    records = {(w, m): [] for w in loads for m in modes}
    for row in data["rows"]:
        work = row["work"]
        group = records[work, row["mode"]]
        if row["pair"] != len(group) or row["offset"] != len(group) % len(WORK[work]):
            raise ValueError("unpaired launch")
        wave = row["first"]
        if len(wave) != (1 if work == "single" else 8):
            raise ValueError("incomplete wave")
        starts, ends = zip(*wave)
        if min(starts) != 0 or max(starts) >= min(ends):
            raise ValueError("clients did not overlap")
        memory = row["memory"]
        group.append(dict(first_ms=min(ends)/1e6, last_ms=max(ends)/1e6,
                          spread_ms=max(starts)/1e6, warm_ms=row["warm_ns"]/1e6,
                          first_hwm=memory["first"][0]/1024,
                          peak=row["peak_kib"]/1024, idle=memory["idle"][1]/1024))
    if any(len(g) != ROUNDS for g in records.values()):
        raise ValueError("incomplete rounds")
    return records


def report(data):
    records = groups(data)
    print("work mode", *next(iter(records.values()))[0])
    for (work, mode), rows in records.items():
        print(work, mode, *(round(median(r[k] for r in rows), 2) for k in rows[0]))
        base = "auto" if "probe" in data["sha256"] else "jit"
        if mode != base:
            pairs = list(zip(rows, records[work, base], strict=True))
            deltas = [[a[k]-b[k] for a,b in pairs] for k in rows[0]]
            print("  vs", base, *(round(median(d), 2) for d in deltas))
            print("  lower", *(sum(x < 0 for x in d) for d in deltas))


if __name__ == "__main__":
    for path in sys.argv[1:]:
        report(json.loads(Path(path).read_text()))
