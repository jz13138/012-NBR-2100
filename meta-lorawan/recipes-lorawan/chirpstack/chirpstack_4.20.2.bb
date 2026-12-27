SUMMARY = "ChirpStack LoRaWAN network server (SQLite build)"
DESCRIPTION = "ChirpStack v4 combines the network server, application server \
and web UI in a single Rust binary. This recipe builds it with the SQLite \
backend so the image needs no PostgreSQL server; Redis is still used for the \
device-session cache."
HOMEPAGE = "https://www.chirpstack.io/"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://LICENSE;md5=e52a56a5b272102f5f53d67fdc2dd122"

SRC_URI = "git://github.com/chirpstack/chirpstack.git;protocol=https;branch=master;tag=v${PV} \
           file://chirpstack.toml \
           file://chirpstack.init \
           file://0001-disable-rquickjs-bindgen.patch \
           "
SRCREV = "fbdd5bf76b67807670a0240b11bffc7034ac09d5"

# Let bitbake use its default S = sources/chirpstack-4.20.2 (the git
# fetcher names the checkout <name>-<PV> without destsuffix). This matches
# where LICENSE, chirpstack/Cargo.toml and configuration/ actually live.
CARGO_SRC_DIR = "chirpstack"

# Build only the server crate, using SQLite instead of the default PostgreSQL
# backend. PACKAGECONFIG_CONFARGS is passed straight to `cargo build` by
# OE-core's cargo.bbclass. meta-oe provides protoc for prost/tonic.
PACKAGECONFIG ??= "sqlite"
PACKAGECONFIG[sqlite] = "--no-default-features --features sqlite,,"

DEPENDS = "protobuf-native cmake-native pkgconfig-native virtual-libc-dev sqlite3"
RDEPENDS:${PN} = "redis"

export PROTOC = "${STAGING_BINDIR_NATIVE}/protoc"

inherit cargo update-rc.d

# The rquickjs bindgen patch changes Cargo.toml, so --frozen would reject
# the lockfile mismatch. Use --offline (crates are already vendored) instead.
# Must be set after inherit cargo because cargo_common.bbclass overrides
# CARGO_BUILD_FLAGS unconditionally.
CARGO_BUILD_FLAGS = "-v --offline --target ${RUST_HOST_SYS} --profile=${CARGO_PROFILE} --manifest-path=${CARGO_MANIFEST_PATH}"

INITSCRIPT_NAME = "chirpstack"
INITSCRIPT_PARAMS = "defaults 90 10"

require ${BPN}-crates.inc

# rquickjs-sys ships pre-generated bindings for the upstream Rust triples
# (aarch64-unknown-linux-gnu, armv7-unknown-linux-gnueabihf) but the Yocto
# targets are aarch64-poky-linux-gnu / armv7-poky-linux-gnueabihf. Symlink
# the compatible bindings so the include!() macro finds them (bindgen is
# disabled).
do_configure:append() {
    local bindings="${UNPACKDIR}/cargo_home/bitbake/rquickjs-sys-0.14.0/src/bindings"
    local pair want have
    for pair in \
        "aarch64-poky-linux-gnu:aarch64-unknown-linux-gnu" \
        "armv7-poky-linux-gnueabihf:armv7-unknown-linux-gnueabihf"; do
        want="${pair%%:*}"
        have="${pair##*:}"
        if [ -d "${bindings}" ] && [ -f "${bindings}/${have}.rs" ] && \
           [ ! -f "${bindings}/${want}.rs" ]; then
            ln -sf "${have}.rs" "${bindings}/${want}.rs"
        fi
    done

    # rust-embed requires ../ui/build to exist. Create a minimal placeholder
    # so the server compiles without the full npm UI build. The portal is our
    # primary UI; the embedded web UI is optional.
    local uibuild="${S}/ui/build"
    if [ ! -d "${uibuild}" ]; then
        mkdir -p "${uibuild}"
        printf '<!doctype html><html><body><h1>ChirpStack</h1><p>Minimal image: web UI not included. Use the LoRaWAN portal on port 443 or the REST API on port 8080.</p></body></html>' > "${uibuild}/index.html"
    fi
}

do_install:append() {
    install -d ${D}${sysconfdir}/chirpstack
    install -d ${D}${sysconfdir}/init.d
    install -d ${D}${localstatedir}/lib/chirpstack
    # No ${localstatedir}/log/chirpstack here: /var/log is a symlink to
    # /var/volatile/log on poky, and shipping files under /var/volatile
    # fails the empty-dirs QA check. chirpstack.init mkdir -p's it at start.

    # Upstream region definitions (EU868 is enabled in our chirpstack.toml).
    install -m 0644 ${S}/chirpstack/configuration/region_*.toml ${D}${sysconfdir}/chirpstack/

    # Local minimal configuration + sysvinit script.
    install -m 0644 ${UNPACKDIR}/chirpstack.toml ${D}${sysconfdir}/chirpstack/chirpstack.toml
    install -m 0755 ${UNPACKDIR}/chirpstack.init ${D}${sysconfdir}/init.d/chirpstack
}

FILES:${PN} += "${localstatedir}/lib/chirpstack ${sysconfdir}/chirpstack"
CONFFILES:${PN} = "${sysconfdir}/chirpstack/chirpstack.toml"
