"""Measure copied Linux outputs in fresh directories. Use page-cost.sh first."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import random
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import time

MODES = ("jit", "aot", "shared")
ORDERS = ("page", "asset")
REVISIONS = ("old", "fixed")
EXPECTED = {
    "page": ("/page", "text/html", b"<!doctype html><html><body>stored-page</body></html>"),
    "asset": ("/style.css", "text/css", b"body{color:navy}\n"),
    "state": ("/state", "application/json", b'{"renders":0}'),
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_artifacts(root, runtime):
    identities = {"runtime": digest(runtime)}
    for rev in REVISIONS:
        folder = root / rev
        manifest = json.loads((folder / "manifest.json").read_text())
        hashes = {mode: digest(folder / mode) for mode in MODES}
        for key, value in (("runtime", identities["runtime"]), ("standalone", hashes["aot"]),
                           ("shared", hashes["shared"])):
            if manifest[key]["sha256"] != value:
                raise RuntimeError("Mismatched " + key)
        identities[rev] = hashes
    return identities


def read(conn, kind):
    path, mime, body = EXPECTED[kind]
    conn.request("GET", path)
    response = conn.getresponse()
    payload = response.read()
    if response.status != 200 or response.getheader("Content-Type", "").split(";")[0] != mime or payload != body:
        raise RuntimeError((kind, response.status, payload[:100]))


def rss(pid):
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1])
    raise RuntimeError("No RSS reading")


def sample(folder, runtime, mode, first):
    command = [str(folder / mode)]
    if mode == "shared":
        command = [str(runtime), "--aot-program-file", *command]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with tempfile.TemporaryDirectory() as work, tempfile.TemporaryFile() as log:
        env = dict(HOME=work, TMPDIR=work, PORT=str(port), NODE_ENV="production", TELEMETRY_OFF="1")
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
            read(conn, first)
            elapsed = time.perf_counter_ns() - start
            after_first = rss(proc.pid)
            second = "page" if first == "asset" else "asset"
            before_second = time.perf_counter_ns()
            read(conn, second)
            second_ns = time.perf_counter_ns() - before_second
            for _ in range(5):
                read(conn, "page")
            warm = []
            for _ in range(40):
                tick = time.perf_counter_ns()
                read(conn, "page")
                warm.append(time.perf_counter_ns() - tick)
            after_pages = rss(proc.pid)
            tick = time.perf_counter_ns()
            read(conn, "state")
            state_ns = time.perf_counter_ns() - tick
            after_api = rss(proc.pid)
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
            if b"compiled at runtime" in messages or b"Failed to load" in messages:
                raise RuntimeError("Unexpected runtime fallback")
        return dict(connect_ns=connected-start, first_ns=elapsed, second_ns=second_ns,
                    warm_ns=statistics.median(warm), state_ns=state_ns,
                    first_kib=after_first, pages_kib=after_pages, api_kib=after_api)


def run(root, rounds=12):
    runtime = Path(shutil.which("bun")).resolve()
    ids = check_artifacts(root, runtime)
    rng = random.Random(305)
    samples = []
    for i in range(rounds):
        pairs = [(mode, first) for mode in MODES for first in ORDERS]
        rng.shuffle(pairs)
        for mode, first in pairs:
            for rev in REVISIONS if (i + MODES.index(mode) + ORDERS.index(first)) % 2 == 0 else REVISIONS[::-1]:
                samples.append(dict(round=i, mode=mode, first=first, revision=rev,
                                    **sample(root / rev, runtime, mode, first)))
    return dict(sha256=ids, rounds=rounds, samples=samples)


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()), indent=2))
