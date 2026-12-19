SUMMARY = "ChirpStack gateway bridge (Semtech UDP)"
DESCRIPTION = "Bridges Semtech UDP packets from an SX130x packet forwarder to \
ChirpStack over MQTT."
HOMEPAGE = "https://www.chirpstack.io/"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://src/${GO_IMPORT}/LICENSE;md5=bc4546f147d6f9892ca1b7d23bf41196"

GO_IMPORT = "github.com/brocaar/chirpstack-gateway-bridge"
GO_INSTALL = "${GO_IMPORT}/cmd/chirpstack-gateway-bridge"

SRC_URI = "git://github.com/chirpstack/chirpstack-gateway-bridge.git;protocol=https;branch=master;tag=v${PV};destsuffix=${GO_SRCURI_DESTSUFFIX} \
           file://chirpstack-gateway-bridge.toml \
           file://chirpstack-gateway-bridge.init \
           "
SRCREV = "b63e296047216c10916b1d4b15f7b5ee800f62c0"

inherit go-mod update-rc.d

# Go modules are resolved at compile time in this minimal recipe. For a fully
# offline build, run `bitbake -c update_modules chirpstack-gateway-bridge`
# with inherit go-mod-update-modules and require the generated *-go-mods.inc.
do_compile[network] = "True"
CGO_ENABLED = "False"

# The -dev package ships the Go module source tree; some vendored scripts
# have bash shebangs, triggering a false-positive file-rdeps QA error.
INSANE_SKIP:${PN}-dev += "file-rdeps"

INITSCRIPT_NAME = "chirpstack-gateway-bridge"
INITSCRIPT_PARAMS = "defaults 89 11"

RDEPENDS:${PN} = "mosquitto"

do_install:append() {
    install -d ${D}${sysconfdir}/chirpstack-gateway-bridge
    install -d ${D}${sysconfdir}/init.d
    install -m 0644 ${UNPACKDIR}/chirpstack-gateway-bridge.toml \
        ${D}${sysconfdir}/chirpstack-gateway-bridge/chirpstack-gateway-bridge.toml
    install -m 0755 ${UNPACKDIR}/chirpstack-gateway-bridge.init \
        ${D}${sysconfdir}/init.d/chirpstack-gateway-bridge
}

CONFFILES:${PN} = "${sysconfdir}/chirpstack-gateway-bridge/chirpstack-gateway-bridge.toml"
