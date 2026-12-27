# dhcpcd in OE-core only ships systemd units.  This project uses
# sysvinit, so add an init script plus a config that enables IPv4+IPv6.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

SRC_URI:append = " \
    file://dhcpcd.init \
    file://dhcpcd.conf \
    "

inherit update-rc.d

INITSCRIPT_NAME = "dhcpcd"
INITSCRIPT_PARAMS = "defaults 20 80"

# The interface to configure; override in local.conf if needed.
DHCPCD_IFACE ?= "eth0"

do_install:append() {
    install -d ${D}${sysconfdir}/init.d
    install -m 0755 ${UNPACKDIR}/dhcpcd.init ${D}${sysconfdir}/init.d/dhcpcd
    install -m 0644 ${UNPACKDIR}/dhcpcd.conf ${D}${sysconfdir}/dhcpcd.conf
    sed -i "s/^IFACE=.*/IFACE=\"${DHCPCD_IFACE}\"/" ${D}${sysconfdir}/init.d/dhcpcd
}

CONFFILES:${PN} += "${sysconfdir}/dhcpcd.conf"
