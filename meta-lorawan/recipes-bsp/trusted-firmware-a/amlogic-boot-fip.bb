SUMMARY = "Pre-Built Amlogic FIP Binaries distributed in U-Boot"
PROVIDES = "virtual/trusted-firmware-a"

LICENSE = "Proprietary"

DEPENDS = "u-boot python3-native"

# TOFIX only build on x86_64 host

PACKAGE_ARCH = "${MACHINE_ARCH}"

COMPATIBLE_MACHINE = ""
COMPATIBLE_MACHINE:odroid-n2plus = "odroid-n2plus"
COMPATIBLE_MACHINE:odroid-n2plus-installer = "odroid-n2plus-installer"

MODEL:odroid-n2plus = "odroid-n2-plus"
MODEL:odroid-n2plus-installer = "odroid-n2-plus"

LIC_FILES_CHKSUM = "file://LICENSE;md5=2dbd68496cc5ed3e68e855100cb86363"

SRC_URI = "git://github.com/LibreELEC/amlogic-boot-fip.git;protocol=https;branch=master"
SRCREV = "c4bf0e3b1ab1246c3176d6c3e420a5e1cdf40c4e"

B = "${WORKDIR}/build"

inherit deploy

do_compile () {
	mkdir -p ${B} ${B}/tmp
	(cd ${S} ; ./build-fip.sh ${MODEL} ${DEPLOY_DIR_IMAGE}/u-boot.bin ${B} ${B}/tmp)
}
do_compile[depends] += "u-boot:do_deploy"
do_compile[cleandirs] = "${B}"

do_deploy () {
    install ${B}/u-boot.bin.sd.bin ${DEPLOYDIR}/u-boot.bin.sd.bin
    install ${B}/u-boot.bin ${DEPLOYDIR}/u-boot.bin.mmc.bin
    if [ -e ${B}/u-boot.bin.usb.bl2 ]; then
	    install ${B}/u-boot.bin.usb.bl2 ${DEPLOYDIR}/u-boot.bin.usb.bl2
    fi
    if [ -e ${B}/u-boot.bin.usb.tpl ]; then
	    install ${B}/u-boot.bin.usb.tpl ${DEPLOYDIR}/u-boot.bin.usb.tpl
    fi
}

addtask deploy after do_compile
