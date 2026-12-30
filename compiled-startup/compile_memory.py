"""Retain only stage names and RSS from private compiler traces."""
import json
from pathlib import Path
import sys


def extract(root, version):
    path = root/version/"trace"
    if (root/"before/1/inputs").read_bytes() != (path/"inputs").read_bytes():
        raise ValueError("traced fixture differs")
    rows = []
    for trace in (path/"site/.absolutejs/diagnostics").glob("build-*.jsonl"):
        for line in trace.read_text().splitlines():
            event = json.loads(line)
            angular = event["event"] in ("phase-start", "phase-end") and event.get("name") in (
                "compile/angular/aot/perform-compilation", "vendor/angular-client")
            if not angular and event["event"] not in ("compile-stage", "compile-memory-release-start",
                                      "compile-memory-release-end", "compile-embedded-files"):
                continue
            rows.append(dict(timestamp=event["timestamp"], event=event["event"], stage=event.get("name"),
                             rss_kib=event["memoryBytes"]["rss"]//1024,
                             peak_kib=event["processLifetimeMaxRssKiB"]))
    rows.sort(key=lambda row: row["timestamp"])
    for row in rows:
        del row["timestamp"]
    if not rows or rows[-1]["stage"] != "complete":
        raise ValueError("incomplete trace")
    return dict(steps=rows, final_peak_kib=int((path/"cost").read_text().split()[1]))


if __name__ == "__main__":
    print(json.dumps({v: extract(Path(sys.argv[1]), v) for v in ("before", "after")}, indent=2))
