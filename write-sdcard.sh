#!/bin/bash
# Write the LoRaWAN installer image to the microSD card.
#
# The installer image is the WIC built for MACHINE=odroid-n2plus-installer
# (boot_targets=mmc0, embeds the target core-image-lorawan WIC).  Writing it
# to the card lets the ODROID-N2+ BootROM boot the installer from microSD and
# flash the internal eMMC.
#
# Usage:
#   ./write-sdcard.sh                     # detect the card, write, verify
#   ./write-sdcard.sh --device /dev/sdb   # explicit device
#   ./write-sdcard.sh --build             # rebuild the installer first
#   ./write-sdcard.sh --verify-only       # only check an already-written card
#   ./write-sdcard.sh --image FILE        # use a specific WIC
#   ./write-sdcard.sh --force             # skip the confirmation prompt
#
# Safety: only USB-attached whole disks that do not hold the root filesystem
# or the build tree are offered, the card must be 1..512 GiB, and the device
# is shown with model/size/serial for confirmation before anything is written.
#
# Environment:
#   YOCTO_BUILD   build directory (default /tmp/opencode/yocto-build)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD="${YOCTO_BUILD:-/tmp/opencode/yocto-build}"
DEPLOY="$ROOT/build-data/tmp/deploy/images"
IMG="$DEPLOY/odroid-n2plus-installer/core-image-lorawan-installer-odroid-n2plus-installer.rootfs.wic.bz2"
TARGET_WIC="$DEPLOY/odroid-n2plus/core-image-lorawan-odroid-n2plus.rootfs.wic.bz2"
MT="$ROOT/build-data/tmp/sysroots-components/x86_64/mtools-native/usr/bin"
MIN_BYTES=$((1 * 1024 * 1024 * 1024))
MAX_BYTES=$((512 * 1024 * 1024 * 1024))

DEVICE=""
DO_BUILD=0
VERIFY_ONLY=0
FORCE=0

usage() {
    sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'
    exit "${1:-0}"
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        -d|--device)     DEVICE="${2:-}"; shift 2 ;;
        --device=*)      DEVICE="${1#*=}"; shift ;;
        -i|--image)      IMG="${2:-}"; shift 2 ;;
        --image=*)       IMG="${1#*=}"; shift ;;
        -b|--build)      DO_BUILD=1; shift ;;
        -n|--verify-only) VERIFY_ONLY=1; shift ;;
        -f|--force)      FORCE=1; shift ;;
        -h|--help)       usage 0 ;;
        *) echo "Unknown option: $1" >&2; usage 1 ;;
    esac
done

die() { echo "ERROR: $*" >&2; exit 1; }
info() { printf '%s\n' "$*"; }
ok() { printf '  \033[32mOK\033[0m   %s\n' "$*"; }
warn() { printf '  \033[33mWARN\033[0m  %s\n' "$*"; }
step() { printf '\n\033[1m%s\033[0m\n' "$*"; }

command -v bzcat >/dev/null || die "bzcat not found"
command -v lsblk >/dev/null || die "lsblk not found"

# Resolve the whole disk that holds a given path (for safety exclusions).
disk_of_path() {
    local src
    src=$(findmnt -no SOURCE --target "$1" 2>/dev/null || true)
    [ -n "$src" ] || return 1
    src=$(readlink -f "$src")
    lsblk -s -n -o NAME,TYPE "$src" 2>/dev/null \
        | awk '$2=="disk"{print "/dev/"$1; exit}'
}

ROOT_DISK="$(disk_of_path / || true)"
BUILD_DISK="$(disk_of_path "$ROOT" || true)"

step "1. Installer image"

if [ "$DO_BUILD" -eq 1 ]; then
    "$ROOT/dev-build.sh" installer
fi

[ -f "$IMG" ] || die "installer image not found: $IMG
Build it first with: ./dev-build.sh installer   (or pass --build)"
[ -f "$TARGET_WIC" ] || warn "target WIC not found (only needed for the size check): $TARGET_WIC"

