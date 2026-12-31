# Isolated Linux AOT deployments

**Keep the executable, program and launcher read-only.** Allow private writable temporary storage for first use, a client asset archive that survives upgrades, and a writable page store for revalidation. Send a real dynamic request before admitting traffic. In this test both processes could bind a socket but returned HTTP 503 when cold extraction failed on a read-only /tmp.

## Results

The [recorded runs](results/clean-host.json) used patched Bun 1.5.0+absolute.1 and the [verified framework package](https://github.com/absolutejs/absolutejs/commit/81d2a7120e0b691e472bfa801e9aa963e96e2049) on WSL Linux x64. Each compile produced both formats. Both passed the same checks.

| Workload | Standalone | Verified shared | Extracted runtime per directory |
|---|---|---|---|
| CRM with six page types | 2 simultaneous replicas × 3 stages | 2 simultaneous replicas × 3 stages | 234 files, 19,694,003 bytes |
| Native and worker acceptance | 1 process × 3 stages | 1 process × 3 stages | 85 files, 6,395,372 bytes |

The [runner](clean_host.py) checks 132 CRM responses including lead submission and readback, 78 native responses and three React health requests during the rejection test. The native fixture covers Rust success and error values, C with a sibling library, process isolation, worker recovery, relative runtime files, runtime settings, four pages and CSS. The framework's original acceptance test also passed 67 assertions including rejection of a modified native library. No browser was used here.

- **Cold.** Each format starts with empty private temporary and asset directories. Both CRM replicas share these directories. The release and working directory are read-only. The standalone namespace receives only the executable as application input. It has no checkout, node_modules, CLI or separate Bun.
- **Reuse.** New processes reuse the published runtime. The marker inode and modification time must stay unchanged. Shared launches use the real run-aot CLI with a pinned runtime, program and schema 2 manifest. The standalone executable is absent.
- **Frozen.** A read-only bind mount covers the populated temporary tree. A writable copy of its existing _prerendered directory is mounted over that subdirectory, and ABSOLUTE_ASSET_ARCHIVE_DIR points at separate writable storage. Leaving the page store read-only produced a warning that revalidation would stop. The runner checks startup and reads, without triggering a revalidation or simulating a seven-day retention period.

Both formats require the glibc loader and libc, libm, libpthread and libdl in this fixture. With just those files, the CRM passed but the Rust task in both formats returned HTTP 500 because libgcc_s.so.1 was missing. Adding that library fixed both native deployments. Test each application's native dependencies on the intended host. Use private service-owned storage for extracted files and isolate unrelated tenants. No general disk-code permission was enabled.

A separate healthy shared CRM stayed online as the CLI rejected a wrong manifest pin and a mismatched program. Test pins are computed at build time outside the mounted release. They exercise integrity checks locally. Production still needs authenticated pin distribution and a test of the actual PAAS traffic switch and rollback. Bubblewrap isolates the filesystem and PID namespace on this machine. The kernel and network are shared. This is not a separate distro, VM or production deployment.

## Reproduce

Use a fresh private directory, Linux x86-64 with user namespaces, Bubblewrap, Python 3.11+, C and Rust toolchains and the pinned patched Bun first on PATH. Run from compiled-startup under a 4 GiB, two-CPU scope. The native fixture uses the framework acceptance test's dependency ranges, so future resolutions may differ. The script adds an output copy before the test deletes its fixture.

```bash
set -euo pipefail
bench=$PWD
work=$(mktemp -d)
archive=(~/abs/absolutejs/.git/local-receipts/81d2a7120e0b691e472bfa801e9aa963e96e2049/*.tgz)
(cd "$work" && bash "$bench/clean-host.sh" ~/abs/examples "${archive[0]}")
(cd "$work" && bash "$bench/clean-native.sh" ~/abs/absolutejs "${archive[0]}")
python3 -B clean_host.py "$work" >"$work/report.json"
python3 -B -m unittest
```

The unit suite checks the committed report. Keep artifacts private and remove the temporary directory after reviewing the new results.
