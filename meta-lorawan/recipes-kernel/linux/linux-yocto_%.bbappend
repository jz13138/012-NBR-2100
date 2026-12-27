FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

# ODROID-N2+ (Amlogic S922X): SPI for the Waveshare SX1302 HAT, PCF8563 RTC,
# Ethernet PHY and the G12A clock/pinctrl/pwm drivers.
SRC_URI:append:odroid-n2plus = " \
    file://odroid-n2plus.cfg \
    file://0001-arm64-dts-amlogic-odroid-n2-plus-enable-uart_A-and-spicc0.patch \
    "
SRC_URI:append:odroid-n2plus-installer = " \
    file://odroid-n2plus.cfg \
    file://0001-arm64-dts-amlogic-odroid-n2-plus-enable-uart_A-and-spicc0.patch \
    "

# kernel-yocto cannot find a BSP defconfig for our custom machine names.
KBUILD_DEFCONFIG:odroid-n2plus = "defconfig"
KBUILD_DEFCONFIG:odroid-n2plus-installer = "defconfig"

# Our custom machines have no BSP .scc in the kernel-meta tree, so the
# kernel-yocto class finds no BSP definition and, because a defconfig is
# present, runs merge_config.sh with -n (allnoconfig). That drops every
# default-y option the arm64 defconfig does not spell out -- most fatally
# CONFIG_BINFMT_ELF/BINFMT_SCRIPT, which left the kernel unable to exec
# anything ("Starting init: /sbin/init exists but couldn't execute it
# (error -8)"). Force alldefconfig so missing symbols take their Kconfig
# defaults, as with a normal "make defconfig".
KCONFIG_MODE:odroid-n2plus = "alldefconfig"
KCONFIG_MODE:odroid-n2plus-installer = "alldefconfig"

# OE-core's linux-yocto only lists its qemu reference machines.
COMPATIBLE_MACHINE:odroid-n2plus = "odroid-n2plus"
COMPATIBLE_MACHINE:odroid-n2plus-installer = "odroid-n2plus-installer"