IMAGE_BYTES=$(stat -Lc %s "$IMG")
info "  image : $IMG"
info "  size  : $IMAGE_BYTES bytes"
info "  target: $TARGET_WIC"

step "2. Select the microSD card"

if [ -z "$DEVICE" ]; then
    mapfile -t CANDS < <(
        # -b gives sizes in bytes without needing root.
        lsblk -b -d -n -o NAME,SIZE,TYPE,TRAN,MODEL 2>/dev/null |
        while read -r name bytes type tran model; do
            [ "$type" = "disk" ] || continue
            [ "$tran" = "usb" ] || continue
            dev="/dev/$name"
            [ "$dev" = "$ROOT_DISK" ] && continue
            [ "$dev" = "$BUILD_DISK" ] && continue
            [ "$bytes" -ge "$MIN_BYTES" ] || continue
            [ "$bytes" -le "$MAX_BYTES" ] || continue
            printf '%s\t%s\t%s\n' "$dev" "$bytes" "${model:-unknown}"
        done
    )

    if [ "${#CANDS[@]}" -eq 0 ]; then
        die "no candidate USB card found.
Insert the microSD card into the host reader and run again, or pass --device /dev/sdX."
    fi
    if [ "${#CANDS[@]}" -gt 1 ]; then
        info "  multiple candidates found:"
        i=1
        for c in "${CANDS[@]}"; do
            printf '    %d) %s\n' "$i" "$c"
            i=$((i + 1))
        done
        die "several removable disks found; pass --device /dev/sdX"
    fi
    DEVICE="$(printf '%s' "${CANDS[0]}" | cut -f1)"
fi

[ -b "$DEVICE" ] || die "not a block device: $DEVICE"
[ "$(lsblk -d -n -o TYPE "$DEVICE")" = "disk" ] || die "$DEVICE is a partition, not a whole disk"
[ "$DEVICE" != "$ROOT_DISK" ] || die "refusing to write to the root filesystem disk ($DEVICE)"
[ "$DEVICE" != "$BUILD_DISK" ] || die "refusing to write to the build tree disk ($DEVICE)"

CARD_BYTES=$(lsblk -b -d -n -o SIZE "$DEVICE" | tr -d ' ')
[ -n "$CARD_BYTES" ] || CARD_BYTES=$(sudo blockdev --getsize64 "$DEVICE" 2>/dev/null || echo 0)
[ "$CARD_BYTES" -gt 0 ] || die "$DEVICE reports no capacity (is a card inserted?)"
[ "$CARD_BYTES" -ge "$MIN_BYTES" ] || die "$DEVICE is smaller than 1 GiB ($CARD_BYTES bytes)"
[ "$CARD_BYTES" -le "$MAX_BYTES" ] || die "$DEVICE is larger than 512 GiB ($CARD_BYTES bytes)"
[ "$CARD_BYTES" -ge "$IMAGE_BYTES" ] || die "$DEVICE is too small for the image"

info "  device: $DEVICE"
info "  size  : $(numfmt --to=iec-i "$CARD_BYTES" 2>/dev/null || echo "$CARD_BYTES") ($CARD_BYTES bytes)"
info "  model : $(lsblk -d -n -o MODEL "$DEVICE")"
info "  serial: $(lsblk -d -n -o SERIAL "$DEVICE")"

if [ "$VERIFY_ONLY" -eq 0 ] && [ "$FORCE" -eq 0 ]; then
    printf '\nThis will ERASE all data on %s and write the installer image.\n' "$DEVICE"
    read -r -p 'Type "yes" to continue: ' answer
    [ "$answer" = "yes" ] || die "aborted"
fi

# Unmount any partitions that were auto-mounted.
for part in "${DEVICE}"?*; do
    [ -b "$part" ] || continue
    sudo umount "$part" 2>/dev/null || true
done
udisksctl unmount -b "${DEVICE}1" 2>/dev/null || true

