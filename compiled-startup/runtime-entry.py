"""Measure verified Linux executables, with identical mixed site sources."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

from run import digest, measure
from jit_compare import inventory


def describe(path):
    server = path/"site/build/server.js"
    content = server.read_bytes()
    end = content.rindex(b"\n//# sourceMappingURL=data:application/json;base64,")
    text = content[:end].decode()
    return dict(executable=(path/"jit").stat().st_size, sha256=digest(path/"jit"),
                server=len(content), before_final_map=end, angular_aot=text.count("aot/perform-compilation"),
                angular_vendor=text.count("vendor/angular-client"),
                angular_jit="compileAngularFileJIT =" in text)


def main():
    root = Path(sys.argv[1]).resolve()
    versions = ("before", "after")
    if digest(root/"before/inputs") != digest(root/"after/inputs"):
        raise ValueError("mixed site inputs differ")
    builds = {v: describe(root/v) for v in versions}
    if builds["after"]["angular_aot"] or builds["after"]["angular_vendor"]:
        raise ValueError("build code present in server")
    rows = []
    for index in range(6):
        for version in versions if index % 2 == 0 else versions[::-1]:
            with tempfile.TemporaryDirectory() as work:
                for state in ("fresh", "restart"):
                    sample = measure("mixed", "jit", [root/version/"jit"], work)
                    rows.append(dict(sample, cache=state, version=version, iteration=index))
                if index == 5:
                    marker, = Path(work).glob("absolutejs-compiled-runtime-*/.ready")
                    builds[version]["tree"] = inventory(marker.parent, root/version/"site/build")
    print(json.dumps(dict(bun=digest(Path(shutil.which("bun"))),
                          cpus=sorted(os.sched_getaffinity(0)), builds=builds, samples=rows), indent=2))


if __name__ == "__main__":
    main()
