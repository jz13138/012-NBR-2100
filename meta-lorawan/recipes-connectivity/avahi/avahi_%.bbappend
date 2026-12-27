# Avahi 0.9 in OE-core installs a Debian init script only when sysvinit
# is a DISTRO_FEATURE; this project runs sysvinit but does not enable
# that feature.  Install our own init script and configuration so the
# daemon publishes 012-NBR-2100.local at boot.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

SRC_URI:append = " \
    file://avahi-daemon.init \
    file://avahi-daemon.conf \
    "

inherit update-rc.d

INITSCRIPT_NAME = "avahi-daemon"
INITSCRIPT_PARAMS = "defaults 40 60"

do_install:append() {
    install -d ${D}${sysconfdir}/init.d
    install -m 0755 ${UNPACKDIR}/avahi-daemon.init ${D}${sysconfdir}/init.d/avahi-daemon
    install -d ${D}${sysconfdir}/avahi
    install -m 0644 ${UNPACKDIR}/avahi-daemon.conf ${D}${sysconfdir}/avahi/avahi-daemon.conf
}

FILES:avahi-daemon:append = " ${sysconfdir}/init.d/avahi-daemon"
CONFFILES:avahi-daemon += "${sysconfdir}/avahi/avahi-daemon.conf"
