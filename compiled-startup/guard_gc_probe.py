"""Instrument disposable package extracts only. Keep both original dispatch paths."""
from pathlib import Path
import sys

FIRST = "    const serveGuarded = (request, set, filePath, shareable) => {"
READ = "  app.routes.forEach(({ method, path, hooks }) => {"
POLICY = "      publicPage ??= publicPagePolicy(app, recordRequestRoute);"
PRELUDE = """
function guardMark(label, count = 0) {
  const {heapUsed, heapTotal, external} = process.memoryUsage();
  console.error("@guard " + [label, count, heapUsed, heapTotal, external, Bun.nanoseconds()].join(" ") + "@");
}
function guardRoutes(app) {
  guardMark("before");
  const routes = app.routes;
  guardMark("after", routes.length);
  return routes;
}
"""


def instrument(folder, revision):
    for name in ("index.js", "build.js", "production.js"):
        path = folder / name
        text = path.read_text()
        if revision == "old" and text.count(FIRST) != 1:
            raise ValueError(name)
        if revision == "fixed":
            if text.count(READ) != 1 or text.count(POLICY) != 1:
                raise ValueError("unexpected policy implementation")
            text = text.replace(READ, READ.replace("app.routes", "guardRoutes(app)"))
            text = text.replace(POLICY, """
      if (!publicPage) {
        publicPage = publicPagePolicy(app, recordRequestRoute);
        guardMark("policy");
        if (process.env.GUARD_GC === "async") Bun.gc(false);
        if (process.env.GUARD_GC === "sync") Bun.gc(true);
        guardMark("ready");
      }""")
        else:
            text = text.replace(FIRST, "    let measured = false;\n" + FIRST + """
      if (!measured && globalThis.__absoluteLiveApp) {
        measured = true;
        if (process.env.GUARD_GC === "read") guardRoutes(globalThis.__absoluteLiveApp);
        else { guardMark("before"); guardMark("after"); }
        guardMark("policy");
        guardMark("ready");
      }""")
        path.write_text(text + PRELUDE)


if __name__ == "__main__":
    instrument(Path(sys.argv[1]), sys.argv[2])
