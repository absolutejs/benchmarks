#!/usr/bin/env bash
# Run after api-dispatch.sh. Never modify or time the measured binaries here.
set -euo pipefail
cd controls
export NODE_ENV=production ABSOLUTE_BUILD_DIR="$PWD/dist" ABSOLUTE_CONFIG="$PWD/dispatch-config.json" ABSOLUTE_COMPILED_RUNTIME=1
unset CRM_PROBE_OMIT CRM_PROBE_DIRECT CRM_PROBE_PLUGIN CRM_PROBE_WRAPPED
python3 - <<'PY'
from pathlib import Path
source = Path("dispatch.js").read_text()
anchor = "\n  Capture.handler({"
if source.count(anchor) != 1:
    raise SystemExit("unexpected Elysia handler generator")
trace = """  if(path==="/api/recent-contacts") {
    const fields = ["c.query=", "c.headers=", "c.cookie=", "queueMicrotask(", "tee(", "obs("];
    console.log("ROUTE", JSON.stringify(Object.fromEntries(fields.map(k=>[k,code.includes(k)]))));
  }
"""
Path("trace.js").write_text(source.replace(anchor, "\n"+trace+anchor)
    .replace("await probeBatch(100000)", "await probeBatch(2)")
    .replace("await probeBatch(60000)", "await probeBatch(2)"))
PY
bun trace.js | grep '^ROUTE '
