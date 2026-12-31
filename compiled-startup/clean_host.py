"""Linux x86-64 CRM compatibility with a minimal read-only release."""
from contextlib import ExitStack, contextmanager
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

from first_burst import WORK, request
from map_compat import lead
from run import digest

LIBS = ["/lib64/ld-linux-x86-64.so.2"] + [
    "/lib/x86_64-linux-gnu/"+name for name in
    ("libc.so.6", "libm.so.6", "libdl.so.2", "libpthread.so.0")]


def command(root, mode, port, pin, scratch, frozen=False, native=False):
    args = ["bwrap","--unshare-user","--unshare-pid","--die-with-parent",
            "--clearenv","--proc","/proc","--dev","/dev","--dir","/tmp",
            "--dir","/empty","--chdir","/empty"]
    for name in LIBS:
        args += ["--ro-bind",name,name]
    if frozen:
        runtime, = (scratch/"tmp").glob("absolutejs-compiled-runtime-*")
    if scratch:
        args += ["--ro-bind" if frozen else "--bind",str(scratch/"tmp"),"/tmp",
                 "--bind",str(scratch/"assets"),"/assets",
                 "--setenv","ABSOLUTE_ASSET_ARCHIVE_DIR","/assets"]
    if frozen:
        args += ["--bind",str(scratch/"pages"),"/tmp/"+runtime.name+"/_prerendered"]
    if native:
        gcc = "/lib/x86_64-linux-gnu/libgcc_s.so.1"
        args += ["--ro-bind",gcc,gcc]
        args += ["--setenv","COMPILE_ACCEPTANCE_SECRET","beta-secret"]
    for key,value in dict(PORT=str(port), HOME="/empty", TMPDIR="/tmp",
                          TELEMETRY_OFF="1", NODE_ENV="production").items():
        args += ["--setenv",key,value]
    release = root/("native" if native else "release")
    stem = "compiled-server" if native else "site"
    if mode == "standalone":
        args += ["--ro-bind",str(release/stem),"/app/site"]
        cmd = ["/app/site"]
    elif mode == "shared":
        for name in (stem+".aot",stem+".aot.json"):
            args += ["--ro-bind",str(release/name),"/app/"+name]
        cli = root/"crm/node_modules/@absolutejs/absolute/dist/cli"
        args += ["--ro-bind",str(Path(shutil.which("bun")).resolve()),"/runtime/bun",
                 "--ro-bind",str(cli),"/runtime/cli"]
        cmd = ["/runtime/bun","--no-env-file","/runtime/cli/index.js","run-aot",
               "--runtime","/runtime/bun","--manifest","/app/"+stem+".aot.json","--sha256",pin]
    else:
        raise ValueError(mode)
    return args+["--remount-ro","/"]+cmd


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        return sock.getsockname()[1]


@contextmanager
def server(root, mode, pin, scratch, frozen=False, native=False):
    port = free_port()
    with tempfile.TemporaryFile() as log:
        p = subprocess.Popen(command(root,mode,port,pin,scratch,frozen,native), stdout=log,
                             stderr=log,start_new_session=True)
        try:
            yield p,port
        finally:
            if p.poll() is None:
                os.killpg(p.pid,signal.SIGTERM)
                try:
                    p.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
                    raise
            log.seek(0)
            output = log.read().decode(errors="replace")
            if sys.exc_info()[0]: print(output[-1000:],file=sys.stderr)
            if p.returncode not in (0,-15,143) or any(
                    term in output for term in ("Unhandled rejection", "Client asset retention unavailable",
                                                "EROFS", "Failed to load", "EACCES", "ENOTEMPTY")):
                raise RuntimeError(output[-1400:],p.returncode)


def ready(server):
    p,port = server
    deadline = time.monotonic()+20
    while True:
        if p.poll() is not None:
            raise RuntimeError("server exited")
        try:
            with socket.create_connection(("127.0.0.1",port),timeout=1):
                return
        except ConnectionRefusedError:
            if time.monotonic()>deadline:
                raise
            time.sleep(.02)


def exercise(server):
    p,port = server
    ready(server)
    client = http.client.HTTPConnection("127.0.0.1",port,timeout=20)
    try:
        for path in WORK["mixed"]:
            request(client,path,None)
    finally:
        client.close()
    lead(port)
    if p.poll() is not None:
        raise RuntimeError("unexpected shutdown")


