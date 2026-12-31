"""Modify only the disposable CLI that constructs the two benchmark executables."""
from pathlib import Path
import sys

from crm_init_probe import instrument
from instrument import replace


def patch(root):
    instrument(root)
    compiler, = (root/"node_modules/@absolutejs/absolute/dist/cli").glob("compile-*.js")
    token = "const allFiles = collectFiles(distDir);"
    replace(compiler, token, r"""
    const allFiles = collectFiles(distDir).filter(file => {
        if (process.env.CRM_MAP_VARIANT !== "private" || !file.endsWith(".map")) return true;
        const name = relative6(distDir, file).replaceAll("\\", "/");
        if (!name.startsWith("node_modules/")) return true;
        try {
            const map = JSON.parse(readFileSync4(file, "utf8"));
            return !(map.version === 3 && Array.isArray(map.sources) && typeof map.mappings === "string");
        } catch { return true; }
    });""")
    token = "const runtimeServer = mod.server"
    replace(compiler, token, """
    if (process.env.CRM_MAP_STACK === "1") {
        const filename = join(runtimeDir, "node_modules/rxjs/dist/cjs/internal/util/arrRemove.js");
        const loaded = await import(pathToFileURL(filename).href);
        try { loaded.arrRemove({}, 0); }
        catch (error) { console.error("CRM_STACK", JSON.stringify(String(error.stack))); }
        const data = JSON.parse(readFileSync(join(runtimeDir, "node_modules/rxjs/package.json"), "utf8"));
        console.error("CRM_ASSET", data.name, data.version);
    }
    """ + token)


if __name__ == "__main__":
    patch(Path(sys.argv[1]))
