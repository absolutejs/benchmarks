"""Linux JIT public-route RSS snapshots. All memory values in KiB."""
import argparse
import http.client
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

from live_guard import PATHS, read, validate
from page_cost import REVISIONS, digest

CHECKPOINTS = (1, 92, 512, 2048, 4096)
IDLE = (1, 5)


def snapshot(pid):
    proc = Path(f"/proc/{pid}")
    values = {}
    for name, keys in (("smaps_rollup", ("Rss", "Anonymous", "Pss_Anon", "Pss_File", "Pss_Shmem",
                                         "Private_Dirty", "Private_Clean", "LazyFree", "Swap")),
                       ("status", ("VmRSS", "RssAnon", "RssFile", "RssShmem"))):
        lines = (proc / name).read_text().splitlines()
        fields = {line.split(":")[0]: int(line.split()[1]) for line in lines if line.endswith(" kB")}
        values.update({k: fields[k] for k in keys})
    return values


def sample(binary, paths, probe=None, early=False):
    command = [binary]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with tempfile.TemporaryDirectory() as work, tempfile.TemporaryFile() as log:
        env = dict(HOME=work, TMPDIR=work, PORT=str(port), NODE_ENV="production", TELEMETRY_OFF="1")
        if probe is not None:
            env["READ_ROUTES"] = str(int(probe))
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
            points = {"connected": snapshot(proc.pid)}
            checkpoints = CHECKPOINTS if probe is None else CHECKPOINTS[:3]
            if early:
                checkpoints = CHECKPOINTS[:2]
            for i in range(checkpoints[-1]):
                read(conn, paths[i % 2], "public")
                if i+1 in CHECKPOINTS:
                    points[str(i+1)] = snapshot(proc.pid)
            end = time.monotonic()
            for seconds in (IDLE if probe is None else ()):
                time.sleep(max(0, end+seconds-time.monotonic()))
                points[f"idle{seconds}"] = snapshot(proc.pid)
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
        validate("public", "jit", state, messages)
        if probe is not None:
            counts = [int(line.split(b"=")[1]) for line in messages.splitlines()
                      if line.startswith(b"route-probe=")]
            if len(counts) != 1 or (counts[0] < 131 if probe else counts[0] != 0):
                raise RuntimeError(messages[-500:])
            return points, counts[0]
        return points


def run(root, probe=False, early=False):
    revisions = ("control", "read") if probe else REVISIONS
    binaries = {rev: root / rev / "jit" for rev in (("old",) if probe else revisions)}
    rows = []
    for i in range(8):
        paths = PATHS[::-1] if i % 4 >= 2 else PATHS
        for rev in revisions[::-1] if i % 2 else revisions:
            row = dict(pair=i, first=paths[0], revision=rev)
            if probe:
                points, row["routes"] = sample(binaries["old"], paths, probe=rev == "read")
            else:
                points = sample(binaries[rev], paths, early=early)
            rows.append(dict(**row, points=points))
            print(i, rev, [point["Rss"] for point in points.values()], file=sys.stderr, flush=True)
    hashes = {"probe": digest(binaries["old"])} if probe else {k: digest(v) for k, v in binaries.items()}
    data = dict(sha256=hashes, rows=rows)
    if early:
        data["early"] = True
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--probe", action="store_true")
    mode.add_argument("--early", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(args.root.resolve(), args.probe, args.early), indent=2))
