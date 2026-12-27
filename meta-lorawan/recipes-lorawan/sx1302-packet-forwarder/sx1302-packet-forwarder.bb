SUMMARY = "Semtech SX1302 LoRaWAN packet forwarder (Waveshare HAT)"
DESCRIPTION = "Semtech SX1302 HAL and UDP packet forwarder from the Waveshare \
SX1302 LoRaWAN Gateway HAT fork, configured for the ODROID-N2+ and \
chirpstack-gateway-bridge on localhost:1700."

HOMEPAGE = "https://github.com/siuwahzhong/sx1302_hal"
LICENSE = "BSD-3-Clause"
LIC_FILES_CHKSUM = "file://LICENSE.TXT;md5=d2119120bd616e725f4580070bd9ee19"

SRC_URI = " \
    git://github.com/siuwahzhong/sx1302_hal.git;protocol=https;branch=ws-dev \
    file://0001-Makefiles-honour-bitbake-CFLAGS-LDFLAGS.patch \
    file://0001-lora_pkt_fwd-call-absolute-reset_lgw.sh.patch \
    file://global_conf.json \
    file://reset_lgw.sh \
    file://sx1302-packet-forwarder.init \
    "
SRCREV = "fd682035c9f7f90b99edb5992c7617840a282e89"

inherit update-rc.d

INITSCRIPT_NAME = "sx1302-packet-forwarder"
INITSCRIPT_PARAMS = "defaults 92 8"

RDEPENDS:${PN} = "sx1302-gpio"

COMPATIBLE_MACHINE = "odroid-n2plus"

# The upstream Makefiles override CC/AR with $(CROSS_COMPILE)gcc/ar, so pass
# the BitBake toolchain variables on the make command line to keep the target
# sysroot and tuning flags. The Makefile patch preserves BitBake's CFLAGS/LDFLAGS.
do_compile() {
    oe_runmake -C libtools all \
        CROSS_COMPILE="${TARGET_PREFIX}" CC="${CC}" AR="${AR}"
    oe_runmake -C libloragw libloragw.a \
        CROSS_COMPILE="${TARGET_PREFIX}" CC="${CC}" AR="${AR}"
    oe_runmake -C packet_forwarder all \
        CROSS_COMPILE="${TARGET_PREFIX}" CC="${CC}" AR="${AR}"
}

do_install() {
    install -d ${D}${bindir}
    install -m 0755 ${S}/packet_forwarder/lora_pkt_fwd ${D}${bindir}/lora_pkt_fwd
    install -m 0755 ${UNPACKDIR}/reset_lgw.sh ${D}${bindir}/reset_lgw.sh

    install -d ${D}${sysconfdir}/sx1302_hal
    install -m 0644 ${UNPACKDIR}/global_conf.json ${D}${sysconfdir}/sx1302_hal/global_conf.json

    install -d ${D}${sysconfdir}/init.d
    install -m 0755 ${UNPACKDIR}/sx1302-packet-forwarder.init \
        ${D}${sysconfdir}/init.d/sx1302-packet-forwarder
}

CONFFILES:${PN} = "${sysconfdir}/sx1302_hal/global_conf.json"
