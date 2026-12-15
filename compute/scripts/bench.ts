import { bindTask, createPool } from "@absolutejs/compute";
import task, { reference, size, type Mode } from "./task";
import { readFileSync } from "node:fs";
import { cpus } from "node:os";
function checkMemory() {
  const match = readFileSync("/proc/meminfo", "utf8").match(
    /MemAvailable:\s+(\d+)/,
  );
  if (!match || Number(match[1]) < 3 * 1024 * 1024)
    throw Error("Less than 3 GiB available");
}
checkMemory();
const pool = createPool({ maxWorkers: 1, maxPending: 0 });
const bound = bindTask(pool, task);
const modes: Mode[] = ["ts", "rust", "wasm", "go", "napi"];
const smoke = process.argv.includes("--smoke");
const dashboard = process.argv.includes("--dashboard");
const frames = dashboard
  ? [
      {
        data: Bun.gunzipSync(
          readFileSync(new URL("../dashboard.gray.gz", import.meta.url)),
        ),
        expected: 47631,
      },
    ]
  : [1, 77, 812, 990].map((seed) => {
      const data = new Uint8Array(size);
      for (let i = 0; i < size; i++) {
        seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
        data[i] = seed >>> 24;
      }
      return { data, expected: reference(data) };
    });
if (
  dashboard &&
  (frames[0]!.data.length !== size ||
    new Bun.CryptoHasher("sha256").update(frames[0]!.data).digest("hex") !==
      "cedc26e659b5d7b5b26e4fe4a87159fbe4e084435c66700f57f608f57d70a103")
)
  throw Error("Dashboard fixture changed");
const rows = [];
try {
  for (let block = 0; block < (smoke ? 1 : modes.length * 2); block++) {
    const shift = block % modes.length;
    const order = modes.slice(shift).concat(modes.slice(0, shift));
    if (block >= modes.length) order.reverse();
    for (const mode of order) {
      checkMemory();
      const run = async (i: number) => {
        const { data, expected } = frames[i % frames.length]!;
        if ((await bound.run({ mode, data })) !== expected)
          throw Error(`Wrong count: ${mode}`);
      };
      for (let i = 0; i < 8; i++) await run(i);
      const start = performance.now();
      const times: number[] = [];
      let count = 0;
      do {
        const before = performance.now();
        await run(count++);
        times.push(performance.now() - before);
      } while (performance.now() - start < (smoke ? 60 : 1200));
      const ms = performance.now() - start;
      times.sort((a, b) => a - b);
      rows.push({
        p95Ms: times[Math.ceil(count * 0.95) - 1],
        block,
        mode,
        count,
        ms,
        fps: (1000 * count) / ms,
      });
    }
  }
  console.log(
    JSON.stringify(
      {
        smoke,
        dataset: dashboard ? "dashboard" : "noise",
        compute: JSON.parse(
          readFileSync("node_modules/@absolutejs/compute/package.json", "utf8"),
        ).version,
        bun: Bun.version,
        cpu: cpus()[0]?.model,
        rust: Bun.spawnSync(["rustc", "--version"]).stdout.toString().trim(),
        go: Bun.spawnSync(["go", "version"]).stdout.toString().trim(),
        peakKiB: process.resourceUsage().maxRSS,
        expected: frames.map((f) => f.expected),
        rows,
      },
      null,
      2,
    ),
  );
} finally {
  await pool.close();
}
