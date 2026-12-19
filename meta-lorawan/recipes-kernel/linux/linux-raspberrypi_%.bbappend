FILESPATH:prepend := "${THISDIR}/files:"

SRC_URI += "file://lorawan-spi.cfg"

# kernel-yocto cannot find a BSP defconfig for our custom machine name.
KBUILD_DEFCONFIG:raspberrypi-cm3-emmc = "bcm2709_defconfig"
