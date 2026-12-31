"""Insert one-shot diagnostics in disposable CRM and CLI copies."""
from pathlib import Path
import sys
from instrument import replace


def mark(label):
    return f'console.error("CRM_INIT {label}", Bun.nanoseconds());'


def instrument(root):
    server = root / "src/backend/server.ts"
    for token, label in [
        ("const DEMO_VENDOR:", "crm"),
        ("const crmRoutes = new Elysia()", "routes"),
        ("const { absolutejs, manifest } = await prepare();", "prepare"),
        ("const app = new Elysia();", "plugins"),
        ("const server = networking(app);", "network"),
        ("export type Server =", "registered"),
    ]:
        replace(server, token, mark(label) + token)
    dist = root / "node_modules/@absolutejs/absolute/dist"
    compiler, = (dist / "cli").glob("compile-*.js")
    for token, label in [
        ("const { configPath, runtimeDir } = await materializeRuntimeFiles();", "resolve"),
        ("const mod = await SERVER_MODULE(runtimeDir);", "import"),
        ("const runtimeServer = mod.server", "loaded"),
        ("return fetchHandler.bind(runtimeServer);", "bound"),
    ]:
        replace(compiler, token, mark(label) + token)
    # Preserve the Bun pragma on the first line.
    replace(compiler, "let nextFile = 0;", mark("extract") + "let nextFile = 0, inflateNs = 0;")
    for name, file in (("bytes", "file"), ("decoded", "input")):
        token = f"const {name} = gunzipSync(await {file}.arrayBuffer(), {{ maxOutputLength: originalBytes }});"
        replace(compiler, token, f"""const compressed = await {file}.arrayBuffer();
            const startInflate = Bun.nanoseconds();
            const {name} = gunzipSync(compressed, {{ maxOutputLength: originalBytes }});
            inflateNs += Bun.nanoseconds() - startInflate;""")
    token = 'for (const result of results) if (result.status === "rejected") throw result.reason;'
    replace(compiler, token, token + mark("written") + 'console.error("CRM_INFLATE", inflateNs);')
    token = 'const embeddedSkip = new Set(["_compile_entrypoint.ts", ...serverChunks]);'
    replace(compiler, token, """
    const profileEntry = join7(distDir, serverBundleName);
    const originalEntry = readFileSync(profileEntry, "utf8");
    if (originalEntry.startsWith("#!")) throw Error("unexpected shebang");
    if (!originalEntry.includes("CRM_INIT entry"))
      writeFileSync4(profileEntry, originalEntry.replace("var __create = Object.create;", 'console.error("CRM_INIT entry", Bun.nanoseconds());var __create = Object.create;'));
    """ + token)
    replace(compiler, "const runtimeFetch = await getRuntimeFetch();",
            mark("fetch") + "const runtimeFetch = await getRuntimeFetch();")
    replace(compiler, "if (runtimeFetch) return runtimeFetch(request);", """
        if (runtimeFetch) {
            console.error("CRM_INIT dispatch", Bun.nanoseconds());
            const result = await runtimeFetch(request);
            console.error("CRM_INIT response", Bun.nanoseconds());
            return result;
        }""")
    for name in ("index.js", "build.js", "production.js"):
        target = dist / name
        token = "publicPage ??= publicPagePolicy(app, recordRequestRoute);"
        replace(target, token, "if (!publicPage) {" + mark("inspect") + token + mark("policy") + "}")


if __name__ == "__main__":
    instrument(Path(sys.argv[1]))
