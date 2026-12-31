"""Run from compiled-startup with patched Bun first on PATH."""
import http.client
import json
from pathlib import Path
import random
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import time

from page_cost import MODES, EXPECTED, check_artifacts, rss

CASES = ("old", "public", "allow", "deny")
PATHS = ("/page", "/other")
WARM = 40
SKIP = 5


def read(conn, path, case):
    denied = path == "/page" and case == "deny"
    expected = (403, b"denied") if denied else (200, EXPECTED["page"][2])
    start = time.perf_counter_ns()
    conn.request("GET", path)
    response = conn.getresponse()
    body = response.read()
    elapsed = time.perf_counter_ns() - start
    if (response.status, body) != expected:
        raise RuntimeError((path, case, response.status, body[:100]))
    return elapsed


def validate(case, mode, state, messages):
    count = 1 + WARM + SKIP
    guarded = case in ("allow", "deny")
    expected = dict(guards=count if guarded else 0, renders=count if case == "allow" else 0)
    if state != expected:
        raise RuntimeError((case, mode, state, expected))
    warnings = [line for line in messages.splitlines() if b"compiled at runtime" in line]
    if len(warnings) != int(guarded and mode != "jit") or any(
            b"GET /page differs" not in line for line in warnings) or b"Failed to load" in messages:
        raise RuntimeError(messages[-700:])
    return len(warnings)


def sample(root, runtime, mode, first, case):
    folder = root / ("old" if case == "old" else "fixed")
    command = [str(folder / mode)]
    if mode == "shared":
        command = [str(runtime), "--aot-program-file", *command]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with tempfile.TemporaryDirectory() as work, tempfile.TemporaryFile() as log:
        env = dict(HOME=work, TMPDIR=work, PORT=str(port), NODE_ENV="production", TELEMETRY_OFF="1")
        if case in ("allow", "deny"):
            env["GUARD"] = case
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
            connected = time.perf_counter_ns()
            read(conn, first, case)
            elapsed = time.perf_counter_ns() - start
            after_first = rss(proc.pid)
            second = PATHS[1 - PATHS.index(first)]
            second_ns = read(conn, second, case)
            warm = {path: [] for path in PATHS}
            for i in range(SKIP + WARM):
                for path in (first, second):
                    ns = read(conn, path, case)
                    if i >= SKIP:
                        warm[path].append(ns)
            after_pages = rss(proc.pid)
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
        fallback = validate(case, mode, state, messages)
        return dict(connect_ns=connected-start, first_ns=elapsed, second_ns=second_ns,
                    page_ns=statistics.median(warm["/page"]), other_ns=statistics.median(warm["/other"]),
                    first_kib=after_first, pages_kib=after_pages, fallback=fallback, **state)


def run(root, rounds=12):
    runtime = Path(shutil.which("bun")).resolve()
    ids = check_artifacts(root, runtime)
    rng = random.Random(427)
    samples = []
    for i in range(rounds):
        pairs = [(mode, first) for mode in MODES for first in PATHS]
        rng.shuffle(pairs)
        for mode, first in pairs:
            shift = (i + MODES.index(mode) + PATHS.index(first)) % len(CASES)
            order = CASES if i % 8 < 4 else CASES[::-1]
            for case in order[shift:] + order[:shift]:
                samples.append(dict(round=i, mode=mode, first=first, case=case,
                                    **sample(root, runtime, mode, first, case)))
        print("round", i+1, file=sys.stderr, flush=True)
    return dict(sha256=ids, rounds=rounds, samples=samples)


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()), indent=2))
