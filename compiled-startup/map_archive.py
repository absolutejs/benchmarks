"""Build and verify the private diagnostic archive. Never publish the archive."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from crm_init_files import files
from private_maps import stack
from run import digest

PROBE = "rxjs/dist/cjs/internal/util/arrRemove.js.map"


def source_map(path):
    if path.suffix != ".map":
        return False
    try:
        value = json.loads(path.read_bytes())
    except (UnicodeError, ValueError):
        return False
    return (isinstance(value, dict) and value.get("version") == 3 and
            isinstance(value.get("sources"), list) and isinstance(value.get("mappings"), str))


def build(tree, binary, archive):
    names = {}
    with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as z:
        for key, path in sorted(files(tree).items()):
            if source_map(path):
                names[str(key)] = digest(path)
                z.write(path, str(key))
        if not names:
            raise ValueError("empty archive")
        manifest = dict(binary=digest(binary), maps=names)
        z.writestr("manifest.json", json.dumps(manifest, sort_keys=True))
    return digest(archive)


def verify(archive, expected, binary):
    if digest(archive) != expected:
        raise ValueError("wrong archive")
    with zipfile.ZipFile(archive) as z:
        info = json.loads(z.read("manifest.json"))
        if digest(binary) != info["binary"]:
            raise ValueError("wrong executable")
        names = info["maps"]
        if sorted(z.namelist()) != sorted([*names, "manifest.json"]):
            raise ValueError("unexpected members")
        for key, sha in names.items():
            if Path(key).is_absolute() or ".." in Path(key).parts or not key.endswith(".map"):
                raise ValueError("unsafe member")
            if hashlib.sha256(z.read(key)).hexdigest() != sha:
                raise ValueError("incorrect bytes")
    return names


def original(archive, frame):
    if frame[0] != "js":
        raise ValueError(frame)
    with zipfile.ZipFile(archive) as z:
        payload = z.read(PROBE)
    code = """
    const {SourceMap} = require('node:module');
    const map = new SourceMap(JSON.parse(require('node:fs').readFileSync(0)));
    const entry = map.findEntry(+process.argv[1]-1, +process.argv[2]-1);
    console.log(JSON.stringify([entry.originalSource, entry.originalLine+1, entry.originalColumn+1]));
    """
    source, line, column = json.loads(subprocess.check_output(
        ["node", "-e", code, str(frame[1]), str(frame[2])], input=payload))
    if not source.endswith("/src/internal/util/arrRemove.ts") or line != 8:
        raise ValueError((source, line, column))
    return ["ts", line, column]


def inventory(folder):
    return {str(k): digest(v) for k,v in files(folder).items()}


def run(root, output):
    output.mkdir(mode=0o700)
    binary = root/"private/jit/site"
    archive = output/"maps.zip"
    tree = root/"private/tree/dist/node_modules"
    expected = build(tree, binary, archive)
    names = verify(archive, expected, binary)
    baseline = inventory(root/"full/tree/dist/node_modules")
    if baseline != inventory(tree):
        raise ValueError("build trees differ")
    result = dict(archive_sha256=expected, archive_bytes=archive.stat().st_size,
                  binary=digest(binary), removed=len(names), kept=len(baseline)-len(names),
                  removed_bytes=sum((tree/k).stat().st_size for k in names))
    for variant in ("full", "private"):
        with tempfile.TemporaryDirectory() as tmp:
            result[variant] = stack(root/variant, tmp)
            deps, = Path(tmp).glob("absolutejs-compiled-runtime-*/node_modules")
            actual = inventory(deps)
            if variant == "full":
                if actual != baseline:
                    raise ValueError("full extraction mismatch")
            else:
                if names.keys() & actual.keys() or actual | names != baseline:
                    raise ValueError("private extraction mismatch")
                result["offline"] = original(archive, result["private"])
                with zipfile.ZipFile(archive) as z:
                    for key in names:
                        dest = deps/key
                        dest.parent.mkdir(exist_ok=True, parents=True)
                        dest.write_bytes(z.read(key))
                if inventory(deps) != baseline:
                    raise ValueError("restoration mismatch")
                result["restored"] = stack(root/variant, tmp)
                if result["restored"] != result["full"]:
                    raise ValueError(result)
    (output/"checks.json").write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    os.umask(0o077)
    print(json.dumps(run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()), indent=2))
