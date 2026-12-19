# Localhost-only InfluxDB for the portal/Grafana time-series stack.
# The portal writes device readings to the "lorawan" database and
# Grafana reads them; neither needs LAN exposure or auth on the box.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

SRC_URI += "file://influxdb.conf"

do_install:append() {
    install -m 0644 ${UNPACKDIR}/influxdb.conf ${D}${sysconfdir}/influxdb/influxdb.conf
}
