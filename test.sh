#!/bin/bash
# Fast, hardware-free checks for the meta-lorawan layer.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "== portal smoke test =="
python3 "$ROOT/meta-lorawan/scripts/test-portal.py"

echo "== recipe parsing =="
source "$ROOT/sources/openembedded-core/oe-init-build-env" "${YOCTO_BUILD:-/tmp/opencode/yocto-build}" >/dev/null
bitbake -p >/dev/null
echo "all recipes parsed"

echo "== dependency dry-run =="
bitbake -n core-image-lorawan >/dev/null
echo "core-image-lorawan task graph OK"
