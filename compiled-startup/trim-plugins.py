"""Run in the isolated absolutejs checkout with its verified package dist."""
from pathlib import Path
from http.client import RemoteDisconnected
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

HERE = Path(__file__).resolve().parent
ROOT = Path.cwd()
BUN = Path(shutil.which("bun")).resolve()
API = (HERE/"trim-apis.mjs").read_text()
EXPECTED = {"ready": "plugin-ready", "vm": "42", "http2": "6", "segments": "2",
            "names": "United States", "units": "42 m"}
CONFIG = """
import {defineConfig} from '@absolutejs/absolute';
export default defineConfig({
    buildDirectory:'./build', htmlDirectory:'./html',
    compile:{elysiaAot:true, plugins:[{name:'test-adapter', setup(builder){
        builder.onLoad({filter:/adapter[.]ts$/}, () => ({loader:'js', contents: SOURCE}));
    }}]}
});
"""
SERVER = """
import {Elysia} from 'elysia';
import {prepare, networking} from '@absolutejs/absolute';
import {probe} from './adapter';
const {absolutejs} = await prepare();
const app = new Elysia().use(absolutejs).get('/probe/:name', async ({params})=>{
    try { return await probe(params.name); }
    catch (e) { return 'error:' + (e.code ?? e.name); }
});
export const server = networking(app);
"""
LATE = """
export async function probe(name) {
    const mod = await import(process.env.TEST_PLUGIN);
    return mod.probe(name);
}
"""


def launch(folder, shared):
    run = folder/("shared" if shared else "standalone")
    run.mkdir(exist_ok=True)
    binary = run/"site"
    shutil.copy2(folder/("site.aot" if shared else "site"), binary)
    module = run/"late.mjs"
    module.write_text(API)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    cmd = [BUN, "--aot-program-file", binary] if shared else [binary]
    env = dict(PATH="/usr/bin:/bin", HOME=str(run), TMPDIR=str(run), PORT=str(port),
               TEST_PLUGIN=str(module), TELEMETRY_OFF="1", NODE_ENV="production")
    values = {}
    with (run/"server.log").open("w") as log:
        server = subprocess.Popen(cmd, cwd=run, env=env, stdout=log, stderr=log)
        try:
            deadline = time.monotonic()+30
            for name in EXPECTED:
                while True:
                    try:
                        url = f"http://127.0.0.1:{port}/probe/{name}"
                        with urllib.request.urlopen(url, timeout=5) as response:
                            values[name] = response.read().decode()
                        break
                    except RemoteDisconnected:
                        # Unit formatting runs last. Some trimmed builds terminate here.
                        code = server.wait(timeout=5)
                        diagnostic = (run/"server.log").read_text()
                        if name != "units" or code != 70 or "--trim removed units" not in diagnostic:
                            raise
                        values[name] = "exit:70:removed-units"
                        break
                    except urllib.error.URLError:
                        if name != "ready" or server.poll() is not None or time.monotonic()>deadline:
                            raise
                        time.sleep(.1)
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
    return values


def test_variant(work, mode):
    folder = work/mode
    src = folder/"src"
    (src/"html/pages").mkdir(parents=True)
    (src/"html/pages/Home.html").write_text("<html><body>home</body></html>")
    (src/"node_modules").symlink_to(ROOT/"node_modules")
    (src/"package.json").write_text('{"private":true,"type":"module"}')
    (src/"adapter.ts").write_text("export function probe(){return 'plugin-missing'}")
    (src/"server.ts").write_text(SERVER)
    contents = API if mode == "bundled" else LATE
    (src/"absolute.config.ts").write_text(CONFIG.replace("SOURCE", json.dumps(contents)))
    preload = [] if mode == "default" else ["--preload", HERE/"trim-native.js"]
    cmd = [BUN, *preload, ROOT/"dist/cli/index.js", "compile", "server.ts",
           "--aot", "--outdir", "build", "--outfile", "../site"]
    env = dict(os.environ, TRIM_CASE=mode)
    with (folder/"build.log").open("w") as log:
        subprocess.run(cmd, cwd=src, env=env, stdout=log, stderr=log, check=True, timeout=420)
    removed = int((src/"trim-confirmed").read_text()) if preload and mode != "disk-control" else 0
    if preload and mode != "disk-control" and not removed:
        raise ValueError("missing trim evidence")
    shutil.rmtree(src)
    return dict(removed=removed, standalone=launch(folder, False), shared=launch(folder, True))


def validate(mode, result):
    expected = (dict.fromkeys(EXPECTED, "error:ERR_MODULE_NOT_FOUND")
                if mode in ("default", "late") else EXPECTED)
    return [f"{mode}/{fmt}/{key}" for fmt in ("standalone", "shared")
            for key, value in expected.items() if result[fmt][key] != value]


if __name__ == "__main__":
    work = Path(sys.argv[1]).resolve()
    work.mkdir(mode=0o700)
    failed = []
    for mode in ("default", "bundled", "late", "disk-control", "disk-trim", "disk-allow"):
        result = test_variant(work, mode)
        print(mode, json.dumps(result), flush=True)
        failed.extend(validate(mode, result))
    if failed:
        sys.exit("API mismatches: " + ", ".join(failed))
