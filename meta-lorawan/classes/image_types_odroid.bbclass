# Copyright OpenEmbedded Contributors
#
# SPDX-License-Identifier: MIT

inherit image_types

# The Amlogic FIP recipe provides virtual/trusted-firmware-a and
# deploys the u-boot binaries that are embedded into the wic image.
DEPENDS:wic:append = " virtual/trusted-firmware-a"

WIC_COMMAND = "wic_command_odroid_n2"

wic_command_odroid_n2 () {
	dd if=${DEPLOY_DIR_IMAGE}/u-boot.bin.sd.bin of=$out.wic conv=notrunc bs=1 count=440
	dd if=${DEPLOY_DIR_IMAGE}/u-boot.bin.sd.bin of=$out.wic conv=notrunc bs=512 skip=1 seek=1
}

IMAGE_CMD:wic:append () {
	${WIC_COMMAND}
}

# The FIP blob lives in DEPLOY_DIR_IMAGE; also make sure the wic
# native tools (mtools for the vfat boot partition, dosfstools for
# ext4) are available, and that the FIP recipe has run.
do_image_wic[depends] += "virtual/kernel:do_deploy amlogic-boot-fip:do_deploy mtools-native:do_populate_sysroot dosfstools-native:do_populate_sysroot"
