#!/bin/bash
# Modular rebuild helper for meta-lorawan.
#
# The full build is slow because it builds the kernel twice (target and
# installer) and regenerates both images.  Use these targets to rebuild only
# the part you changed:
#
#   ./dev-build.sh kernel          # target kernel + modules
#   ./dev-build.sh kernel-installer# installer kernel + modules
#   ./dev-build.sh rootfs          # target rootfs (after a recipe change)
#   ./dev-build.sh image           # target rootfs + WIC
#   ./dev-build.sh installer       # installer rootfs + WIC (embeds target WIC)
#   ./dev-build.sh recipe <bb>     # rebuild one recipe, then target image
#   ./dev-build.sh fast            # incremental target image only
#   ./dev-build.sh deploy          # copy kernel/DTB to a running target
#   ./dev-build.sh status          # show build tree / sstate / disk usage
#
# Environment:
#   YOCTO_BUILD   build directory (default /tmp/opencode/yocto-build)
#   TARGET_IP     target IP for 'deploy' (default 192.168.20.50)
#   TARGET_USER   target user for 'deploy' (default root)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD="${YOCTO_BUILD:-/tmp/opencode/yocto-build}"
TARGET_IP="${TARGET_IP:-192.168.20.50}"
TARGET_USER="${TARGET_USER:-root}"

source "$ROOT/sources/openembedded-core/oe-init-build-env" "$BUILD" >/dev/null

usage() {
    sed -n '2,25p' "$0" | sed 's/^# \{0,1\}//'
    exit "${1:-0}"
}

cmd="${1:-help}"
[ "$#" -gt 0 ] && shift || true

case "$cmd" in
    kernel)
        bitbake virtual/kernel
        ;;
    kernel-installer)
        MACHINE=odroid-n2plus-installer bitbake virtual/kernel
        ;;
    rootfs)
        bitbake -c rootfs core-image-lorawan
        ;;
    image)
        bitbake core-image-lorawan
        ;;
    installer)
        MACHINE=odroid-n2plus-installer bitbake core-image-lorawan-installer
        ;;
    recipe)
        [ "$#" -ge 1 ] || { echo "usage: $0 recipe <recipe>" >&2; exit 1; }
        bitbake "$1"
        bitbake core-image-lorawan
        ;;
    fast)
        bitbake core-image-lorawan
        ;;
    deploy)
        DEPLOY="${DEPLOY_DIR_IMAGE:-$BUILD/../build-data/tmp/deploy/images/odroid-n2plus}"
        echo "Copying kernel/DTB to ${TARGET_USER}@${TARGET_IP} ..."
        scp "$DEPLOY/Image" "$DEPLOY/meson-g12b-odroid-n2-plus.dtb" \
            "${TARGET_USER}@${TARGET_IP}:/tmp/"
        ssh "${TARGET_USER}@${TARGET_IP}" \
            'echo "Copy to /boot/Image and /boot/meson-g12b-odroid-n2-plus.dtb, then reboot"'
        ;;
    status)
        echo "Build dir:   $BUILD"
        echo "TMPDIR:      $(bitbake -e 2>/dev/null | sed -n 's/^TMPDIR="\(.*\)"/\1/p' | head -1)"
        echo "SSTATE_DIR:  $(bitbake -e 2>/dev/null | sed -n 's/^SSTATE_DIR="\(.*\)"/\1/p' | head -1)"
        du -sh "$BUILD" "$ROOT/build-data" 2>/dev/null || true
        ;;
    help|--help|-h)
        usage
        ;;
    *)
        echo "Unknown command: $cmd" >&2
        usage 1
        ;;
esac
