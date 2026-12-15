import { test, expect, expectTypeOf } from "bun:test";
import { bindTask, createPool } from "@absolutejs/compute";
import {
  createJobRegistry,
  defineJobs,
  runHandlerOnce,
  t,
} from "@absolutejs/queue";
import { treaty } from "@elysia/eden";
import { Elysia } from "elysia";
import task, { size } from "./task";

test("native boundary validates the typed view, including byte offset", () => {
  const addon = require(`${process.env.KERNEL_DIR}/edges.node`);
  for (const bad of [null, {}, new Uint8Array(size - 1), new Uint16Array(size)])
    expect(() => addon.edges(bad)).toThrow(TypeError);
  const frame = new Uint8Array(size + 4096);
  frame[1921] = 255;
  expect(addon.edges(frame.subarray(4096))).toBe(0);
});

test("Eden and Queue share one native worker and report both workloads", async () => {
  const pool = createPool({ maxWorkers: 1, maxPending: 1, metrics: true });
  const count = bindTask(pool, task);
  const data = Bun.gunzipSync(
    await Bun.file(new URL("../dashboard.gray.gz", import.meta.url)).bytes(),
  );
  // The server owns the implementation and resolves a stable fixture ID.
  const input = { mode: "napi" as const, data };
  let saved: number | undefined;
  const save = count.handler((result) => {
    saved = result;
  });
  const jobs = defineJobs({ scan: t.Object({ id: t.Literal("dashboard") }) });
  const registry = createJobRegistry(jobs).on("scan", (_, ctx) =>
    save(input, ctx),
  );
  const app = new Elysia().get("/edges", async ({ request }) => ({
    edges: await count.run(input, { signal: request.signal }),
  }));
  try {
    app.listen({ hostname: "127.0.0.1", port: 0 });
    const [reply] = await Promise.all([
      treaty(app).edges.get(),
      runHandlerOnce(registry, "scan", { id: "dashboard" }),
    ]);
    expectTypeOf(reply.data).toEqualTypeOf<{ edges: number } | null>();
    expect(reply.data).toEqual({ edges: 47631 });
    expect(saved).toBe(47631);
    expect(pool.stats().workers).toBe(1);
    const { timings } = pool.metrics();
    expect(timings?.foreground.outcomes.completed).toBe(1);
    expect(timings?.background.outcomes.completed).toBe(1);
  } finally {
    if (app.server) await app.stop();
    await pool.close();
  }
});
