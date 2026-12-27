SUMMARY = "Mount the ODROID-N2+ micro SD card at /mnt/sdcard"
DESCRIPTION = "SysV init script that mounts the micro SD card \
(/dev/mmcblk0p1, or /dev/mmcblk0 if unpartitioned) at /mnt/sdcard and \
prepares /mnt/sdcard/logs for packet-forwarder and portal logs."

LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

S = "${UNPACKDIR}"
SRC_URI = "file://mount-sdcard.init"

inherit allarch update-rc.d

INITSCRIPT_NAME = "mount-sdcard"
INITSCRIPT_PARAMS = "defaults 05 95"

COMPATIBLE_MACHINE = "odroid-n2plus"

do_install() {
	install -d ${D}${sysconfdir}/init.d
	install -d ${D}/mnt/sdcard/logs
	install -m 0755 ${UNPACKDIR}/mount-sdcard.init ${D}${sysconfdir}/init.d/mount-sdcard
}

FILES:${PN} += "/mnt/sdcard"
