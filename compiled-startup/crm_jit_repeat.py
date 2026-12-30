"""Repeat unchanged builds on warmed project trees created by crm-warm.sh."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from crm_warm import VERSIONS, elapsed, check_page
from run import digest

PAIRS = 4


def main():
    root = Path(sys.argv[1]).resolve()
    crm = root/"crm"
    if crm.exists():
        raise ValueError("the original compile path must be available")
    expected = digest(root/"before/jit/edited/inputs")
    rows = []
    for iteration in range(PAIRS):
        for version in VERSIONS if iteration % 2 == 0 else VERSIONS[::-1]:
            build = root/version/"jit"
            output = build/f"repeat-{iteration}"
            output.mkdir()
            tree = build/"tree"
            tree.rename(crm)
            try:
                with (output/"inputs").open("wb") as stream:
                    subprocess.run(["bash","-o","pipefail","-c",
                                    "find src -type f -print0 | sort -z | xargs -0 sha256sum"],
                                   cwd=crm,stdout=stream,check=True)
                if digest(output/"inputs") != expected:
                    raise ValueError("warm sources differ")
                print(iteration,version,flush=True,file=sys.stderr)
                with (output/"log").open("wb") as log:
                    subprocess.run(["/usr/bin/time","-f","%e %M %U %S","-o",output/"cost",
                                    "bun","node_modules/@absolutejs/absolute/dist/cli/index.js",
                                    "compile","src/backend/server.ts","--outdir","dist",
                                    "--outfile",f"../{version}/jit/jit","--jit"],
                                   cwd=crm,check=True,stdout=log,stderr=subprocess.STDOUT)
                # Preserve the current output in place for the next rebuild.
                shutil.copyfile(build/"jit",output/"jit")
                (output/"jit").chmod(0o700)
            finally:
                crm.rename(tree)
            wall, peak, user, system = (output/"cost").read_text().split()
            log = (output/"log").read_text()
            rows.append(dict(iteration=iteration,version=version,seconds=float(wall),
                             peak_kib=int(peak),cpu_seconds=round(float(user)+float(system),2),
                             assets_seconds=elapsed(log,"Building assets"),
                             compile_seconds=elapsed(log,"Compiling standalone executable (JIT)"),
                             sha256=digest(output/"jit")))
    for row in rows:
        check_page([root/row["version"]/"jit"/f'repeat-{row["iteration"]}'/"jit"], True)
    print(json.dumps(dict(source=expected,builds=rows),indent=2))


if __name__ == "__main__":
    os.environ.update(TELEMETRY_OFF="1",ABSOLUTE_BUILD_WORKERS="2")
    main()
