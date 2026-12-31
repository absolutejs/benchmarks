"""Exercise actual PAAS edge routing over locally authenticated AOT fixtures."""
from contextlib import ExitStack, contextmanager
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import time
import hashlib
import http.client
import json
from pathlib import Path
import select
import shutil
import subprocess
import sys
import tempfile

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from clean_host import ready, server
from run import digest

PROJECT = "11111111-1111-4111-8111-111111111111"
REV = "20b53244513ab3f33af1e6cc249c1f677b41e679"
DOMAIN = b"local-paas-aot-fixture-v1\0"


def encode(data):
    return DOMAIN + json.dumps(data,sort_keys=True,separators=(",",":")).encode()


def record(folder,mode):
    app = folder/"crm"
    cli = app/"node_modules/@absolutejs/absolute/dist/cli"
    paths = sorted(p for p in cli.rglob("*") if p.is_file())
    launcher = hashlib.sha256(encode({str(p.relative_to(cli)):digest(p) for p in paths})).hexdigest()
    return dict(project=PROJECT, release=folder.name, environment="linux-local", mode=mode,
                source=digest(app/"server.ts"), config=digest(app/"absolute.config.ts"),
                lock=digest(app/"bun.lock"), launcher=launcher,
                runtime=digest(Path(shutil.which("bun"))),
                manifest=digest(folder/"release/site.aot.json"))


def authorize(folder,mode,expected,key,signature,*,identity=record):
    key.verify(signature,encode(expected))
    if expected != identity(folder,mode):
        raise ValueError("wrong deployment context")
    manifest = json.loads((folder/"release/site.aot.json").read_bytes())
    if manifest["runtime"]["sha256"] != expected["runtime"]:
        raise ValueError("runtime mismatch")
    for kind,name in (("standalone","site"),("shared","site.aot")):
        entry = manifest[kind]
        if entry["file"] != name or digest(folder/"release"/name) != entry["sha256"]:
            raise ValueError("artifact mismatch")
    return expected["manifest"]


def read(proc):
    if not select.select([proc.stdout],[],[],12)[0]:
        raise TimeoutError("local edge stalled")
    line = proc.stdout.readline()
    if not line:
        raise RuntimeError("local edge exited")
    return json.loads(line)


