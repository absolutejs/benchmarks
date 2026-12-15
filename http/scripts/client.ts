import { createConnection } from "node:net";

const port = Number(process.argv[2]);
const concurrency = Number(process.argv[3]);
const duration = Number(process.argv[4]);
const startAt = Number(process.argv[5]);
const edges = process.argv[6] === "edges";
const frame =
  edges && process.argv[7]
    ? Bun.gunzipSync(await Bun.file(process.argv[7]).bytes())
    : undefined;
const prefix = frame ? "POST /edges" : edges ? "GET /edges" : "GET /hello";
const headers = frame
  ? `Content-Type: application/octet-stream\r\nContent-Length: ${frame.length}\r\n`
  : "";
const requests = Array.from({ length: 1000 }, (_, id) => ({
  text: `${prefix}?id=${id} HTTP/1.1\r\nHost: 127.0.0.1:${port}\r\n${headers}Connection: keep-alive\r\n\r\n`,
  body: JSON.stringify(edges ? { id, edges: 47631 } : { id, ok: true }),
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
      if (frame) socket.write(frame);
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
const ready = performance.now() + startAt - Date.now();
if (ready - performance.now() < 500) fail("Too little warm-up time");
await Promise.all(
  Array.from({ length: concurrency }, (_, i) => connection(i)),
).catch(fail);
const used = process.cpuUsage(cpu);
if (!count) throw Error("no measured requests");
const bins: Record<number, number> = {};
histogram.forEach((n, i) => {
  if (n) bins[i] = n;
});
await Bun.write(
  "client-" + process.pid + ".json",
  JSON.stringify({
    count,
    ms: finish - started,
    bins,
    clientCpuMs: (used.system + used.user) / 1000,
  }),
);
