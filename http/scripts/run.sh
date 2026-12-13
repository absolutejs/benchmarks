#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
exec systemd-run --user --scope --quiet -p MemoryMax=768M -p MemorySwapMax=0 -p CPUQuota=200% -p TasksMax=96 nice -n 15 timeout 240 python3 -B scripts/bench.py "$@"
