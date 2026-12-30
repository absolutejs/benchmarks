"""Run inside a private loopback network. Each child has an isolated mount and PID namespace."""
import hashlib
import http.client
import json
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time

root = Path(sys.argv[1]).resolve()
runtime = Path(sys.argv[2]).resolve()
lib = Path("/lib/x86_64-linux-gnu")
libraries = ["libc.so.6","ld-linux-x86-64.so.2","libpthread.so.0","libdl.so.2","libm.so.6",
             "libgcc_s.so.1"]
routes = ["runtime-file","addon","total","empty","images","process","recover","square","env"]


pages = {"/":"GOOD_PAGE","/default":"DEFAULT_PAGE","/lower":"LOWER_PAGE",
         "/multi":"MULTI_PAGE","/style.css":"rgb(12, 119, 92)"}


def launch(mode, scratch, case):
    cmd = ["bwrap","--die-with-parent","--unshare-pid","--proc","/proc","--dev","/dev",
           "--dir","/site","--dir","/tmp","--symlink","lib/x86_64-linux-gnu","/lib64"]
    for name in libraries:
        if case=="no-gcc" and name=="libgcc_s.so.1":
            continue
        cmd += ["--ro-bind",str((lib/name).resolve()),str(lib/name)]
    if mode == "shared":
        cmd += ["--ro-bind",str(runtime),"/site/runtime","--ro-bind",str(root/"aot.aot"),"/site/program"]
        entry = ["/site/runtime","--aot-program-file","/site/program"]
    else:
        cmd += ["--ro-bind",str(root/mode),"/site/server"]
        entry = ["/site/server"]
    cmd += ["--ro-bind" if case in ("sealed","no-tmp") else "--bind",str(scratch),"/tmp"]
    cmd += ["--remount-ro","/","--chdir","/site","--",*entry]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port = sock.getsockname()[1]
    env = dict(PATH="/nonexistent",HOME="/empty",TMPDIR="/tmp",PORT=str(port),
               TELEMETRY_OFF="1",NODE_ENV="production",COMPILE_ACCEPTANCE_SECRET="fixture")
    if case=="archive":
        env["ABSOLUTE_ASSET_ARCHIVE_DIR"]="/tmp/archive"
    log = root / (mode+"-"+case+".log")
    results = {}
    with log.open("w") as stream:
        proc = subprocess.Popen(cmd, env=env, executable="/usr/bin/bwrap",stdout=stream,stderr=stream)
        try:
            deadline = time.monotonic()+12
            while proc.poll() is None:
                try:
                    with socket.create_connection(("127.0.0.1",port), timeout=1):
                        break
                except ConnectionRefusedError:
                    if time.monotonic()>deadline:
                        raise TimeoutError(mode)
                    time.sleep(.05)
            if proc.poll() is None:
                for route in [*routes,*pages]:
                    client = http.client.HTTPConnection("127.0.0.1",port,timeout=12)
                    try:
                        client.request("GET",route if route in pages else "/api/"+route)
                        reply=client.getresponse()
                        body=reply.read().decode()
                        results[route]=[reply.status,body]
                    except (OSError,http.client.HTTPException) as exc:
                        results[route]=[0,type(exc).__name__]
                    finally:
                        client.close()
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
    text=log.read_text()
    return dict(code=proc.returncode,results=results,retention_warning="Client asset retention unavailable" in text,
                drift=text.count("differs from the AOT build"),compute_rejected="Compute artifact mismatch" in text,
                storage_error="EROFS" in text and "mkdtemp" in text,missing_gcc="libgcc_s" in text)


def digest(file):
    with file.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def elf(file):
    info = subprocess.check_output(["readelf","-d",file],text=True)
    return dict(bytes=file.stat().st_size,needed=sorted(re.findall(r"\(NEEDED\).*?\[(.*?)\]",info)),
                origin="$ORIGIN" in info)


