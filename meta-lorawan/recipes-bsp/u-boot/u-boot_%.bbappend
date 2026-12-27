FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

# Target image: boot only from the on-board eMMC (mmc 1); SD, USB and
# network boot targets are removed from the U-Boot boot target list.
SRC_URI:append:odroid-n2plus = " \
    file://meson64-mmc-only.patch \
    file://0001-board-odroid-n2-load-DTB-from-boot-partition-root.patch \
    file://autoboot-short-prompt.patch \
    "

# SD-card installer image: boot only from the micro SD card (mmc 0).
SRC_URI:append:odroid-n2plus-installer = " \
    file://meson64-sd-only.patch \
    file://0001-board-odroid-n2-load-DTB-from-boot-partition-root.patch \
    file://autoboot-short-prompt.patch \
    "
