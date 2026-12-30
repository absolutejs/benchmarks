"""Generate diagnostic copies only. Never patch production code or dependencies."""
import json
import os
from pathlib import Path
import subprocess

ROUTE = "/api/recent-contacts"


def replace_one(source, anchor, replacement):
    if source.count(anchor) != 1:
        raise ValueError(f"expected one anchor: {anchor}")
    return source.replace(anchor, replacement)


def prepare(root):
    version = json.loads((root/"node_modules/elysia/package.json").read_text())["version"]
    if version != "2.0.0-rc.13":
        raise ValueError(version)
    source = (root/"dispatch.js").read_text()
    anchor = "factory(handler, ...paramValues)"
    call = f'path === "{ROUTE}" ? shapeFactory(factory, fullAlias, code, handler, paramValues) : {anchor}'
    source = replace_one(source, anchor, call)
    source = replace_one(source, "const onRequests = requestHooks;",
                         'const onRequests = shapeHooks("request", requestHooks);')
    small = replace_one(source, "await probeBatch(100000);", "await probeBatch(2);")
    small = replace_one(small, "await probeBatch(60000);", "await probeBatch(2);")
    trace = """
function shapeHooks(key, hooks) { return hooks; }
function shapeFactory(factory, alias, code, handler, params) {
    console.log("CAPTURE "+JSON.stringify({alias, code}));
    return factory(handler, ...params);
}
"""
    (root/"capture.js").write_text(trace+small)
    env = dict(os.environ, ABSOLUTE_COMPILED_RUNTIME="1", TELEMETRY_OFF="1",
               ABSOLUTE_CONFIG=str(root/"dispatch-config.json"), NODE_ENV="production",
               ABSOLUTE_BUILD_DIR=str(root/"dist"), CRM_PROBE_PLUGIN="on",
               CRM_PROBE_DIRECT="app", CRM_PROBE_WRAPPED="0")
    env.pop("CRM_PROBE_OMIT", None)
    out = subprocess.check_output(["bun", "capture.js"], cwd=root, env=env, text=True)
    line, = [x for x in out.splitlines() if x.startswith("CAPTURE ")]
    spec = json.loads(line[8:])
    factory = "function shapeStatic(h,"+spec["alias"]+") { return "+spec["code"]+"\n}\n"
    prelude = "const shapeExpected="+json.dumps(spec)+";\n"+factory
    prelude += Path(__file__).with_name("dispatch-shape.js").read_text()
    source = replace_one(source, "...measuredBatch,", "...measuredBatch, shape: shapeReport(),")
    (root/"shape.js").write_text(prelude+"\n"+source)


if __name__ == "__main__":
    prepare(Path("controls").resolve())
