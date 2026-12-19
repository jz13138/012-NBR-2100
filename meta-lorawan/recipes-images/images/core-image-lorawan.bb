SUMMARY = "Minimal Linux image for a Raspberry Pi CM3+ LoRaWAN gateway"
DESCRIPTION = "A small, headless Linux image containing ChirpStack v4, an \
MQTT/UDP gateway bridge and a simple LoRaWAN portal. SQLite keeps the BOM \
small; Redis handles the device-session cache."

require recipes-core/images/core-image-minimal.bb

IMAGE_FEATURES += "ssh-server-dropbear"

IMAGE_INSTALL += "packagegroup-lorawan"

# 32 GB eMMC: keep a modest rootfs so flashing stays quick, but leave plenty
# of room at runtime for the SQLite database and logs.
IMAGE_ROOTFS_SIZE = "1048576"

# No package manager in the field image.
IMAGE_FEATURES:remove = "package-management"
