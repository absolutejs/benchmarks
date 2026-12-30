#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "${1:?build directory}"
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2
mkdir samples
bash "$here/reject.sh" "$PWD"
python3 -B "$here/run.py" mixed mixed --launcher app/trace/cli/index.js --launcher app/buffered/cli/index.js >samples/mixed.json
python3 -B "$here/run.py" crm crm-output >samples/crm.json
python3 -B "$here/run.py" mixed mixed --runs 4 --directories >samples/mixed-dirs.json
python3 -B "$here/run.py" crm crm-output --runs 4 --directories >samples/crm-dirs.json
python3 -B "$here/report.py" samples/*.json
