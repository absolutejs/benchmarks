# Local Linux AOT workload images

**The pinned Ubuntu 24.04 amd64 base ran both formats through the PAAS edge.** Each release runs by exact local image ID. No application checkout, host build directory, signing key or host runtime is mounted into a workload. This is an isolated Docker adapter for the [PAAS drill](PAAS_AOT.md). The PAAS source deployer, Alpine image, runtime lock, CI build fallback and production configuration are unchanged.

## Results

The [recorded drill](results/workload-image.json) used two releases per format and two simultaneous green replicas alongside one blue service. All 314 checked edge responses passed, including 192 around planned transitions. Both formats passed manual rollback, loss of one replica, automatic rollback after total candidate loss and edge restart with persisted routing. As in the previous drill, post-failure checks start after health detection. The original direct process drill also passed again with 312 requests.

| Format | Local image size per release | Release content |
|---|---:|---|
| Standalone | 240.6 MiB | Single executable |
| Shared | 261.6 MiB | Program and manifest over common Bun and CLI layers |

Sizes are uncompressed Docker image sizes including shared layers. Both shared releases reused the same four lower layers and differed only in the application layer. The shared runtime and standalone executables use patched Bun 1.5.0+absolute.1. The build contexts contain only the selected inputs and Dockerfile. See the [image definition](Dockerfile.aot-local) and [build script](workload-build.sh).

## Admission and operation

- The [Docker adapter](workload_image.py) checks the base layers, architecture and non-root identity. It reads the files from stopped containers and compares the application bytes with local outputs, plus the runtime and CLI JavaScript hashes in shared mode. The application and runtime trees must have exactly the expected files.
- The local Ed25519 fixture signs the existing deployment record plus the immutable Docker image ID, base ID and launch restrictions. A valid signature for a substituted image or wrong environment still fails the expected-context check. Wrong keys, changed pins and cross-release records fail too. Each rejection leaves blue serving traffic. Separately, both shared images refused a wrong manifest pin at startup. The local test public keys verify consistency only. They provide no production release authority.
- Each container ran as UID/GID 1001 with a read-only root, all capabilities dropped, no new privileges, 512 MiB memory, one CPU and a 512 PID limit. The runner verified the read-only mount and writable temporary and asset directories. The fixture uses ephemeral tmpfs for both. Deployments that retain old client graphs across upgrades need persistent asset storage. The drill publishes only on loopback.
- The initial one-second TCP readiness check timed out during Docker port setup. The final test retries transport failures for up to 22 seconds and requires HTTP 200 with the correct release and port from a dynamic route before edge publication. An unexpected HTTP response fails the drill.

Production adoption still needs a trusted image and release signer, registry digest pinning, project-scoped policy, private diagnostics handling and integration with the PAAS workload provisioner. The local adapter has no automatic downgrade on failed verification. Existing source deployments remain a distinct path. This test does not exercise a registry, production orchestration, native Compute or external ingress.

## Reproduce

Use the [PAAS prerequisites](PAAS_AOT.md#reproduce) plus a local amd64 Docker daemon on the default Unix socket, Buildx and the exact Ubuntu base named in the Dockerfile, cached as ubuntu:24.04. Use an isolated Linux scope for the sequential compiler runs. Docker applies the per-container limits separately.

```bash
set -euo pipefail
bench=$PWD
paas=$(mktemp -d)
apps=$(mktemp -d)
archive=(~/abs/absolutejs/.git/local-receipts/81d2a7120e0b691e472bfa801e9aa963e96e2049/*.tgz)
(cd "$paas" && bash "$bench/paas-export.sh" ~/abs/PAAS)
(cd "$apps" && bash "$bench/paas-build.sh" "${archive[0]}" && bash "$bench/workload-build.sh")
python3 -B workload_image.py "$paas" "$apps" >"$paas/report.json"
python3 -B -m unittest
```

Keep builds local. Save any needed local image IDs from the .id files before removing the private directories. The tests check the committed results. The runner removes its containers. Docker retains the built images and build cache.