def native_requests(server):
    p,port = server
    checks = {
        "/api/total": {"ok": True,"value":{"name":"sum","total":42}},
        "/api/empty": {"error":{"kind":"Empty"},"ok":False},
        "/api/images": 13,
        "/api/process": {"segmentCount":2,"separate":True,"square":36,"units":"42 m"},
        "/api/recover": {"code":"EXIT"},
        "/api/square": {"square":49,"worker":True},
        "/api/env": {"secret":"beta-secret"},
        "/api/runtime-file": "RUNTIME_FILE_READY",
        "/": "GOOD_PAGE", "/default": "DEFAULT_PAGE", "/lower": "LOWER_PAGE",
        "/multi": "MULTI_PAGE", "/style.css":"rgb(12, 119, 92)"
    }
    conn = http.client.HTTPConnection("127.0.0.1",port,timeout=20)
    try:
        for path,expected in checks.items():
            conn.request("GET",path)
            res = conn.getresponse()
            body = res.read()
            if res.status != 200 or not (expected.encode() in body if isinstance(expected,str)
                                         else json.loads(body)==expected):
                raise ValueError(path,res.status,body[:120])
    finally:
        conn.close()
    if p.poll() is not None:
        raise RuntimeError("server exited")


def probe(root,mode,pin,native=False):
    with tempfile.TemporaryDirectory() as state:
        scratch = Path(state)
        for name in ("tmp","assets"):
            (scratch/name).mkdir()
        results = []
        for stage in ("cold","reuse","frozen"):
            if stage == "frozen":
                shutil.copytree(runtime/"_prerendered",scratch/"pages")
            with ExitStack() as stack:
                servers = [stack.enter_context(server(root,mode,pin,scratch,stage=="frozen",native))
                           for _ in range(1 if native else 2)]
                for s in servers:
                    ready(s)
                with ThreadPoolExecutor(2) as pool:
                    list(pool.map(native_requests if native else exercise,servers))
            runtime, = (scratch/"tmp").glob("absolutejs-compiled-runtime-*")
            ready_file = (runtime/".ready").stat()
            stamp = ready_file.st_ino, ready_file.st_mtime_ns
            if stage == "cold":
                initial = stamp
            if stamp != initial:
                raise ValueError("runtime replaced")
            files = [f for f in runtime.rglob("*") if f.is_file()]
            assets = [f for f in (scratch/"assets").rglob("*") if f.is_file()]
            if not files or not assets:
                raise ValueError("missing runtime or archive")
            results.append(dict(stage=stage, processes=len(servers), files=len(files),
                                bytes=sum(f.stat().st_size for f in files), assets=len(assets)))
            print(mode,results[-1],file=sys.stderr)
        return results


def check_release(root,native):
    stem = "compiled-server" if native else "site"
    folder = root/("native" if native else "release")
    pin = (root/("native.pin" if native else "manifest.pin")).read_text().strip()
    manifest = folder/(stem+".aot.json")
    if digest(manifest) != pin:
        raise ValueError("manifest changed")
    data = json.loads(manifest.read_text())
    if (data["schemaVersion"] != 2 or data["mode"] != "aot"
            or data["runtime"]["sha256"] != digest(Path(shutil.which("bun")))):
        raise ValueError("unexpected runtime")
    for key,name in (("standalone",stem),("shared",stem+".aot")):
        if data[key]["file"] != name or digest(folder/name) != data[key]["sha256"]:
            raise ValueError("artifact mismatch")
    return pin,data


def rejection(root,pin):
    with tempfile.TemporaryDirectory() as state:
        scratch = Path(state)
        (scratch/"tmp").mkdir()
        (scratch/"assets").mkdir()
        with server(root,"shared",pin,scratch) as active:
            ready(active)
            def health():
                conn = http.client.HTTPConnection("127.0.0.1",active[1],timeout=20)
                try:
                    request(conn,"/react",None)
                finally:
                    conn.close()
            health()
            for kind in ("manifest","program"):
                cmd = command(root,"shared",free_port(),"0"*64 if kind=="manifest" else pin,scratch)
                if kind=="program":
                    # Present an invalid program without changing the live release.
                    cmd[cmd.index(str(root/"release/site.aot"))] = str(root/"manifest.pin")
                result = subprocess.run(cmd,capture_output=True,timeout=10)
                if result.returncode != 1 or f"AOT {kind} SHA-256 mismatch" not in result.stderr.decode():
                    raise RuntimeError(kind,result.returncode,result.stderr[-300:])
                health()
    return ["manifest","program"]


def run(root):
    report = {}
    for native in (False,True):
        pin,manifest = check_release(root,native)
        row = dict(manifest=manifest,pin=pin)
        for mode in ("standalone","shared"):
            row[mode] = probe(root,mode,pin,native)
        if not native:
            row["rejected"] = rejection(root,pin)
        report["native" if native else "crm"] = row
    return report


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()),indent=2))
