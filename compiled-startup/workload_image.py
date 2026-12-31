"""Local Docker workload adapter for the PAAS edge drill. Never publishes images."""
from contextlib import contextmanager
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import time
from uuid import uuid4

from clean_host import free_port
from paas_aot import REV, record, trial
from run import digest

DOCKER = ["docker","--host","unix:///var/run/docker.sock"]
BASE = "sha256:d9b8c34d61a9b9a3c44cab883d7d2f2619d674966ab520186f799cf32e3e0377"
LIMITS = ["--pull=never","--read-only","--cap-drop=ALL","--security-opt=no-new-privileges",
          "--user=1001:1001","--memory=512m","--cpus=1","--pids-limit=512","--init",
          "--tmpfs","/tmp:rw,nosuid,nodev,exec,size=256m,mode=1777",
          "--tmpfs","/assets:rw,nosuid,nodev,noexec,size=32m,uid=1001,gid=1001,mode=0700"]


def docker(*args):
    return subprocess.check_output([*DOCKER,*args],text=True,timeout=40).strip()


def image_id(folder,mode):
    value = (folder/(mode+".id")).read_text().strip()
    if not re.fullmatch(r"sha256:[0-9a-f]{64}",value):
        raise ValueError("expected immutable local image ID")
    return value


def files(container,path):
    # Inspect a stopped container without running any image code or unpacking paths.
    found = {}
    with subprocess.Popen([*DOCKER,"cp",container+":"+path+"/.","-"],stdout=subprocess.PIPE) as cp:
        with tarfile.open(fileobj=cp.stdout,mode="r|") as archive:
            for entry in archive:
                if entry.isdir():
                    continue
                name = entry.name.removeprefix("./")
                if not entry.isfile() or name in found:
                    raise ValueError("unexpected image entry")
                found[name] = hashlib.file_digest(archive.extractfile(entry),"sha256").hexdigest()
        if cp.wait():
            raise RuntimeError("image inspection failed")
    return found


def inspect_image(folder,mode,image):
    base,info = json.loads(docker("image","inspect",BASE,image))
    layers = info["RootFS"]["Layers"]
    if (info["Id"]!=image or info["Architecture"]!="amd64" or info["Config"]["User"]!="1001:1001"
            or layers[:len(base["RootFS"]["Layers"])] != base["RootFS"]["Layers"]):
        raise ValueError("image configuration mismatch")
    names = ["site"] if mode=="standalone" else ["site.aot","site.aot.json"]
    expected = {n:digest(folder/"release"/n) for n in names}
    cid = docker("create","--network=none",*LIMITS,image)
    try:
        if files(cid,"/app")!=expected:
            raise ValueError("image payload mismatch")
        if mode=="shared":
            cli = folder/"crm/node_modules/@absolutejs/absolute/dist/cli"
            runtime = {"cli/"+f.name:digest(f) for f in cli.glob("*.js")}
            runtime["bun"] = record(folder,mode)["runtime"]
            if files(cid,"/runtime")!=runtime:
                raise ValueError("image launcher or runtime mismatch")
    finally:
        docker("rm",cid)
    return layers


def identity(folder,mode,images):
    return dict(record(folder,mode),image=images[mode,folder.name],base=BASE,
                environment="linux-local-docker",limits=LIMITS)


@contextmanager
def launch(approved,pin):
    name = "absolute-drill-"+uuid4().hex
    port = free_port()
    args = [*DOCKER,"run","--name",name,*LIMITS,"-p",f"127.0.0.1:{port}:{port}",
            "-e",f"PORT={port}",approved["image"]]
    if approved["mode"]=="shared":
        args.append(pin)
    with tempfile.TemporaryFile() as log:
        proc = subprocess.Popen(args,stdout=log,stderr=log)
        try:
            proc.expected_body = f"{approved['release']}-{port}"
            yield proc,port
        finally:
            if proc.poll() is None:
                docker("stop","--time=12",name)
            code = proc.wait(timeout=15)
            log.seek(0)
            output = log.read().decode(errors="replace")
            if sys.exc_info()[0]: print(output[-1000:],file=sys.stderr)
            if code != 125:
                docker("rm",name)
            if code not in (0,143) or "Failed to load" in output or "retention unavailable" in output:
                raise RuntimeError(code,output[-1000:])


def dynamic_ready(server):
    proc,port = server
    deadline = time.monotonic()+22
    while proc.poll() is None and time.monotonic()<deadline:
        client = http.client.HTTPConnection("127.0.0.1",port,timeout=2)
        try:
            client.request("GET","/version/ready")
            response = client.getresponse()
            body = response.read().decode()
            if response.status!=200 or body != proc.expected_body:
                raise ValueError("incorrect health response",response.status,body[:100])
            return
        except (OSError,http.client.HTTPException):
            time.sleep(.08)
        finally:
            client.close()
    raise TimeoutError("no healthy container")


def run(paas,apps):
    if os.environ.get("DOCKER_HOST","unix:///var/run/docker.sock")!="unix:///var/run/docker.sock":
        raise ValueError("local daemon required")
    colors = ("blue","green")
    modes = ("standalone","shared")
    images = {(m,c):image_id(apps/c,m) for c in colors for m in modes}
    layers = {mode:[inspect_image(apps/color,mode,images[mode,color]) for color in colors]
              for mode in modes}
    blue,green = layers["shared"]
    if blue[:-1]!=green[:-1] or blue[-1]==green[-1]:
        raise ValueError("shared runtime layers differ or releases match")
    def approved_identity(folder,mode):
        return identity(folder,mode,images)
    for (mode,color),image in images.items():
        docker("run","--rm","--network=none",*LIMITS,"--entrypoint","/bin/sh",image,
               "-ec",'test "$(id -u)" = 1001; grep -q " / / ro," /proc/self/mountinfo; '
                     'test ! -w /app; touch /tmp/test /assets/test')
        if mode=="shared":
            result = subprocess.run([*DOCKER,"run","--rm","--network=none",*LIMITS,
                                     image,"0"*64],capture_output=True,timeout=12)
            if result.returncode!=1 or b"AOT manifest SHA-256 mismatch" not in result.stderr:
                raise ValueError("incorrect manifest was not rejected",result.stderr[-150:])
    results = {mode:trial(paas,apps,mode,identity=approved_identity,launcher=launch,
                          readiness=dynamic_ready) for mode in layers}
    return dict(revision=REV,layers=layers,results=results)


if __name__=="__main__":
    print(json.dumps(run(*map(Path,sys.argv[1:])),indent=2))
