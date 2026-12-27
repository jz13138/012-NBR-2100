SUMMARY = "Minimal Linux image for an ODROID-N2+ / Raspberry Pi CM3+ LoRaWAN gateway"
DESCRIPTION = "A small, headless Linux image containing ChirpStack v4, an \
MQTT/UDP gateway bridge and a simple LoRaWAN portal. On the ODROID-N2+ it \
also includes the Waveshare SX1302 HAT packet forwarder and micro SD logging; \
SQLite keeps the BOM small; Redis handles the device-session cache."

require recipes-core/images/core-image-minimal.bb

inherit lorawan-issue

# Empty root password (the modern equivalent of the old debug-tweaks
# feature): serial/SSH root login without a password prompt.
# Development convenience only; set a real root password (passwd)
# before any production deployment.
IMAGE_FEATURES += "ssh-server-dropbear empty-root-password allow-empty-password allow-root-login"

IMAGE_INSTALL += "packagegroup-lorawan"

# Optional HDMI kiosk GUI: Weston (Wayland/DRM) + WebKitGTK browser in
# fullscreen kiosk mode showing the LoRaWAN portal HTTPS UI on HDMI,
# controlled with USB keyboard/mouse. Enable in local.conf with:
#   LORAWAN_HDMI_GUI = "1"
# (requires wayland + opengl in DISTRO_FEATURES; see setup-build.sh).
LORAWAN_HDMI_GUI ?= "0"

python __anonymous() {
    if d.getVar('LORAWAN_HDMI_GUI') == '1' and d.getVar('MACHINE') == 'odroid-n2plus':
        feats = (d.getVar('DISTRO_FEATURES') or '').split()
        for f in ('wayland', 'opengl'):
            if f not in feats:
                bb.fatal("LORAWAN_HDMI_GUI=1 requires '%s' in DISTRO_FEATURES "
                         "(check setup-build.sh / local.conf)" % f)
}

IMAGE_INSTALL:append:odroid-n2plus = "${@bb.utils.contains('LORAWAN_HDMI_GUI', '1', ' lorawan-kiosk', '', d)}"

# 32 GB eMMC: keep a modest rootfs so flashing stays quick, but leave plenty
# of room at runtime for the SQLite database and logs. The optional GUI
# (Weston/WebKitGTK) needs considerably more space.
IMAGE_ROOTFS_SIZE = "${@bb.utils.contains('LORAWAN_HDMI_GUI', '1', '1048576', '262144', d)}"

# No package manager in the field image.
IMAGE_FEATURES:remove = "package-management"
