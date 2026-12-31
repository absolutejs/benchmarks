"""Instrument a disposable extraction of the previous public-page baseline."""
from pathlib import Path
import sys

MARKER = "    const serveGuarded = (request, set, filePath, shareable) => {"
PROBE = """
    let measured = false;
""" + MARKER + """
      if (!measured && globalThis.__absoluteLiveApp) {
        measured = true;
        const count = process.env.READ_ROUTES === "1" ? globalThis.__absoluteLiveApp.routes.length : 0;
        console.error("route-probe=" + count);
      }"""


def instrument(folder):
    for name in ("production.js", "index.js", "build.js"):
        path = folder / name
        source = path.read_text()
        if source.count(MARKER) != 1 or "publicPagePolicy(" in source:
            raise ValueError("expected the previous package")
        path.write_text(source.replace(MARKER, PROBE))


if __name__ == "__main__":
    instrument(Path(sys.argv[1]))
