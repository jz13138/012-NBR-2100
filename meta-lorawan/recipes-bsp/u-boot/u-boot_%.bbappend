FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

# Boot from the on-board eMMC only: drop the SD (mmc 0) and
# USB/SDMMC (mmc 2) boot targets from the meson64 U-Boot config.
SRC_URI += "file://meson64-mmc-only.patch"
