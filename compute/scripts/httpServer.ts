import { prepare } from "@absolutejs/absolute";
import { createPool, bindTask } from "@absolutejs/compute";
import { Elysia } from "elysia";
import { dashboardFrame } from "./frame";
import task from "./httpTask";

const [mode, isolation, source] = process.argv.slice(2);
if (
  (mode !== "ts" && mode !== "rust") ||
  (isolation !== "thread" && isolation !== "process") ||
  !["local", "copy", "upload"].includes(source ?? "")
)
  throw Error("Invalid benchmark arguments");
const { absolutejs } = await prepare();
const pool = createPool({
  isolation,
  maxWorkers: 1,
  maxPending: 8,
  timeoutMs: 2500,
});
if (pool.stats().limit !== 1) throw Error("Insufficient worker capacity");
const edges = bindTask(pool, task);
const data = source === "copy" ? dashboardFrame() : undefined;
const app = new Elysia().use(absolutejs);
if (source === "upload") {
  app.post("/edges", { parse: "none" }, async ({ query, request }) => {
    const frame = new Uint8Array(await request.arrayBuffer());
    return {
      id: Number(query.id),
      edges: await edges.run({ mode, data: frame }),
    };
  });
} else {
  app.get("/edges", async ({ query }) => ({
    id: Number(query.id),
    edges: await edges.run({ mode, data }),
  }));
}
app.listen({
  hostname: "127.0.0.1",
  port: 0,
  maxRequestBodySize: 1920 * 1080 + 1024,
});
process.once("SIGTERM", async () => {
  await pool.close();
  await app.stop();
  process.exit(0);
});
console.log("PORT=" + app.server!.port);
