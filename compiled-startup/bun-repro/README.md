# Bun 1.5 AOT crash with a dual-purpose module

Run on Linux x64 from this directory. No project dependencies or runtime execution are needed. Keep worker.js outside site. The dynamic worker argument and a separate literal naming the existing file exercise Bun's worker discovery.

```sh
cd site
ulimit -c 0
bun build entry.ts --compile --aot --outfile /tmp/worker-repro
```

On official @oven/bun-linux-x64 1.5.0+9749a871a and the local 1.5.0+absolute.1 build from that revision the compiler panics with `index 3 in a list of 2` in Load. Expected a build or a diagnostic. In the CRM case the index was 66263. Local symbols showed describe_excluded_names calling describe_place and then byte_range_of_node. A possible explanation is that the expression index from the code module is looked up in the file module with the same path.

The following control keeps exactly the same bytes but gives the opaque import its own path. Both compilers produced an executable.

```sh
cp page.js page.bin
sed '1s/page.js/page.bin/' entry.ts >safe.ts
bun build safe.ts --compile --aot --outfile /tmp/worker-control
```

Run in a disposable copy. No worker is executed by these commands.
