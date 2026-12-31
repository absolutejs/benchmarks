"""Copy only the executable and test a CRM write plus a map-aware control."""
import http.client
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

from first_burst import API, launch, request
from map_archive import PROBE, verify
from private_maps import VARIANTS
from run import digest


def mapped_frame(path):
    code = """
    try { require(process.argv[1]).arrRemove({},0); }
    catch (err) { console.log(err.stack.split("\\n")[1]); }
    """
    log = subprocess.check_output(["node", "--enable-source-maps", "-e", code, str(path)], text=True)
    m = re.search(r"arrRemove\.(js|ts):(\d+):(\d+)", log)
    if not m:
        raise ValueError("no stack frame")
    return [m[1], int(m[2]), int(m[3])]


def lead(port):
    data = dict(firstName="Map", lastName="Check", email="maps@example.invalid")
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    try:
        request(client, "/htmx", None)
        client.request("POST", "/api/leads", json.dumps(data), {
            "Content-Type":"application/json", "Origin":f"http://127.0.0.1:{port}"})
        res = client.getresponse()
        saved = json.loads(res.read())
        if res.status != 200 or not saved.get("ok"):
            raise ValueError("submission failed")
        client.request("GET", API)
        res = client.getresponse()
        contacts = json.loads(res.read())["contacts"]
        if (res.status != 200 or len(contacts) != 1 or contacts[0]["id"] != saved["contact"]["id"]
                or contacts[0]["firstName"] != data["firstName"]):
            raise ValueError("readback failed")
    finally:
        client.close()


def run(root, proof):
    archive = root/"diagnostics/maps.zip"
    verify(archive, proof["archive_sha256"], root/"private/jit/site")
    result = {}
    for arm in VARIANTS:
        with tempfile.TemporaryDirectory() as work, tempfile.TemporaryDirectory() as tmp:
            dest = Path(work)/"jit/site"
            dest.parent.mkdir()
            shutil.copy2(root/arm/"jit/site", dest)
            result[arm] = digest(dest)
            with launch(Path(work), "jit", {}, runtime_tmp=tmp) as (_, port):
                lead(port)
            deps, = Path(tmp).glob("absolutejs-compiled-runtime-*/node_modules")
            path = deps/PROBE
            js = path.with_suffix("")
            result[arm+"_node"] = mapped_frame(js)
            if arm == "private":
                if path.exists():
                    raise ValueError("unexpected runtime map")
                with zipfile.ZipFile(archive) as z:
                    path.write_bytes(z.read(PROBE))
                result["restored_node"] = mapped_frame(js)
    if not (result["full_node"] == result["restored_node"] == proof["offline"]
            and result["private_node"] == proof["private"]):
        raise ValueError(result)
    return result


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve(), json.loads(Path(sys.argv[2]).read_text())), indent=2))
