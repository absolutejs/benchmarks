"""Untimed Linux CRM deployment checks after CLI signature verification."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile

from crm_init_files import files
from first_burst import launch
from map_compat import lead
from run import digest
from signed_maps import BUILDS, VARIANTS, builds


def hashes(root):
    return {str(k): digest(v) for k,v in files(root).items()}


def archived(path):
    saved = {}
    with tarfile.open(path, "r:gz") as archive:
        for entry in archive:
            if entry.isdir():
                continue
            name = entry.name.removeprefix("node_modules/")
            if (not entry.isfile() or name == entry.name or name in saved
                    or not name.endswith(".map")):
                raise ValueError("unexpected map member")
            saved[name] = hashlib.file_digest(archive.extractfile(entry), "sha256").hexdigest()
    return saved


def check(root):
    list(builds(root))
    source = hashes(root/"0/full/tree/dist/node_modules")
    if not source:
        raise ValueError("missing build tree")
    results = []
    for i in range(BUILDS):
        for variant in VARIANTS:
            folder = root/str(i)/variant
            if hashes(folder/"tree/dist/node_modules") != source:
                raise ValueError("dependency inputs differ")
            with tempfile.TemporaryDirectory() as work, tempfile.TemporaryDirectory() as tmp:
                dest = Path(work)/"jit/site"
                dest.parent.mkdir()
                shutil.copy2(folder/"jit/site", dest)
                with launch(Path(work), "jit", {}, runtime_tmp=tmp) as (_, port):
                    lead(port)
                deps, = Path(tmp).glob("absolutejs-compiled-runtime-*/node_modules")
                runtime = hashes(deps)
            extra = archived(folder/"maps/dependency-maps.tar.gz") if variant == "private" else {}
            if runtime.keys() & extra.keys() or runtime | extra != source:
                raise ValueError("deployed and archived files differ from build")
            results.append(dict(pair=i, variant=variant, deployed=len(runtime), archived=len(extra)))
    return results


if __name__ == "__main__":
    print(json.dumps(check(Path(sys.argv[1]).resolve()), indent=2))
