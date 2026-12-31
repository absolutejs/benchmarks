# Signed dependency maps on Linux

**Keep this opt-in for JIT deployments.** The signed implementation reduced fresh first-wave latency and peak RSS in all eight paired CRM comparisons. The median within-pair improvements were 23.2% and 8.8%. Restart latency showed no consistent gain, and restart peak memory increased in five pairs. Keep embedded maps where live TypeScript locations or package access to maps matter. See the [stack compatibility results](PRIVATE_MAPS.md#diagnostics).

| Median | Default JIT | Private maps | Paired change | Private lower |
|---|---:|---:|---:|---:|
| Fresh first wave, ms | 2,124.59 | 1,634.40 | −528.24 | 8/8 |
| Fresh peak, MiB | 250.14 | 230.11 | −22.69 | 8/8 |
| Restart first wave, ms | 562.67 | 579.72 | +3.51 | 4/8 |
| Restart peak, MiB | 184.96 | 200.29 | +15.43 | 3/8 |
| Compile time, s | 16.00 | 16.58 | +0.56 | 2/4 |
| Compile peak, MiB | 766.04 | 752.49 | −20.99 | 3/4 |
| Executable, MiB | 216.17 | 198.62 | −17.55 | 4/4 |
| Separate diagnostics, MiB | 0 | 11.86 | +11.86 | 0/4 |

Paired changes are medians of private minus default within each pair. One unusually slow round included a 4.21 s default fresh wave and a 1.32 s default restart. We kept it. Excluding that round still gives a median 498 ms fresh improvement. The two compile-time wins and two losses leave the cost uncertain. The deployed executable saves 17.55 MiB. Counting the diagnostics stored separately reduces the storage saving to 5.69 MiB.

## Method

We used the [framework candidate](https://github.com/absolutejs/absolutejs/commit/81d2a7120e0b691e472bfa801e9aa963e96e2049) and patched Bun 1.5.0+absolute.1 on WSL Linux x64. Both arms compiled the same CRM with JIT, pre-rendering HTML and HTMX. The private arm added `--private-dependency-maps` and `--signing-key`. The [prototype](PRIVATE_MAPS.md) instrumented the server and used a separate ZIP. Here the CLI and server ran unchanged. The private build created the compressed tar archive and signed the receipt during compilation.

The [build script](signed-maps.sh) pins the package, runtime, CRM and Elysia. It alternates build order over four pairs and reuses one dependency installation. GNU time measures the compile command, including signing where enabled. Its maximum RSS is a process high-water mark, not a sum across workers. Installation, key generation and separate signature verification are outside the compile timer. Four pairs give a rough cost estimate.

For [runtime measurements](results/signed-maps.json), each build pair ran twice with opposite launch orders. Each executable ran first with an empty extraction directory and then in a new process reusing that directory. The published runtime marker retained its inode and modification time. OS page caches were left alone. The server used CPUs 0 and 2, the driver 4 and 6. The [eight concurrent requests](FIRST_BURST.md) used established connections and rotated request order. Time spans the first request through the last complete body. Peak RSS comes from wait4 through shutdown. These measurements exclude TCP setup and do not isolate extraction or measure steady-state throughput.

All 256 timed responses passed. Each private build passed CLI signature and hash verification. In [separate deployment checks](results/signed-integrity.json), each of the eight executables ran from a directory containing only the executable and passed HTMX, synthetic lead submission and readback checks. Each default runtime matched all 28,554 dependency files by path and SHA-256. Each private runtime retained 22,063 files, and its 6,491 archived maps restored the complete set without overlap. The signed receipts bind executables to archives. They do not attest to the timing data.

## Reproduce

Start in compiled-startup with the pinned candidate first on PATH and the locally verified package available. Run the commands sequentially in a Linux scope with MemoryMax=4G and CPUQuota=200%. Use Python 3.11+, OpenSSL, GNU time and taskset. Keep the temporary key, executables and unencrypted maps private. Remove the temporary directory after reviewing the aggregate results.

```bash
set -euo pipefail
bench=$PWD
work=$(mktemp -d)
archive=(~/abs/absolutejs/.git/local-receipts/81d2a7120e0b691e472bfa801e9aa963e96e2049/*.tgz)
(cd "$work" && bash "$bench/signed-maps.sh" ~/abs/examples "${archive[0]}")
taskset -c 4,6 python3 -B signed_maps.py "$work" >"$work/timing.json"
python3 -B signed_maps.py "$work/timing.json"
python3 -B signed_integrity.py "$work" >"$work/integrity.json"
python3 -B -m unittest
```

The tests check the committed aggregate files. Compare new runs separately because timings, binary hashes and compressed sizes can vary.
