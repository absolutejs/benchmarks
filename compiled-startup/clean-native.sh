#!/usr/bin/env bash
# Run in the clean-host.sh directory with an AbsoluteJS repository and verified package.
set -euo pipefail
umask 077
archive=$(realpath "$2")
sha256sum -c <<SUMS
3e2f17786366c9f8e5a77288d5d269693b71be5fec49e7da24d3e4deccc65436  $(command -v bun)
df10dd8012aa77fb2c8636d7605a4b2503d05aa2503cbdc36db11e2ca68de983  $archive
SUMS
export TELEMETRY_OFF=1 ABSOLUTE_BUILD_WORKERS=2 CARGO_BUILD_JOBS=2
export ABSOLUTE_TEST_PUBLISHED_BETA=1 ABSOLUTE_TEST_AOT=1 ABSOLUTE_TEST_PACKAGE_SPEC="$archive"
export HOST_OUTPUT="$PWD/native"
mkdir native fixture
git -C "$1" archive 81d2a7120e0b691e472bfa801e9aa963e96e2049 package.json src tests/helpers tests/integration/compile-published.test.ts | tar x -C fixture
cd fixture
python3 - <<'PY'
from pathlib import Path
file=Path('tests/integration/compile-published.test.ts')
source=file.read_text()
token="const outputs = await Promise.all("
if source.count(token)!=1:
    raise ValueError('unexpected acceptance test')
file.write_text(source.replace(token, """
    for (const suffix of ["", ".aot", ".aot.json"]) {
        await copyFile(join(appRoot,"compiled-server"+suffix),join(process.env.HOST_OUTPUT!,"compiled-server"+suffix));
    }
    """+token))
PY
bun test tests/integration/compile-published.test.ts >../native.log 2>&1
cd ..
sha256sum native/compiled-server.aot.json | cut -d' ' -f1 >native.pin
