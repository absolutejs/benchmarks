import { Elysia } from "elysia";

const mode = process.argv[2];
const listen = { hostname: "127.0.0.1", port: 0 };
const respond = (id: string | undefined | null) => ({
  id: Number(id),
  ok: true,
});

async function serve() {
  if (mode === "bun")
    return Bun.serve({
      ...listen,
      fetch(request) {
        const url = new URL(request.url);
        if (request.method !== "GET" || url.pathname !== "/hello")
          return new Response(null, { status: 404 });
        return Response.json(respond(url.searchParams.get("id")));
      },
    });
  const app = new Elysia();
  if (mode !== "elysia") {
    const pkg =
      mode === "candidate" ? "@absolutejs/candidate" : "@absolutejs/absolute";
    const { prepare } = (await import(
      pkg
    )) as typeof import("@absolutejs/absolute");
    // Diagnostic only. Intercept registration in this disposable process,
    // restore the original method before listening, and require one match.
    const skip = mode?.startsWith("omit-")
      ? "absolutejs-" + mode.slice(5)
      : undefined;
    const use = Elysia.prototype.use;
    let omitted = 0;
    if (skip)
      Object.defineProperty(Elysia.prototype, "use", {
        configurable: true,
        writable: true,
        value: function (this: Elysia, ...args: unknown[]) {
          const plugin = args[0];
          if (
            this["~config"]?.name === "absolutejs-runtime" &&
            plugin instanceof Elysia &&
            plugin["~config"]?.name === skip
          ) {
            omitted++;
            return this;
          }
          return Reflect.apply(use, this, args);
        },
      });
    try {
      const { absolutejs } = await prepare();
      app.use(absolutejs);
    } finally {
      if (skip) Elysia.prototype.use = use;
    }
    if (skip && omitted !== 1)
      throw Error("Expected to omit exactly one " + skip + ", got " + omitted);
  }
  return app.get("/hello", ({ query }) => respond(query.id)).listen(listen)
    .server!;
}
const server = await serve();
console.log("PORT=" + server.port);
