# HTTP benchmark

Run from this directory on Linux with cgroup v2, a systemd user session,
two physical cores, Python 3.11+, and Bun. A manual GitHub Actions workflow
runs the profile on a fresh VM. No application credentials are needed.

```sh
bun install --frozen-lockfile --ignore-scripts
bun run test
bun run typecheck
bun run bench --smoke --profile
bun run bench > result.json
bun run bench --profile > result.json
```

Each sample starts a new production process and serves a loopback GET with a
changing numeric query parameter. Eight HTTP/1.1 keep-alive connections send
one request at a time each. The client checks status, content length and every
JSON body. The raw Bun path parses the URL explicitly. Elysia and AbsoluteJS
use the same Elysia handler. AbsoluteJS uses prepare() with empty config and
an empty asset manifest. These measurements cover a small dynamic API with
no database, SSR, TLS, request validation or external network.

The server and load generator use different physical cores chosen once at startup.
The local default is a single client. With `--clients 2`, two processes split the
eight connections across separate logical CPUs. The clients may share a physical
core with each other. They target the same start time, merge histogram counts
and use the higher client CPU percentage for the saturation check. A 768 MiB cgroup limits the whole run with no swap and
two CPUs of aggregate time locally. GitHub uses three CPUs and two clients. The runner stops below 3 GiB available before
launch or 2 GiB during sampling. It targets a one-second warm-up including launch and measures for 2.5 s
per sample. Four blocks alternate forward and reverse order. A smoke run has
one 350 ms block and always reports accepted=false.

The client records completed round trips in microsecond bins. CPU time comes
from the client process and server tree (Linux clock ticks). RSS samples
every 50 ms sum the tree, which can count shared pages twice and miss short
peaks. Other busy time estimates host activity on each pinned CPU after
subtracting the process CPU time. It includes accounting noise and kernel
work. Pressure values use Linux PSI some deltas over the measurement.
Medians summarize the four samples, including medians of individual percentiles.

## Reporting

Check `accepted` first. A full run exits 2 and lists reasons if any mode has
fewer than four samples, maximum throughput over 120% of its minimum,
client CPU at least 85%, competing work above 20% on either CPU or memory
pressure above 1%. Do not quote rejected measurements as comparisons.
Timing out, bad output or insufficient memory is a run failure.

The profile skips exactly one named Elysia plugin during registration in a
temporary server process. It verifies the match and restores registration
before serving. The omitted plugins provide request context, cache tags or
form action handling. These variants deliberately lack framework behavior.
Never deploy them. Each CPU delta subtracts the variant from full AbsoluteJS
within the same block. Positive values suggest a cost. A range crossing zero
means the sign was inconsistent. Effects can interact and should not be summed.

[Recorded baseline and exclusions](RESULTS.md). Rebuild its tables with
`python3 -B scripts/report.py results/49162362101.json`. The report checks
the sample order, recomputes medians and paired differences and refuses
rejected data.

### Compare a framework commit with the pinned release

Supply a reviewed full commit SHA from absolutejs/absolutejs as the optional
`candidate` input to the HTTP benchmark workflow. The runner builds and packs
that commit and loads it alongside the pinned release with the same installed
dependencies. Use this comparison for changes compatible with that dependency
set. Each of eight blocks measures both full stacks, reversing order each block.
Positive paired CPU deltas mean the candidate saved server CPU per request.
The same noise checks apply. Leave the input empty for the middleware profile.
