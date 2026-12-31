"""Compare the same instrumented CRM with and without external dependency maps."""
import http.client
import json
from pathlib import Path
import re
import sys
import tempfile

from crm_init import profile
from first_burst import launch, request, WORK
from run import digest

VARIANTS = ("full", "private")
ROUNDS = 8


def stack(root, tmp):
    logs = []
    with launch(root, "jit", {}, logs, tmp, stack_probe=True) as (_, port):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
        try:
            request(c, "/html", None)
        finally:
            c.close()
    log = logs[0].decode()
    if not re.search(r"CRM_ASSET rxjs 7\.", log):
        raise ValueError(log[-1000:])
    line, = re.findall(r"CRM_STACK (.+)", log)
    error = json.loads(line)
    frame = re.search(r"arrRemove\.(js|ts):(\d+):(\d+)", error)
    if "TypeError" not in error or not frame:
        raise ValueError(error[:250])
    return [frame[1], int(frame[2]), int(frame[3])]


def run(root):
    rows = []
    for i in range(ROUNDS):
        paths = WORK["mixed"]
        for variant in VARIANTS if i % 2 == 0 else VARIANTS[::-1]:
            with tempfile.TemporaryDirectory() as tmp:
                for cold in (True, False):
                    result = profile(root/variant, "jit", paths[i:]+paths[:i], tmp, cold)
                    rows.append(dict(pair=i, variant=variant, cold=cold, **result))
        print("round", i+1, file=sys.stderr, flush=True)
    binaries = {v: root/v/"jit/site" for v in VARIANTS}
    return dict(sha256={v: digest(p) for v,p in binaries.items()},
                bytes={v: p.stat().st_size for v,p in binaries.items()}, rows=rows)


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()), indent=2))
