SUMMARY = "HDMI kiosk GUI for the LoRaWAN portal (Weston + WebKitGTK)"
DESCRIPTION = "Fullscreen WebKitGTK browser showing the LoRaWAN portal \
HTTPS UI on the HDMI output under Weston, controlled with USB \
keyboard/mouse. Only installed when LORAWAN_HDMI_GUI=1 (see \
core-image-lorawan.bb)."

LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

S = "${UNPACKDIR}"
SRC_URI = " \
    file://lorawan-kiosk.c \
    file://lorawan-kiosk.init \
    "

inherit pkgconfig update-rc.d

INITSCRIPT_NAME = "lorawan-kiosk"
INITSCRIPT_PARAMS = "defaults 96 9"

COMPATIBLE_MACHINE = "odroid-n2plus"

DEPENDS = "webkitgtk gtk4"

# weston-init brings in the weston user (video/input/render/seat groups);
# seatd provides the seat for the DRM/KMS backend under sysvinit.
RDEPENDS:${PN} = " \
    weston \
    weston-init \
    seatd \
    webkitgtk \
    lorawan-portal \
    "

do_compile() {
    ${CC} ${CFLAGS} ${LDFLAGS} ${UNPACKDIR}/lorawan-kiosk.c \
        -o ${B}/lorawan-kiosk-browser \
        $(pkg-config --cflags --libs webkitgtk-6.0 gtk4)
}

do_install() {
    install -d ${D}${bindir}
    install -m 0755 ${B}/lorawan-kiosk-browser ${D}${bindir}/lorawan-kiosk-browser

    install -d ${D}${sysconfdir}/init.d
    install -m 0755 ${UNPACKDIR}/lorawan-kiosk.init ${D}${sysconfdir}/init.d/lorawan-kiosk
}

FILES:${PN} += "${bindir} ${sysconfdir}/init.d"
