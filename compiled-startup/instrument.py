"""Create a separate CLI for phase measurements. Never edit the installation."""
import shutil
import sys
from pathlib import Path


def replace(path, before, after):
    source = path.read_text()
    if source.count(before) != 1:
        raise ValueError(f"Expected exactly one {before} in {path}")
    path.write_text(source.replace(before, after))


def instrument(dist, target):
    shutil.copytree(dist, target)
    cli = target / "cli"
    compiler, = cli.glob("compile-*.js")
    launcher, = cli.glob("runAot-*.js")
    for path, point, label in [
        (compiler, "const { configPath, runtimeDir } = await materializeRuntimeFiles();", "extract"),
        (compiler, "const mod = await SERVER_MODULE(runtimeDir);", "import"),
        (launcher, 'await checkFile(executable, data.runtime.sha256, "runtime");', "runtime"),
        (launcher, 'await checkFile(program, data.shared.sha256, "program");', "program"),
        (launcher, 'const probe = Bun.spawnSync([', "probe"),
    ]:
        mark = f'console.error("ABS_PHASE {label}",performance.now());'
        replace(path, point, mark + point)
    for path, point, label in [
        (compiler, "const runtimeServer = mod.server", "loaded"),
        (launcher, "return { executable, program };", "verified"),
    ]:
        replace(path, point, f'console.error("ABS_PHASE {label}",performance.now());' + point)


if __name__ == "__main__":
    instrument(Path(sys.argv[1]), Path(sys.argv[2]))