@contextmanager
def edge(paas,state):
    proc = subprocess.Popen([str(Path.home()/".bvm/versions/1.4.4/bun"),"--no-env-file",
                             str(paas/"paas_edge.ts"),str(state)],cwd=paas,
                            stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    def control(action,ports=None,fence=None):
        print(json.dumps(dict(action=action,ports=ports,fence=fence)),file=proc.stdin,flush=True)
        return read(proc)
    try:
        yield control,read(proc)["port"]
    finally:
        if proc.poll() is None:
            proc.stdin.close()
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
        if proc.returncode:
            raise RuntimeError("edge failed",proc.returncode)


def traffic(front,name,ports,n=8):
    seen = set()
    conn = http.client.HTTPConnection("127.0.0.1",front,timeout=10)
    try:
        for i in range(n):
            conn.request("GET","/version/"+str(i),headers={"Host":PROJECT+".apps.example.com"})
            response = conn.getresponse()
            body = response.read().decode()
            if response.status!=200 or body not in {f"{name}-{p}" for p in ports}:
                raise ValueError(name,response.status,body[:150])
            seen.add(body)
    finally:
        conn.close()
    if len(seen)!=len(ports):
        raise ValueError("replicas missing",seen)
    return n


def transition(front,blue,green,reverse,change):
    before,after = {f"blue-{p}" for p in blue},{f"green-{p}" for p in green}
    if reverse:
        before,after = after,before
    begun = Event()
    def poll():
        conn = http.client.HTTPConnection("127.0.0.1",front,timeout=5)
        bodies = []
        try:
            for i in range(48):
                conn.request("GET","/version/live",headers={"Host":PROJECT+".apps.example.com"})
                response = conn.getresponse()
                body = response.read().decode()
                if response.status!=200 or body not in before|after:
                    raise ValueError("cutover",response.status,body[:80])
                bodies.append(body)
                if i==5:
                    begun.set()
                time.sleep(.005)
        finally:
            conn.close()
        if bodies[0] not in before or bodies[-1] not in after:
            raise ValueError("transition did not span both releases")
        return len(bodies)
    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(poll)
        if not begun.wait(6):
            raise TimeoutError("edge did not serve initial requests")
        change()
        return future.result()


def trial(paas,apps,mode,*,identity=record,launcher=None,readiness=ready):
    signing = Ed25519PrivateKey.generate()
    key = signing.public_key()
    records = {color:identity(apps/color,mode) for color in ("blue","green")}
    signatures = {c:signing.sign(encode(r)) for c,r in records.items()}
    other_env = dict(records["green"],environment="other")
    other_sig = signing.sign(encode(other_env))
    substitutions = []
    if "image" in records["green"]:
        swapped = dict(records["green"],image=records["blue"]["image"])
        substitutions.append(("image-swap",swapped,key,signing.sign(encode(swapped))))
    del signing
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        root = Path(tmp)
        state = root/"edge.json"
        def start(color,scope):
            pin = authorize(apps/color,mode,records[color],key,signatures[color],identity=identity)
            if launcher is not None:
                return scope.enter_context(launcher(records[color],pin))
            scratch = root/color
            for directory in ("tmp","assets"):
                (scratch/directory).mkdir(parents=True,exist_ok=True)
            return scope.enter_context(server(apps/color,mode,pin,scratch))
        blue = start("blue",stack)
        readiness(blue)
        prior = [blue[1]]
        checks = {}
        with edge(paas,state) as (control,front):
            control("put",prior,1)
            checks["blue"] = traffic(front,"blue",prior)
            rejected = []
            for label,expected,verifier,sig in [
                ("wrong-key",records["green"],Ed25519PrivateKey.generate().public_key(),signatures["green"]),
                ("pin-change",dict(records["green"],manifest="0"*64),key,signatures["green"]),
                ("cross-release",records["blue"],key,signatures["blue"]),
                ("environment",other_env,key,other_sig),*substitutions]:
                try:
                    authorize(apps/"green",mode,expected,verifier,sig,identity=identity)
                except (InvalidSignature,ValueError):
                    rejected.append(label)
                else:
                    raise ValueError("invalid pin accepted",label)
                checks[label] = traffic(front,"blue",prior,1)
            a,b = stack.enter_context(ExitStack()),stack.enter_context(ExitStack())
            replicas = [start("green",a),start("green",b)]
            for s in replicas:
                readiness(s)
            ports = [s[1] for s in replicas]
            checks["cutover"] = transition(front,prior,ports,False,lambda:control("put",ports,2))
            checks["green"] = traffic(front,"green",ports)
            checks["rollback"] = transition(front,prior,ports,True,lambda:control("rollback"))
            checks["manual"] = traffic(front,"blue",prior)
            control("put",ports,3)
            checks["promote"] = traffic(front,"green",ports)
            a.close()
            for _ in range(3):
                status = control("probe")
            if status["healthy"] != ports[1:] or status["rollback"]:
                raise ValueError("failed to isolate replica",status)
            checks["survivor"] = traffic(front,"green",ports[1:])
            b.close()
            for _ in range(5):
                status = control("probe")
            if not status["rollback"] or status["healthy"]!=prior:
                raise ValueError("failed to roll back",status)
            checks["automatic"] = traffic(front,"blue",prior)
        with edge(paas,state) as (control,front):
            if not control("read")["rollback"]:
                raise ValueError("rollback not persisted")
            checks["restored"] = traffic(front,"blue",prior)
        return dict(rejected=rejected,checks=checks,releases=records,
                    fixture_public_key=key.public_bytes_raw().hex(),
                    signatures={name:s.hex() for name,s in signatures.items()})


if __name__ == "__main__":
    paas,apps = map(Path,sys.argv[1:])
    print(json.dumps(dict(revision=REV, results={m:trial(paas,apps,m)
          for m in ("standalone","shared")}),indent=2))
