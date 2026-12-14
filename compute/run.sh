#!/usr/bin/env bash
set -euo pipefail
export GOMAXPROCS=1
: "${KERNEL_DIR:?Build kernels first}"
group=$(sed -n 's/^0:://p' /proc/self/cgroup)
max=$(cat "/sys/fs/cgroup$group/memory.max")
if ! [[ $max =~ ^[0-9]+$ ]] || ((max>768*1024*1024)); then
  echo 'Use a cgroup limited to 768 MiB or less (see README)' >&2
  exit 1
fi
exec bun scripts/bench.ts "$@"
