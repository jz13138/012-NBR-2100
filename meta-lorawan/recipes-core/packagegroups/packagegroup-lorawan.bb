SUMMARY = "Minimal LoRaWAN gateway software bundle"

inherit packagegroup

RDEPENDS:${PN} = " \
    chirpstack \
    chirpstack-gateway-bridge \
    lorawan-portal \
    mosquitto \
    redis \
    influxdb \
    grafana \
    kernel-modules \
    "
