#!/usr/bin/env bash
# Run in a new directory outside the apps and PAAS checkout.
set -euo pipefail
umask 077
git -C "$1" archive 20b53244513ab3f33af1e6cc249c1f677b41e679 \
    package.json bun.lock saas/package.json studio/package.json saas/src/backend/utils \
    saas/src/types runtimes/runtimes.lock Dockerfile.workload | tar x
bun144=$HOME/.bvm/versions/1.4.4/bun
"$bun144" install --frozen-lockfile --ignore-scripts
cp "$(dirname "$(realpath "$0")")/paas_edge.ts" .
cd saas
"$bun144" test src/backend/utils/edgeRuntime.test.ts src/backend/utils/releaseReceipt.test.ts
