# ODROID-N2+: use the DRM/KMS backend on the HDMI output (via seatd),
# never blank the kiosk display, and install our weston.ini with
# US/German keyboard layouts (toggle: Super+Space).
DEFAULTBACKEND:odroid-n2plus = "drm"
PACKAGECONFIG:append = " no-idle-timeout"

FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:odroid-n2plus = " file://weston.ini"

do_install:append:odroid-n2plus() {
    install -m 0644 ${UNPACKDIR}/weston.ini ${D}${sysconfdir}/xdg/weston/weston.ini
}
