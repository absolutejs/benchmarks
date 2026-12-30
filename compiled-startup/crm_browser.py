"""Run each server in an empty home and validate the client-side lead workflow."""
from pathlib import Path
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

from crm_launch import command, MODES

root = Path(sys.argv[1]).resolve()
app = Path(sys.argv[2]).resolve()
script = Path(__file__).resolve().with_name("crm-browser.mjs")
failed = []
probe_args = []
if sys.argv[3:] == ["--aot-pair"]:
    MODES = ("aot", "shared")
elif sys.argv[3:]:
    if sys.argv[3:] != ["--vendor-probe"]:
        sys.exit("unknown option")
    graph, = (root/"jit-tree/dist/_absolute/assets").iterdir()
    probe_args = ["vendor-probe", graph.name]
for mode in (("shared",) if probe_args else MODES):
    with tempfile.TemporaryDirectory() as cwd, socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()
        base = f"http://127.0.0.1:{port}"
        env = dict(os.environ, HOME=cwd, TMPDIR=cwd, PORT=str(port), TELEMETRY_OFF="1", NODE_ENV="production")
        print("Testing", "vendor-probe" if probe_args else mode, flush=True)
        proc = subprocess.Popen(command(root, mode), cwd=cwd, env=env)
        try:
            deadline = time.monotonic()+60
            while True:
                try:
                    with urllib.request.urlopen(base+"/api/recent-contacts", timeout=20) as r:
                        if r.status != 200:
                            raise ValueError("bad status")
                        break
                except urllib.error.URLError:
                    if proc.poll() is not None or time.monotonic() > deadline:
                        raise
                    time.sleep(.1)
            if subprocess.run(["node", script, app, base, *probe_args], timeout=180).returncode:
                failed.append(mode)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
if failed:
    sys.exit("Failed modes: "+", ".join(failed))
