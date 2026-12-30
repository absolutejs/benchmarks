"""Create an isolated instrumented compiler with one mkdir promise per directory."""
from pathlib import Path
import sys
import shutil
from instrument import replace


def directories(source, target):
    shutil.copytree(source, target)
    compiler, = (target/"cli").glob("compile-*.js")
    replace(compiler, "let nextFile = 0;", """let nextFile = 0;
    const directories = new Map();""")
    replace(compiler, "await mkdir(dirname(target), { recursive: true });",
            """const folder = dirname(target);
            let pending = directories.get(folder);
            if (!pending) {
                pending = mkdir(folder, { recursive: true });
                directories.set(folder, pending);
            }
            await pending;""")


if __name__ == "__main__":
    directories(Path(sys.argv[1]), Path(sys.argv[2]))
