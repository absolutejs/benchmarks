"""Recompute phase medians in milliseconds and inventory totals."""
import json
from pathlib import Path
from statistics import median
import sys

from crm_init import MODES, ROUNDS


def metrics(row):
    t = {key: min(times) for key, times in row["marks"].items()}
    t["response"] = max(row["marks"]["response"])
    client = row["client_ns"]
    setup = t["import"] - t["resolve"]
    return dict(client=client/1e6, setup=setup/1e6,
                extract=(t.get("written", 0)-t.get("extract", 0))/1e6,
                inflate=row["inflate_ns"]/1e6,
                load=(t["entry"]-t["import"])/1e6,
                dependencies=(t["crm"]-t["entry"])/1e6,
                application=(t["loaded"]-t["crm"])/1e6,
                prepare=(t["plugins"]-t["prepare"])/1e6,
                bind=(t["dispatch"]-t["loaded"])/1e6,
                dispatch=(t["response"]-t["dispatch"])/1e6,
                policy=(t["policy"]-t["inspect"])/1e6,
                other=(client-(t["response"]-t["resolve"]))/1e6,
                setup_pct=setup*100/client)


def groups(data):
    out = {(work, mode, cold): [] for work in ("single", "mixed")
           for mode in MODES for cold in (True, False)}
    for row in data["rows"]:
        series = out[row["work"], row["mode"], row["cold"]]
        if len(series) != row["pair"] or row["cold"] != ("written" in row["marks"]):
            raise ValueError("unpaired run")
        series.append(metrics(row))
    if any(len(values) != ROUNDS for values in out.values()):
        raise ValueError("incomplete experiment")
    return out


def report(data):
    by = groups(data)
    print("work mode launch", *next(iter(by.values()))[0])
    for (work, mode, cold), rows in by.items():
        print(work, mode, "fresh" if cold else "reuse",
              *(round(median(r[k] for r in rows), 2) for k in rows[0]))
        if not cold:
            pairs = zip(by[work, mode, True], rows, strict=True)
            differences = [a["client"]-b["client"] for a,b in pairs]
            print("  saved", round(median(differences), 2), "positive", sum(x>0 for x in differences))
    for mode, files in data["files"].items():
        print(mode, "files", sum(v[0] for v in files.values()),
              "bytes", sum(v[1] for v in files.values()), "app", files["app"])
        print(sorted(files.items(), key=lambda item: -item[1][0])[:6])


if __name__ == "__main__":
    report(json.loads(Path(sys.argv[1]).read_text()))
