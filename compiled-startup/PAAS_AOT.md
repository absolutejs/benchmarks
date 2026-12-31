# Linux AOT through the local PAAS edge

**Routing and rollback passed for both deployment formats. Production workload admission remains open.** The [drill](paas_aot.py) sent 312 checked HTTP requests through the real PAAS edge gateway, including 192 during planned transitions. All returned the expected release and replica identities. See the [aggregate results](results/paas-aot.json).

## What ran

The [edge driver](paas_edge.ts) imports createEdgeRuntime and createEdgeFileStore from PAAS dev commit 20b53244513ab3f33af1e6cc249c1f677b41e679. It runs on Bun 1.4.4 with a frozen PAAS lockfile. The deployment harness uses the [isolated glibc Linux runner](CLEAN_HOST.md) and patched Bun 1.5.0+absolute.1 for the application. Two independent builds of a small Elysia and AbsoluteJS service each produce standalone and shared AOT outputs. The release identity is compiled in, and each response also reports the listening port.

For each format the harness ran these checks.

1. Start blue, publish it to the loopback edge and verify responses. Reject a wrong signing key, an altered manifest digest, a valid pin for a different release and a valid pin for another environment. Verify blue after each rejection.
2. Start two green processes before waiting for readiness. Check candidate reachability with the PAAS probe before publishing. Route real traffic to both replicas, roll back manually and publish green again. During each planned transition 48 requests on one connection must start on the old release, end on the new one and receive only expected responses.
3. Stop one green replica. Three probes eject it and traffic reaches the survivor. Stop the survivor. Five probes allow the default unhealthy and outage thresholds to trigger rollback after probing blue. Check blue through the proxy, restart the edge and verify persisted rollback state and responses. The test uses a 1 ms probe interval. It checks responses after failure detection and makes no availability claim during an unplanned total outage.

## Trust and deployment boundaries

A local Ed25519 signer binds project, release, test environment, format, fixture source, configuration, lockfile, CLI tree, runtime and manifest digests. The public key is kept outside the release. Before starting each process, the harness verifies the signature, compares the expected context, checks both artifact digests against the manifest and mounts read-only inputs. Shared launch also runs the framework's run-aot verifier. The recorded fixture public keys support consistency checks only. These signatures cannot authorize deployment or attest to CI, build provenance, private diagnostics or test outcomes. Production needs independently trusted pin distribution.

The PAAS edge and release-receipt suites separately passed 46 tests and 160 assertions. The existing platform receipt tests use the repository's Cosign stand-in. No production key or external signing service participated in this drill.

The current Docker project deployer installs, builds and starts a source tree with a writable release mount. It has no AOT pin admission step. The PAAS workload Dockerfile uses Alpine and runtimes.lock lists musl workload builds 1.4.2 and 1.4.4. Both local AOT executables and the patched runtime request /lib64/ld-linux-x86-64.so.2. The cached x86-64 Alpine 3.24.4 base contained the musl loader and lacked that glibc loader. This was a base-image check only. The actual PAAS Docker deployer, host agent, persistent production storage and external traffic switch were outside this local test. A compatible pinned runtime image and immutable artifact admission are prerequisites for that test. Keep existing deployment fallback and readiness gates.

## Reproduce

Use the [clean host prerequisites](CLEAN_HOST.md), Python cryptography 40+, Bun 1.4.4 under BVM and the pinned PAAS commit locally. Start in compiled-startup with the verified patched runtime first on PATH. Keep the runs under a combined 4 GiB and two-CPU cap.

```bash
set -euo pipefail
bench=$PWD
paas=$(mktemp -d)
apps=$(mktemp -d)
archive=(~/abs/absolutejs/.git/local-receipts/81d2a7120e0b691e472bfa801e9aa963e96e2049/*.tgz)
(cd "$paas" && bash "$bench/paas-export.sh" ~/abs/PAAS)
(cd "$apps" && bash "$bench/paas-build.sh" "${archive[0]}")
python3 -B paas_aot.py "$paas" "$apps" >"$paas/metrics.json"
python3 -B -m unittest
```

The unit tests check the committed results. The fixture signs a new local record for each run. Remove the temporary directories after review. Keep unpublished artifacts local.
