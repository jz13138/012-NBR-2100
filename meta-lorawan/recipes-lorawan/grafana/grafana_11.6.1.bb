SUMMARY = "Grafana time-series dashboard (upstream armhf binary)"
DESCRIPTION = "Grafana OSS 11.6.1 for ARM hard-float, repackaged from the \
upstream apt.grafana.com .deb (statically linked binary). Provisioned \
with the local InfluxDB datasource and a LoRaWAN device-parameter \
dashboard; served over HTTPS with the portal's self-signed certificate."
HOMEPAGE = "https://grafana.com/"
LICENSE = "AGPL-3.0-only"
LIC_FILES_CHKSUM = "file://LICENSE;md5=eb1e647870add0502f8f010b19de32af"

SRC_URI = "https://apt.grafana.com/pool/main/g/grafana/grafana_${PV}_armhf.deb;downloadfilename=grafana_${PV}_armhf.deb \
           file://LICENSE \
           file://grafana.ini \
           file://grafana.init \
           file://influxdb-datasource.yaml \
           file://dashboard.yaml \
           file://lorawan-dashboard.json \
           "
SRC_URI[sha256sum] = "f2f6e6b1bae31f9ac480b86fb94b5c416170e897a54c7fcba5b317a55b1882c8"

# Grafana only ships armhf binaries via its Debian repository (the
# tarball downloads no longer include linux-armhf).
COMPATIBLE_HOST = "arm.*-linux.*"

# BitBake's unpacker extracts the .deb (ar + data.tar) directly into
# ${WORKDIR}/sources (usr/share/grafana/... plus our file:// items).
S = "${UNPACKDIR}"

# Upstream Grafana binaries are shipped stripped.
INSANE_SKIP:${PN} += "already-stripped"

inherit update-rc.d

INITSCRIPT_NAME = "grafana"
INITSCRIPT_PARAMS = "defaults 92 8"

do_install() {
    install -d ${D}${datadir}/grafana
    # --no-same-owner: extracted .deb files carry host ownership, which
    # pseudo would otherwise record verbatim (host-contamination QA).
    tar -cf - -C ${UNPACKDIR}/usr/share/grafana . | \
        tar --no-same-owner -xpf - -C ${D}${datadir}/grafana
    # Packaging helper scripts (docker/deb/rpm) are not needed on target
    # and only trigger file-rdeps QA (e.g. /bin/bash).
    rm -rf ${D}${datadir}/grafana/packaging ${D}${datadir}/grafana/npm-artifacts

    install -d ${D}${sysconfdir}/grafana/provisioning/datasources
    install -d ${D}${sysconfdir}/grafana/provisioning/dashboards
    install -m 0644 ${UNPACKDIR}/grafana.ini ${D}${sysconfdir}/grafana/grafana.ini
    install -m 0644 ${UNPACKDIR}/influxdb-datasource.yaml \
        ${D}${sysconfdir}/grafana/provisioning/datasources/influxdb.yaml
    install -m 0644 ${UNPACKDIR}/dashboard.yaml \
        ${D}${sysconfdir}/grafana/provisioning/dashboards/dashboard.yaml
    install -m 0644 ${UNPACKDIR}/lorawan-dashboard.json \
        ${D}${sysconfdir}/grafana/provisioning/dashboards/lorawan.json

    install -d ${D}${sysconfdir}/init.d
    install -m 0755 ${UNPACKDIR}/grafana.init ${D}${sysconfdir}/init.d/grafana

    install -d ${D}${localstatedir}/lib/grafana/plugins
    # No ${localstatedir}/log/grafana: /var/log is volatile on poky
    # (empty-dirs QA); grafana.ini/init create it at runtime.
}

FILES:${PN} += " \
    ${datadir}/grafana \
    ${sysconfdir}/grafana \
    ${localstatedir}/lib/grafana \
    "

CONFFILES:${PN} = "${sysconfdir}/grafana/grafana.ini"
