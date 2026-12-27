SUMMARY = "Minimal LoRaWAN gateway software bundle"

inherit packagegroup

RDEPENDS:${PN} = " \
    chirpstack \
    chirpstack-gateway-bridge \
    lorawan-portal \
    mosquitto \
    redis \
    kernel-modules \
    dhcpcd \
    avahi-daemon \
    "

# ODROID-N2+ with the Waveshare SX1302 LoRaWAN Gateway HAT.
RDEPENDS:${PN}:append:odroid-n2plus = " \
    sx1302-packet-forwarder \
    sx1302-gpio \
    sd-mount \
    "
