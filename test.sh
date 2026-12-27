#!/bin/bash
# Fast, hardware-free checks for the meta-lorawan layer.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REFS="$ROOT/build-data/test-refs"
TMP="$(mktemp -d /tmp/opencode/test-XXXXXX)"
trap 'rm -rf "$TMP"' EXIT

# Cache upstream reference files so patch checks work offline on repeat runs.
# Usage: fetch_ref <relpath> <url> [<fallback-url> ...]
fetch_ref() {
    local relpath="$1" dest="$REFS/$1" url found=0
    shift
    mkdir -p "$(dirname "$dest")"
    if [ -f "$dest" ]; then
        cp "$dest" "$TMP/$relpath"
        return 0
    fi
    for url in "$@"; do
        if curl -fsSL --retry 2 --retry-delay 1 "$url" -o "$TMP/$relpath"; then
            mkdir -p "$(dirname "$dest")"
            cp "$TMP/$relpath" "$dest"
            found=1
            break
        fi
    done
    [ "$found" -eq 1 ]
}

echo "== portal smoke test =="
python3 "$ROOT/meta-lorawan/scripts/test-portal.py"

echo "== shell syntax =="
for f in "$ROOT"/meta-lorawan/recipes-*/*/files/*.init \
         "$ROOT"/meta-lorawan/recipes-core/odroid-installer/files/odroid-install \
         "$ROOT"/meta-lorawan/recipes-lorawan/sx1302-packet-forwarder/files/reset_lgw.sh; do
    [ -f "$f" ] || continue
    sh -n "$f"
done
for f in "$ROOT/setup-build.sh" "$ROOT/test.sh"; do bash -n "$f"; done
echo "shell scripts OK"

echo "== packet forwarder config =="
python3 - "$ROOT/meta-lorawan/recipes-lorawan/sx1302-packet-forwarder/files/global_conf.json" \
    "$TMP/global_conf.json" <<'PY'
import json, re, sys
src = open(sys.argv[1]).read()
json.loads(re.sub(r"/\*.*?\*/", "", src, flags=re.S))
print("global_conf.json OK")
PY

echo "== C helper syntax =="
if command -v gcc >/dev/null 2>&1; then
    mkdir -p "$TMP/inc"
    if [ -f /usr/include/gpiod.h ]; then
        cp /usr/include/gpiod.h "$TMP/inc/gpiod.h"
    elif fetch_ref "gpiod.h" \
        "https://git.kernel.org/pub/scm/libs/libgpiod/libgpiod.git/plain/include/gpiod.h?h=v2.2.5"; then
        cp "$REFS/gpiod.h" "$TMP/inc/gpiod.h"
    else
        echo "sx1302-gpio.c syntax check skipped (libgpiod v2 header unavailable)"
    fi
    if [ -f "$TMP/inc/gpiod.h" ]; then
        gcc -std=c11 -Wall -Wextra -Werror -fsyntax-only -I"$TMP/inc" \
            "$ROOT/meta-lorawan/recipes-lorawan/sx1302-gpio/files/sx1302-gpio.c"
        echo "sx1302-gpio.c OK"
    fi
fi

echo "== patch-apply checks (Linux 7.2 / sx1302_hal / U-Boot) =="
# Usage: check_patch <patch> "<relpath> <url> [<fallback-url> ...]" ...
check_patch() {
    local patch="$1" spec pair relpath
    shift
    for spec in "$@"; do
        read -r -a pair <<< "$spec"
        relpath="${pair[0]}"
        mkdir -p "$TMP/$(dirname "$relpath")"
        fetch_ref "$relpath" "${pair[@]:1}"
    done
    (cd "$TMP" && patch -p1 --dry-run --silent < "$patch")
    echo "$(basename "$patch") applies cleanly"
}

HAL_RAW="https://raw.githubusercontent.com/siuwahzhong/sx1302_hal/fd682035c9f7f90b99edb5992c7617840a282e89"
LINUX_DTS="arch/arm64/boot/dts/amlogic/meson-g12b-odroid-n2-plus.dts"
UBOOT_HDR="include/configs/meson64.h"

check_patch \
    "$ROOT/meta-lorawan/recipes-kernel/linux/files/0001-arm64-dts-amlogic-odroid-n2-plus-enable-uart_A-and-spicc0.patch" \
    "$LINUX_DTS https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/plain/$LINUX_DTS?h=v7.2 https://raw.githubusercontent.com/torvalds/linux/v7.2/$LINUX_DTS"

check_patch \
    "$ROOT/meta-lorawan/recipes-lorawan/sx1302-packet-forwarder/files/0001-Makefiles-honour-bitbake-CFLAGS-LDFLAGS.patch" \
    "libtools/Makefile $HAL_RAW/libtools/Makefile" \
    "libloragw/Makefile $HAL_RAW/libloragw/Makefile" \
    "packet_forwarder/Makefile $HAL_RAW/packet_forwarder/Makefile"

check_patch \
    "$ROOT/meta-lorawan/recipes-lorawan/sx1302-packet-forwarder/files/0001-lora_pkt_fwd-call-absolute-reset_lgw.sh.patch" \
    "packet_forwarder/src/lora_pkt_fwd.c $HAL_RAW/packet_forwarder/src/lora_pkt_fwd.c"

UBOOT_RAW="https://raw.githubusercontent.com/u-boot/u-boot/v2026.10/$UBOOT_HDR"
for p in meson64-mmc-only.patch meson64-sd-only.patch; do
    check_patch \
        "$ROOT/meta-lorawan/recipes-bsp/u-boot/files/$p" \
        "$UBOOT_HDR $UBOOT_RAW"
done

echo "== recipe parsing =="
source "$ROOT/sources/openembedded-core/oe-init-build-env" "${YOCTO_BUILD:-/tmp/opencode/yocto-build}" >/dev/null
bitbake -p >/dev/null
echo "all recipes parsed"

echo "== dependency dry-run (ODROID-N2+) =="
bitbake -n core-image-lorawan >/dev/null
echo "core-image-lorawan task graph OK (odroid-n2plus)"

echo "== dependency dry-run (CM3+) =="
MACHINE=raspberrypi-cm3-emmc bitbake -n core-image-lorawan >/dev/null
echo "core-image-lorawan task graph OK (raspberrypi-cm3-emmc)"

echo "== dependency dry-run (SD installer) =="
MACHINE=odroid-n2plus-installer bitbake -n core-image-lorawan-installer >/dev/null
echo "core-image-lorawan-installer task graph OK (odroid-n2plus-installer)"
