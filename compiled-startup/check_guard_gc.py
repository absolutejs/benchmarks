"""Confirm launch-only guards remain live with either experimental GC request."""
from pathlib import Path
from guard_gc import CASES, extract, sample
import sys

if __name__ == "__main__":
    binary = Path(sys.argv[1]).resolve() / "fixed" / "jit"
    for case in CASES[2:]:
        for policy in ("allow", "deny"):
            messages, offsets, _, times = sample(binary, case, trace=False, guard=policy)
            extract(messages, offsets, case, False)
            print(case, policy, len(times), "responses verified")