step "3. Write image"
if [ "$VERIFY_ONLY" -eq 1 ]; then
    info "  verify-only: not writing"
else
    sudo wipefs -a "$DEVICE" >/dev/null 2>&1 || true
    bzcat "$IMG" | sudo dd of="$DEVICE" bs=4M conv=fsync status=progress
    sudo sync
    sudo partprobe "$DEVICE" 2>/dev/null || true
    sudo udevadm settle
    sleep 2
fi

step "4. Verify card"

# Wait for the partitions to appear.
for _ in $(seq 1 20); do
    [ -b "${DEVICE}1" ] && [ -b "${DEVICE}2" ] && break
    sleep 1
done
[ -b "${DEVICE}1" ] || die "boot partition ${DEVICE}1 did not appear"
[ -b "${DEVICE}2" ] || die "rootfs partition ${DEVICE}2 did not appear"

# The U-Boot environment string is NUL/space padded, so trim whitespace
# before comparing (strings prints "boot_targets=mmc0 " with a trailing
# space).
BOOT_TARGETS=$(sudo dd if="$DEVICE" bs=1M count=4 status=none 2>/dev/null \
    | strings | sed -n 's/^boot_targets=//p' | head -n1 | tr -d '[:space:]')
if [ "$BOOT_TARGETS" = "mmc0" ]; then
    ok "FIP boot_targets=mmc0"
else
    die "unexpected FIP boot target: ${BOOT_TARGETS:-<none>}"
fi

if [ -x "$MT/mtype" ]; then
    EXTLINUX=$(sudo "$MT/mtype" -i "${DEVICE}@@4194304" ::/extlinux/extlinux.conf 2>/dev/null || true)
    printf '%s' "$EXTLINUX" | grep -q 'root=PARTUUID=076c4a2a-02' \
        && ok "extlinux.conf present" \
        || warn "extlinux.conf missing or unexpected"
    printf '%s' "$EXTLINUX" | grep -q 'console=ttyAML0,115200' \
        && ok "console ttyAML0" \
        || warn "console setting missing in extlinux.conf"
else
    warn "mtools not found, skipping extlinux check"
fi

MNT=/mnt/sd-verify.$$
sudo mkdir -p "$MNT"
if sudo mount -o ro "${DEVICE}2" "$MNT" 2>/dev/null; then
    EMB="$MNT/opt/install/core-image-lorawan-odroid-n2plus.rootfs.wic.bz2"
    if [ -f "$EMB" ] && [ -f "$TARGET_WIC" ]; then
        EMB_BYTES=$(stat -Lc %s "$EMB")
        DEP_BYTES=$(stat -Lc %s "$TARGET_WIC")
        if [ "$EMB_BYTES" = "$DEP_BYTES" ]; then
            ok "embedded target WIC matches deploy ($EMB_BYTES bytes)"
        else
            warn "embedded target WIC $EMB_BYTES != deploy $DEP_BYTES (rebuild installer)"
        fi
    else
        warn "embedded target WIC not found on card"
    fi
    if [ -f "$MNT/usr/bin/odroid-install" ]; then
        grep -q 'rereadpt()' "$MNT/usr/bin/odroid-install" \
            && ok "installer script has partition-reread retry" \
            || warn "installer script looks outdated"
    fi
    sudo umount "$MNT"
else
    warn "could not mount ${DEVICE}2 read-only"
fi
rmdir "$MNT" 2>/dev/null || true

sudo e2fsck -fn "${DEVICE}2" >/dev/null 2>&1 \
    && ok "ext4 filesystem clean" \
    || warn "e2fsck reported issues on ${DEVICE}2"

step "5. Done"
info "  Card is ready. Move it to the ODROID-N2+ (boot switch = MMC) and power on."
info "  If the eMMC boots first, interrupt U-Boot and run:"
info "      setenv boot_targets mmc0"
info "      boot"
info "  Then let the installer run (do not press Enter in the 10 s window)."
