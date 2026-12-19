#!/bin/bash
# Initialise a Yocto build tree for the CM3+ LoRaWAN image.
# Run from anywhere:  ./yocto/setup-build.sh
#
# The BitBake control socket must live on a local filesystem (this workspace
# is an SMB mount, which cannot host AF_UNIX sockets), so TOPDIR is on /tmp
# while TMPDIR / downloads / sstate stay on the roomy workspace disk.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$ROOT/sources"
BUILD="${YOCTO_BUILD:-/tmp/opencode/yocto-build}"
DATA="$ROOT/build-data"
TMPDIR_SETTING="${YOCTO_TMPDIR:-$DATA/tmp}"

mkdir -p "$SRC" "$DATA/tmp" "$DATA/downloads" "$DATA/sstate-cache" /tmp/opencode

# Clone the upstream layers on first use (all tracking master/garburn).
clone_if_missing() {
    [ -d "$SRC/$2/.git" ] || git clone "$1" "$SRC/$2"
}
clone_if_missing https://git.yoctoproject.org/bitbake bitbake
clone_if_missing https://git.yoctoproject.org/openembedded-core openembedded-core
clone_if_missing https://git.openembedded.org/meta-openembedded meta-openembedded
clone_if_missing https://git.yoctoproject.org/meta-raspberrypi meta-raspberrypi
clone_if_missing https://git.yoctoproject.org/meta-yocto meta-yocto

# BitBake master rejects legacy "1"/"0" booleans used in some upstream recipes.
python3 "$ROOT/meta-lorawan/scripts/patch-master-compat.py"

# Ubuntu 24.04 AppArmor blocks the user namespaces BitBake uses for network
# isolation. If needed, run once as root:
#   sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0

export BITBAKEDIR="$SRC/bitbake"
# shellcheck disable=SC1090
source "$SRC/openembedded-core/oe-init-build-env" "$BUILD" >/dev/null

add_layer() {
    grep -qF "$1" "$BUILD/conf/bblayers.conf" || bitbake-layers add-layer "$1"
}

add_layer "$SRC/meta-openembedded/meta-oe"
add_layer "$SRC/meta-openembedded/meta-python"
add_layer "$SRC/meta-openembedded/meta-networking"
add_layer "$SRC/meta-raspberrypi"
add_layer "$SRC/meta-yocto/meta-poky"
add_layer "$ROOT/meta-lorawan"

if ! grep -qF '# ---- meta-lorawan' "$BUILD/conf/local.conf"; then
cat >> "$BUILD/conf/local.conf" <<EOF

# ---- meta-lorawan minimal LoRaWAN gateway ----
MACHINE = "raspberrypi-cm3-emmc"
DISTRO = "poky"
INIT_MANAGER = "sysvinit"

BB_NUMBER_THREADS = "16"
PARALLEL_MAKE = "-j 16"

TMPDIR = "$TMPDIR_SETTING"
DL_DIR = "$DATA/downloads"
SSTATE_DIR = "$DATA/sstate-cache"

# Keep the console/rootfs small. No ptest packages in this production
# image (ptest is removed here because ptest.bbclass derives
# PTEST_ENABLED from DISTRO_FEATURES, overriding any local.conf value);
# this also avoids -ptest locale-base-* RDEPENDS QA failures
# (build-deps) now that only en_US.UTF-8 binary locales are generated.
DISTRO_FEATURES:remove = "x11 wayland pulseaudio bluetooth ptest"
IMAGE_FSTYPES = "tar.bz2 wic.bz2 wic.bmap"

# Allow the gateway-bridge Go modules to be resolved during the first build.
BB_NO_NETWORK = "0"
INCOMPATIBLE_LICENSE = ""

# Skip an unrelated meta-oe recipe that is incompatible with bitbake master.
BBMASK += "meta-openembedded/meta-oe/recipes-connectivity/telepathy/.*"

# Generate only en_US.UTF-8 binary locales. Generating all 502 locales
# deterministically aborts pseudo during do_collect_bins_from_locale_tree
# on ZFS: cross-localedef-hardlink hardlinks identical LC_* files across
# locales, which pseudo's inode DB cannot reconcile ("path mismatch").
# This headless gateway needs no other locales.
GLIBC_GENERATE_LOCALES = "en_US.UTF-8"

BB_HASHSERVE_DB_DIR = "\${SSTATE_DIR}"
EOF
fi

echo "Build tree ready: $BUILD"
echo "Next: cd $BUILD && bitbake core-image-lorawan"
