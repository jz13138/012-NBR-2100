SUMMARY = "SD-card installer image for the ODROID-N2+ LoRaWAN gateway"
DESCRIPTION = "Boots from the micro SD card (U-Boot boot_targets=mmc0), \
writes core-image-lorawan to the internal eMMC, grows the root partition \
and ext4 filesystem to the full eMMC capacity, and invalidates the SD \
bootloader so the installed system only boots from internal eMMC."

require recipes-core/images/core-image-minimal.bb

inherit lorawan-issue

IMAGE_FEATURES += "ssh-server-dropbear empty-root-password allow-empty-password allow-root-login"
IMAGE_FEATURES:remove = "package-management"

# Keep up with the target image when its optional HDMI GUI is enabled:
# the embedded target WIC grows considerably.
LORAWAN_HDMI_GUI ?= "0"
IMAGE_ROOTFS_SIZE = "${@bb.utils.contains('LORAWAN_HDMI_GUI', '1', '1048576', '524288', d)}"

IMAGE_INSTALL += " \
    odroid-installer \
    bzip2 \
    parted \
    e2fsprogs-resize2fs \
    e2fsprogs-e2fsck \
    util-linux-findmnt \
    util-linux-blockdev \
    util-linux-blkid \
    util-linux-fdisk \
    "

# The installer carries the target image built for MACHINE=odroid-n2plus.
TARGET_WIC = "${DEPLOY_DIR}/images/odroid-n2plus/core-image-lorawan-odroid-n2plus.rootfs.wic.bz2"

python do_check_target_image() {
    import os
    wic = d.getVar("TARGET_WIC")
    if not os.path.isfile(wic):
        bb.fatal("Target image %s not found. Build it first:\n"
                 "  MACHINE=odroid-n2plus bitbake core-image-lorawan" % wic)
}
addtask check_target_image before do_rootfs

embed_target_image() {
    install -d ${IMAGE_ROOTFS}/opt/install
    install -m 0644 ${TARGET_WIC} \
        ${IMAGE_ROOTFS}/opt/install/core-image-lorawan-odroid-n2plus.rootfs.wic.bz2
}
IMAGE_PREPROCESS_COMMAND:prepend = "embed_target_image "
