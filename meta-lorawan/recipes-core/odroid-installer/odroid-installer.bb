SUMMARY = "ODROID-N2+ eMMC installer tooling"
DESCRIPTION = "Script that writes the target Yocto image from the booted \
micro SD card to the internal eMMC, grows the root partition and ext4 \
filesystem to the full eMMC capacity, and invalidates the SD bootloader so \
that the system afterwards boots only from the internal eMMC."

LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

S = "${UNPACKDIR}"
SRC_URI = " \
    file://odroid-install \
    file://odroid-installer.init \
    "

inherit allarch update-rc.d

INITSCRIPT_NAME = "odroid-installer"
INITSCRIPT_PARAMS = "defaults 99"

COMPATIBLE_MACHINE = "odroid-n2plus-installer"

do_install() {
	install -d ${D}${bindir}
	install -d ${D}${sysconfdir}/init.d
	install -m 0755 ${UNPACKDIR}/odroid-install ${D}${bindir}/odroid-install
	install -m 0755 ${UNPACKDIR}/odroid-installer.init ${D}${sysconfdir}/init.d/odroid-installer
}
