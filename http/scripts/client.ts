import { createConnection } from "node:net";

const port = Number(process.argv[2]);
const concurrency = Number(process.argv[3]);
const duration = Number(process.argv[4]);
const warmup = Number(process.argv[5]);
const requests = Array.from({ length: 1000 }, (_, id) => ({
  text:
    "GET /hello?id=" +
    id +
    " HTTP/1.1\r\nHost: 127.0.0.1:" +
    port +
    "\r\nConnection: keep-alive\r\n\r\n",
  body: JSON.stringify({ id, ok: true }),
}));
const histogram = new Uint32Array(1_000_001);
let count = 0;
let started = 0;
let cpu = process.cpuUsage();
let finish = 0;
const fail = (e: unknown) => {
  console.error(e);
  process.exit(1);
};
function connection(initial: number) {
  return new Promise<void>((resolve, reject) => {
    const socket = createConnection({ host: "127.0.0.1", port });
    let seq = initial;
    let sent = 0;
    let buffer = "";
    let done = false;
    function send() {
      sent = performance.now();
      socket.write(requests[seq]!.text);
    }
    socket.setNoDelay(true);
    socket.setTimeout(2500, () => fail("response timeout"));
    socket.on("error", reject);
    socket.on("close", () => {
      if (!done) reject(Error("premature close"));
    });
    socket.on("connect", send);
    socket.setEncoding("latin1");
    socket.on("data", (data: string) => {
      buffer += data;
      const split = buffer.indexOf("\r\n\r\n");
      if (split === -1) {
        if (buffer.length > 16384) fail("oversize headers");
        return;
      }
      const expected = requests[seq]!.body;
      if (buffer.length < split + 4 + expected.length) return;
      const headers = buffer.slice(0, split);
      if (
        !headers.startsWith("HTTP/1.1 200 ") ||
        (!headers
          .toLowerCase()
          .includes("content-length: " + expected.length + "\r\n") &&
          !headers
            .toLowerCase()
            .endsWith("content-length: " + expected.length)) ||
        buffer.slice(split + 4) !== expected
      )
        fail("invalid response: " + buffer.slice(0, 300));
      const now = performance.now();
      if (!started && now >= ready) {
        started = now;
        cpu = process.cpuUsage();
        console.log("MEASURE");
      }
      if (started && sent >= started) {
        const us = Math.round((now - sent) * 1000);
        if (us >= histogram.length) fail("request exceeded histogram");
        histogram[us]!++;
        count++;
      }
      if (started && now - started >= duration) {
        done = true;
        finish = now;
        socket.destroy();
        resolve();
        return;
      }
      buffer = "";
      seq = (seq + 1) % requests.length;
      send();
    });
  });
}
const ready = performance.now() + warmup;
await Promise.all(
  Array.from({ length: concurrency }, (_, i) => connection(i)),
).catch(fail);
const used = process.cpuUsage(cpu);
function percentile(p: number) {
  let sum = 0;
  for (let i = 0; i < histogram.length; i++) {
    sum += histogram[i]!;
    if (sum >= count * p) return i;
  }
  throw Error("empty histogram");
}
if (!count) throw Error("no measured requests");
console.log(
  JSON.stringify({
    count,
    ms: finish - started,
    rps: Math.round((count * 1000) / (finish - started)),
    p50us: percentile(0.5),
    p95us: percentile(0.95),
    p99us: percentile(0.99),
    clientCpuMs: (used.system + used.user) / 1000,
  }),
);
