"""Profile the first live policy computation in compiled Linux JIT fixtures."""
import http.client
import json
import os
from pathlib import Path
import re
import socket
import statistics
import subprocess
import sys
import tempfile
import time

from guard_memory import snapshot
from live_guard import PATHS, read, validate
from page_cost import digest

CASES = ("control", "read", "normal", "async", "sync")
STAGES = (1, 16, 32, 64, 92, 128, 192, 256, 512)


def sample(binary, case, trace=True, guard=None):
    command = [binary]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with tempfile.TemporaryDirectory() as work, tempfile.TemporaryFile() as log:
        env = dict(HOME=work, TMPDIR=work, PORT=str(port), NODE_ENV="production", TELEMETRY_OFF="1")
        env["GUARD_GC"] = case
        if trace:
            env["BUN_JSC_logGC"] = "true"
        if guard:
            env["GUARD"] = guard
        start = time.perf_counter_ns()
        proc = subprocess.Popen(command, cwd=work, env=env, stdout=log, stderr=log)
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            while True:
                try:
                    conn.connect()
                    break
                except ConnectionRefusedError:
                    if proc.poll() is not None or time.perf_counter_ns() - start > 10**10:
                        raise RuntimeError("Server failed to listen")
                    time.sleep(.0005)
            offsets, rss, times = {}, {}, []

            def record(key):
                offsets[key] = os.fstat(log.fileno()).st_size
                rss[key] = snapshot(proc.pid)["Rss"]

            record("connected")
            for i in range(92 if guard else STAGES[-1]):
                times.append(read(conn, PATHS[i % 2], guard or "public"))
                if i+1 in STAGES:
                    record(str(i+1))
            if not guard:
                time.sleep(.5)
                record("idle")
            conn.request("GET", "/state")
            response = conn.getresponse()
            if response.status != 200:
                raise RuntimeError("missing counters")
            state = json.loads(response.read())
        finally:
            conn.close()
            proc.terminate()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
            log.seek(0)
            messages = log.read()
        validate(guard or "public", "jit", state, messages)
        return messages, offsets, rss, times


def extract(messages, offsets, case, trace):
    matches = list(re.finditer(rb"@guard (\w+) (\d+) (\d+) (\d+) (\d+) (\d+)@", messages))
    if [m[1] for m in matches] != [b"before", b"after", b"policy", b"ready"]:
        raise ValueError(messages[-900:])
    if int(matches[1][2]) != (0 if case == "control" else 137):
        raise ValueError("wrong route count")
    marks = {m[1].decode(): [int(x) for x in m.groups()[2:]] for m in matches}
    events = []
    if trace:
        def stage(position):
            if position < matches[0].start():
                return "boot"
            if position < matches[-1].end():
                return "inspection"
            return next((k for k, size in offsets.items() if position < size), "exit")

        starts = list(re.finditer(rb"START \w+ (\d+)kb => (Eden|Full)Collection", messages))
        ends = list(re.finditer(rb"=> (\d+)kb, p=[\d.]+ms .*?cycle ([\d.]+)ms END\]", messages))
        # SIGTERM may interrupt a concurrent collection during idle.
        if len(starts) == len(ends)+1 and stage(starts[-1].start()) in ("idle", "exit"):
            a = starts.pop()
            events.append([stage(a.start()), "unfinished", a[2].decode(), int(a[1]), None, None])
        if not starts or len(ends) != len(starts):
            raise ValueError(messages[-1400:])
        for i, (a, b) in enumerate(zip(starts, ends)):
            if a.start() >= b.start() or (i and ends[i-1].end() > a.start()):
                raise ValueError("unordered GC events")
            events.append([stage(a.start()), stage(b.end()-1), a[2].decode(),
                           int(a[1]), int(b[1]), float(b[2])])
        if events[0][1] == "unfinished":
            events.append(events.pop(0))
    return marks, events


def run(root, trace, rounds=10):
    binaries = {name: root / name / "jit" for name in ("old", "fixed")}
    rows = []
    cases = CASES if trace else CASES[2:]
    for i in range(rounds):
        order = cases if (i // len(cases)) % 2 == 0 else cases[::-1]
        k = i % len(cases)
        for case in order[k:] + order[:k]:
            binary = binaries["old" if case in CASES[:2] else "fixed"]
            messages, offsets, rss, times = sample(binary, case, trace)
            marks, events = extract(messages, offsets, case, trace)
            rows.append(dict(pair=i, case=case, marks=marks, events=events, rss=rss,
                             first=times[0], burst=sum(times[:92]), worst=max(times[1:92]),
                             warm=statistics.median(times[128:]), total=sum(times)))
        print("round", i+1, file=sys.stderr, flush=True)
    return dict(sha256={k: digest(v) for k, v in binaries.items()}, trace=trace, rows=rows)


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    trace = "--quiet" not in sys.argv
    print(json.dumps(run(root, trace, 10 if trace else 12), indent=2))
