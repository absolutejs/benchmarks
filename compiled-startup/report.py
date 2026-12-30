"""Report per-mode medians and keep the raw observations available for review."""
import json
import statistics
import sys
from pathlib import Path


def report(path):
    data = json.loads(path.read_text())
    samples = data["samples"]
    groups = sorted({(s["mode"], s["cache"]) for s in samples})
    print(path.name, data["workload"])
    for mode, cache in groups:
        rows = [s | s["phases_ms"] for s in samples if (s["mode"], s["cache"]) == (mode, cache)]
        columns = ["tcp_ms", "first_ms", "rss_kib", *rows[0]["phases_ms"]]
        medians = {k: round(statistics.median(row[k] for row in rows), 1) for k in columns}
        print(mode, cache, len(rows), medians)


if __name__ == "__main__":
    for filename in sys.argv[1:]:
        report(Path(filename))
