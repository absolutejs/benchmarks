# absolutejs benchmarks

Performance & accuracy benchmarks for the AbsoluteJS suite. Each subdirectory is
a standalone project that consumes the published packages.

- [`voice/`](./voice) — `@absolutejs/voice` STT/TTS/duplex/telephony/session benchmarks vs. Vapi.
- [`sync/`](./sync) — `@absolutejs/sync` shared-counter latency/throughput vs. Zero and Convex.
- [`dev-server/`](./dev-server) — how long `absolute dev` makes a developer wait on a real app: time to first byte, to ready, and to the first real page.
- [`compiled-startup/`](./compiled-startup) — first dynamic response, JIT extraction and shared AOT verification on Linux.
- [`http/`](./http) — JSON API throughput, latency and CPU cost across Bun, Elysia and AbsoluteJS, with an optional middleware profile.
- [`compute/`](./compute) — compare TypeScript, native Rust, Rust WebAssembly and native Go inside one Bun worker. [Compute over HTTP](./compute/HTTP.md) compares threads and child processes.
