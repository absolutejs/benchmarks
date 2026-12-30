"""Prove prerender and a relocated worker library run without the project."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from crm_launch import command


def check(run, mode):
    content = "updated" if run in ("page", "timed", "timed-repeat") else "first"
    answer = 50 if run not in ("initial", "repeat") else 49
    with tempfile.TemporaryDirectory() as cwd, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        env = dict(os.environ, PORT=str(port), HOME=cwd, TMPDIR=cwd, NODE_ENV="production")
        env.pop("PAGE_DATA", None)
        proc = subprocess.Popen(command(Path("output").resolve(), mode), env=env, cwd=cwd)
        try:
            deadline = time.monotonic()+30
            while True:
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=1):
                        break
                except ConnectionRefusedError:
                    if proc.poll() is not None or time.monotonic() > deadline:
                        raise
                    time.sleep(.025)
            def get(path):
                with urlopen(f"http://127.0.0.1:{port}{path}", timeout=15) as response:
                    return response.read().decode()
            if "home "+content not in get("/") or "nested "+content not in get("/docs/detail"):
                raise ValueError("missing prerendered HTML")
            if json.loads(get("/api/native")) != {"answer": answer}:
                raise ValueError("stale native dependency")
            print(run, mode, content, answer, "passed", flush=True)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


if __name__ == "__main__":
    for mode in ("aot", "shared"):
        check(sys.argv[1], mode)
