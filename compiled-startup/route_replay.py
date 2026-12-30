"""Verify the CRM prebundle reaches Elysia replay in a disposable copy."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from crm_load import WORK


def replay(tree):
    dist = tree/"dist"
    source = (dist/"server.js").read_text().rsplit("\n//# sourceMappingURL=",1)[0]
    anchor = "const compiled = reconstructed.f(handler, ...params);"
    if source.count(anchor) != 1:
        raise ValueError("check the pinned Elysia replay implementation")
    source = source.replace(anchor, anchor+'\n  if (method==="GET") console.log("REPLAY "+path);')
    routes = WORK["api"][1]+WORK["ssr"][1]
    source += """
for (const path of %s) {
    const res = await server.handle(new Request("http://localhost"+path));
    await res.arrayBuffer();
    if (res.status !== 200) throw Error("failed request "+path);
}
process.exit(0);
""" % json.dumps(routes)
    env = dict(os.environ, NODE_ENV="production", ABSOLUTE_COMPILED_RUNTIME="1",
               TELEMETRY_OFF="1", ABSOLUTE_CONFIG=str(tree/"absolute.config.ts"),
               ABSOLUTE_BUILD_DIR=str(dist))
    with tempfile.NamedTemporaryFile(dir=dist,suffix=".js") as tmp:
        copy = Path(tmp.name)
        copy.write_text(source)
        result = subprocess.run(["bun",copy], cwd=tree, env=env, check=True,
                                text=True, stdout=subprocess.PIPE, timeout=60)
    found = {s[7:] for s in result.stdout.splitlines() if s.startswith("REPLAY ")}
    if not set(routes) <= found:
        raise ValueError(f"missing captured routes: {set(routes)-found}")
    return routes


if __name__ == "__main__":
    print(json.dumps(replay(Path(sys.argv[1]).resolve())))