def inventory(folder):
    tree, = folder.glob("absolutejs-compiled-runtime-*")
    files = [p for p in tree.rglob("*") if p.is_file()]
    compute = tree / ".absolute-compute/server"
    manifest = json.loads((tree / "absolute-runtime.json").read_text())["compute"]
    if not all(digest(compute / name)==pin for name,pin in manifest.items()):
        raise ValueError("extracted Compute manifest mismatch")
    addon, = folder.glob("*.node")
    groups = {}
    for path in files:
        name = path.relative_to(tree).parts[0]
        group = name if name in ("node_modules",".absolute-compute","server.js") else "other"
        row = groups.setdefault(group, dict(files=0,bytes=0))
        row["bytes"] += path.stat().st_size
        row["files"] += 1
    native = {"/".join(p.parts[-2:]):elf(p) for p in files if ".so" in p.name and compute in p.parents}
    return dict(groups=groups,compute_entries=len(manifest),native=native,addon=elf(addon),
                ready=(tree/".ready").exists(),private=tree.stat().st_mode & 0o077 == 0)


expected = dict(addon={"answer":42},total={"ok":True,"value":{"name":"sum","total":42}},
                empty={"ok":False,"error":{"kind":"Empty"}},images=13,
                process={"units":"42 m","segmentCount":2,"square":36,"separate":True},
                recover={"code":"EXIT"},square={"square":49,"worker":True},env={"secret":"fixture"})


def assess(case, record):
    results = record.pop("results")
    code = record.pop("code")
    record["http_checks"] = len(results)
    record["failed_routes"] = [name for name, (status, _) in results.items() if status != 200]
    if not results:
        record["startup_exit"] = code
    if case in ("missing","no-tmp"):
        key = "compute_rejected" if case=="missing" else "storage_error"
        return not results and code==1 and record[key]
    if set(results)!=set(routes+list(pages)) or record["retention_warning"] != (case!="archive"):
        return False
    for name,(status,body) in results.items():
        if case=="no-gcc" and name in ("total","empty","images"):
            if status!=500 or not record["missing_gcc"]:
                return False
        elif status!=200:
            return False
        elif name in pages:
            if pages[name] not in body:
                return False
        elif name=="runtime-file":
            if body.strip()!="RUNTIME_FILE_READY":
                return False
        elif json.loads(body)!=expected[name]:
            return False
    return True


def audit(mode):
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        base=Path(tmp)
        cache=base/"cold"
        cases={}
        for case in ("cold","warm","sealed","no-gcc","no-tmp","archive","missing"):
            folder=cache if case in ("warm","sealed","missing") else base/case
            folder.mkdir(exist_ok=True)
            if case=="missing":
                sibling,=folder.rglob("libmultiply.so.1")
                sibling.unlink()
            data=launch(mode,folder,case)
            if not assess(case,data):
                raise RuntimeError(f"{mode} {case}: inspect local fixture log")
            if case=="archive" and not any(p.is_file() for p in (folder/"archive").rglob("*")):
                raise RuntimeError("archive override did not retain client assets")
            if (static or require_replay) and data["drift"]:
                raise ValueError(f"{mode} {case}: route capture unexpectedly fell back")
            cases[case]=data
            if case=="cold":
                sizes=inventory(folder)
                if not sizes["private"] or not sizes["ready"] or sizes["compute_entries"]!=9:
                    raise ValueError("unexpected extracted runtime")
                if ("node_modules" in sizes["groups"]) != (mode=="jit"):
                    raise ValueError("unexpected dependency extraction")
                if len(sizes["native"])!=4:
                    raise ValueError("unexpected native inventory")
            if case=="sealed" and inventory(folder)!=sizes:
                raise ValueError("sealed runtime changed")
    return dict(mode=mode,inventory=sizes,cases=cases)


if __name__=="__main__":
    if {name for _,name in socket.if_nameindex()}!={"lo"}:
        sys.exit("Run inside an isolated loopback-only network")
    static = "--static" in sys.argv[3:]
    require_replay = "--require-replay" in sys.argv[3:]
    modes = ("aot","shared") if static else ("jit","aot","shared")
    binaries = [root/"aot",runtime] if static else [root/"jit",root/"aot",runtime]
    manifest=json.loads((root/"aot.aot.json").read_text())
    for name,file in [("runtime",runtime),("standalone",root/"aot"),("shared",root/"aot.aot")]:
        if digest(file)!=manifest[name]["sha256"]:
            sys.exit("unexpected local artifact digest: "+name)
    report=dict(static_routes_all=static,executables={p.name:elf(p) for p in binaries},
                shared_bytes=(root/"aot.aot").stat().st_size,
                results=[audit(mode) for mode in modes])
    print(json.dumps(report, indent=2))
