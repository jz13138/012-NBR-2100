SUMMARY = "libgpiod v2 reset/power helper for the Waveshare SX1302 HAT"
DESCRIPTION = "Resident helper that requests the HAT control GPIOs through the \
libgpiod v2 character-device API and applies the SX1302/SX1261/AD5338R \
reset sequence. Invoked by /usr/bin/reset_lgw.sh from lora_pkt_fwd."

LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

S = "${UNPACKDIR}"
SRC_URI = "file://sx1302-gpio.c"

DEPENDS = "libgpiod"
# libgpiod is runtime-renamed to libgpiod3; depending on the recipe package
# name here pulls in the renamed runtime package transitively.
RDEPENDS:${PN} = "libgpiod"

COMPATIBLE_MACHINE = "odroid-n2plus"

do_compile() {
	${CC} ${CFLAGS} ${LDFLAGS} -o ${B}/sx1302-gpio \
		${UNPACKDIR}/sx1302-gpio.c -lgpiod
}

do_install() {
	install -d ${D}${bindir}
	install -m 0755 ${B}/sx1302-gpio ${D}${bindir}/sx1302-gpio
}
