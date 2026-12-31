#!/usr/bin/env bash
# Only in the disposable first-burst.sh directory, after the primary builds.
set -euo pipefail
test -d template
test -f after1/site.aot.json
test ! -e crm
mkdir probe
cp -a template crm
cp -a modules crm/node_modules
cd crm
python3 - <<'PY'
from pathlib import Path

target = 'publicPage ??= publicPagePolicy(app, recordRequestRoute);'
replacement = """
      if (!publicPage) {
        publicPage = publicPagePolicy(app, recordRequestRoute);
        const sync = process.env.CRM_PROBE_GC === "sync";
        if (sync) Bun.gc(true);
        console.error("crm-first-policy=" + (sync ? "sync" : "auto"));
      }"""
for name in ("index", "production", "build"):
    path = Path("node_modules/@absolutejs/absolute/dist") / (name + ".js")
    text = path.read_text()
    if text.count(target) != 1:
        raise ValueError(path)
    path.write_text(text.replace(target, replacement))
PY
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
bun node_modules/@absolutejs/absolute/dist/cli/index.js compile src/backend/server.ts \
    --outdir dist --outfile ../probe/site --jit >../probe/build.log 2>&1
for page in html htmx; do
    test -s "dist/_prerendered/$page.html"
    test ! -e "dist/_prerendered/$page.guarded"
done
