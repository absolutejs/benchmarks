"""Report medians for complete, balanced Linux page-cost pairs."""
import json
from statistics import median
import sys

from page_cost import MODES, ORDERS, REVISIONS


def summarize(data):
    rounds = data["rounds"]
    rows = data["samples"]
    if rounds < 2 or rounds % 2 or len(rows) != rounds * len(MODES) * len(ORDERS) * 2:
        raise ValueError("Incomplete or unbalanced sample")
    groups = {}
    for left, right in zip(rows[::2], rows[1::2]):
        i, mode, first = key = tuple(left[k] for k in ("round", "mode", "first"))
        if key in groups or i not in range(rounds):
            raise ValueError("Duplicate or invalid round")
        revs = REVISIONS if (i + MODES.index(mode) + ORDERS.index(first)) % 2 == 0 else REVISIONS[::-1]
        for row, rev in zip((left, right), revs):
            if (row["round"], row["mode"], row["first"], row["revision"]) != (*key, rev):
                raise ValueError("Mismatched pair")
        groups[key] = dict(zip(revs, (left, right)))
    for mode in MODES:
        for first in ORDERS:
            pairs = [groups[i, mode, first] for i in range(rounds)]
            for field in ("first_ns", "second_ns", "warm_ns", "state_ns", "first_kib", "pages_kib", "api_kib"):
                scale = 1024 if field.endswith("kib") else 1000 if field == "warm_ns" else 1e6
                a, b = [[p[r][field] / scale for p in pairs] for r in REVISIONS]
                changes = [y-x for x, y in zip(a, b)]
                yield mode, first, field, median(a), median(b), median(changes), sum(d > 0 for d in changes)


if __name__ == "__main__":
    with open(sys.argv[1]) as stream:
        print("mode first field old fixed paired-change positive-pairs (ms, warm us, RSS MiB)")
        for mode, first, field, a, b, delta, count in summarize(json.load(stream)):
            print(mode, first, field, f"{a:.2f} {b:.2f} {delta:+.2f}", count)
