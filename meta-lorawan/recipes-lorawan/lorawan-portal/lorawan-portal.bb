SUMMARY = "LoRaWAN portal: HTTPS dashboard, device dataset, telemetry ingest"
DESCRIPTION = "Python web dashboard (HTTPS, self-signed CA generated on \
first boot) showing ChirpStack status, joined-device dataset with \
read-only and settable parameters, and time-series charts from the \
local SQLite dataset (retention-pruned). Intended for small 2 GB / \
32 GB gateways."
HOMEPAGE = "https://github.com/local/lorawan-portal"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

S = "${UNPACKDIR}"
SRC_URI = " \
    file://lorawan-portal.py \
    file://index.html \
    file://lorawan-portal.conf \
    file://lorawan-portal.init \
    file://lorawan-add-device \
    "

inherit allarch update-rc.d

INITSCRIPT_NAME = "lorawan-portal"
INITSCRIPT_PARAMS = "defaults 91 9"

RDEPENDS:${PN} = "python3-core python3-json python3-html python3-netclient python3-netserver python3-sqlite3 python3-paho-mqtt openssl-bin"

do_install() {
    install -d ${D}${bindir}
    install -m 0755 ${UNPACKDIR}/lorawan-portal.py ${D}${bindir}/lorawan-portal
    install -m 0755 ${UNPACKDIR}/lorawan-add-device ${D}${bindir}/lorawan-add-device

    install -d ${D}${datadir}/lorawan-portal
    install -m 0644 ${UNPACKDIR}/index.html ${D}${datadir}/lorawan-portal/index.html

    install -d ${D}${sysconfdir}/init.d
    install -m 0755 ${UNPACKDIR}/lorawan-portal.init ${D}${sysconfdir}/init.d/lorawan-portal
    install -m 0644 ${UNPACKDIR}/lorawan-portal.conf ${D}${sysconfdir}/lorawan-portal.conf

    # Runtime state (certificates generated on first boot, dataset DB).
    install -d ${D}${sysconfdir}/lorawan-portal/ssl
    install -d ${D}${localstatedir}/lib/lorawan-portal
}

CONFFILES:${PN} = "${sysconfdir}/lorawan-portal.conf"
