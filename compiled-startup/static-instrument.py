"""Mark the boundaries of the two awaits in disposable package copies."""
from pathlib import Path
import sys

POINTS = [
    ("const staticFiles = await mountStaticPlugin", "mount"),
    ("const generatedAssetsRoot =", "mounted"),
    ("const precompressedFiles = await createPrecompressedPlugin", "compress"),
    ('recordStep("create static plugin"', "done"),
]


def instrument(path):
    source = path.read_text()
    for token, label in POINTS:
        if source.count(token) != 1:
            raise ValueError(f"expected one {token} in {path}")
        mark = f'console.error("ABS_PHASE {label}", performance.now());'
        source = source.replace(token, mark + token)
    path.write_text(source)


if __name__ == "__main__":
    for name in sys.argv[1:]:
        instrument(Path(name))
