# NBR-2100 — LoRaWAN Gateway Image (Yocto / Poky)

A Yocto Project layer (`meta-lorawan`) that builds a minimal, headless Linux
image for a **Raspberry Pi Compute Module 3+ (2 GB RAM, 32 GB eMMC)** running
**ChirpStack v4** as a LoRaWAN network/application server, with an HTTPS
status portal, per-device telemetry dataset, and Grafana/InfluxDB time-series
visualisation. sysvinit only — no systemd, no X11/Wayland, no package manager
in the field image.

## Scope / features

| Component | Role | Notes |
|---|---|---|
| Linux kernel (Raspberry Pi vendor tree, 6.18.33-v7) | SPI enabled for SX1301/SX1302 concentrators | `CONFIG_SPI_SPIDEV` via fragment |
| **ChirpStack 4.20.2** | Network + application server, REST/gRPC API on `:8080` | SQLite backend (no PostgreSQL), embedded web UI is a placeholder page |
| **chirpstack-gateway-bridge 4.1.2** | Semtech UDP ↔ MQTT bridge | Go binary, MQTT to local Mosquitto |
| **lorawan-portal** | HTTPS status/device dashboard on `:8081` | Python stdlib only; see below |
| **InfluxDB 1.13.2** | Time-series storage (`lorawan` DB) | meta-oe recipe, localhost only |
| **Grafana 11.6.1** | Time-series dashboards on `:3000` (HTTPS) | Upstream armhf binary repackaged; InfluxDB datasource + LoRaWAN dashboard provisioned |
| Redis + Mosquitto | ChirpStack session cache / MQTT bus | Small upstream recipes |

**Portal:** HTTPS with a self-signed root CA generated on first boot
(download at `/ca.crt`, button on the dashboard; server cert shared with
Grafana). Subscribes to ChirpStack MQTT join/uplink events: new devices get a
dataset row on first join (or first uplink), readings are stored in SQLite
(`/var/lib/lorawan-portal/dataset.sqlite`) and forwarded to InfluxDB. The
dashboard shows 4 latest read-only parameters per device, a set-parameter
form (submitted as a JSON downlink via the ChirpStack queue API, FPort
configurable in `/etc/lorawan-portal.conf`), a parameter chart, and a
deep link into Grafana.

## Repository layout (checked in)

```
yocto/
├── README.md                  # this file
├── setup-build.sh             # clones layers, initialises build tree + local.conf
├── test.sh                    # fast hardware-free checks (portal test, bitbake -p, dry-run)
├── meta-lorawan/              # the layer (recipes, configs, scripts)
│   ├── conf/                  # layer + raspberrypi-cm3-emmc machine conf
│   ├── recipes-images/        # core-image-lorawan
│   ├── recipes-kernel/linux/  # kernel bbappend + SPI fragment
│   ├── recipes-core/          # glibc bbappends, packagegroup-lorawan
│   ├── recipes-lorawan/       # chirpstack, chirpstack-gateway-bridge,
│   │                          # lorawan-portal, grafana
│   ├── recipes-dbs/influxdb/  # InfluxDB localhost config bbappend
│   └── scripts/               # patch-master-compat.py (local oe-core
│                              #  patches, applied by setup-build.sh),
│                              # gen-crate-uris.py, test-portal.py
├── sources/                   # GENERATED: upstream layer clones (gitignored)
└── build-data/                # GENERATED: downloads + sstate-cache (gitignored)
```

Only `meta-lorawan/`, the two shell scripts and this README are version
controlled. `sources/` (bitbake, openembedded-core, meta-openembedded,
meta-raspberrypi, meta-yocto — all master/garburn) is cloned by
`setup-build.sh`; downloads/sstate and the build tree (`TMPDIR`, default
`/tmp/opencode/yocto-build` unless `YOCTO_BUILD`/`YOCTO_TMPDIR` are set) are
local artefacts.

## Build

Prerequisites (Ubuntu 24.04): `chrpath diffstat git cmake g++ gcc make patch
python3 curl wget tar xz-utils bzip2 gzip zstd`, network access for the first
build, and user namespaces enabled once:

```bash
sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0
```

```bash
./setup-build.sh        # clones layers if needed, patches oe-core, writes local.conf
source sources/openembedded-core/oe-init-build-env /tmp/opencode/yocto-build
bitbake core-image-lorawan
```

Outputs in `$TMPDIR/deploy/images/raspberrypi-cm3-emmc/`:
`core-image-lorawan-raspberrypi-cm3-emmc.rootfs.wic.bz2` (flashable),
`...rootfs.tar.bz2` (rootfs tarball), `.wic.bmap`, `.manifest`.

Fast checks without a full build:

```bash
./test.sh   # portal smoke test + bitbake -p + bitbake -n core-image-lorawan
```

## Deploy to CM3+ eMMC

Expose the eMMC over USB with `rpiboot` on the CM IO board (eMMC-boot-disable
jumper), verify the device with `lsblk`, then flash (bmaptool handles the
bzip2 + bmap; or `bzcat $IMG | sudo dd of=/dev/mmcblk0 bs=4M conv=fsync`):

```bash
sudo bmaptool copy <...>.rootfs.wic.bz2 /dev/mmcblk0
```

Remove the jumper, boot from the IO board (serial console `ttyAMA0` @ 115200).
First boot: create the ChirpStack admin at `http://<ip>:8080/`, point your
SX130x packet forwarder at UDP 1700, then use the portal at
`https://<ip>:8081/` (accept/download the CA from the dashboard button) and
Grafana at `https://<ip>:3000/` (`admin` / `admin` — change on first login).

Target config files: `/etc/chirpstack/chirpstack.toml` (+ `region_*.toml`),
`/etc/chirpstack-gateway-bridge/chirpstack-gateway-bridge.toml`,
`/etc/lorawan-portal.conf`, `/etc/grafana/grafana.ini`,
`/etc/influxdb/influxdb.conf`. Data: `/var/lib/chirpstack/` (SQLite),
`/var/lib/lorawan-portal/dataset.sqlite`, `/var/lib/influxdb/`,
`/var/lib/grafana/`; certificates in `/etc/lorawan-portal/ssl/`.

## Security notes (change before production)

- `chirpstack.toml` ships a demo API `secret` and Grafana ships
  `admin/admin` — replace both; set a ChirpStack API key in
  `lorawan-portal.conf` (`API_TOKEN=`) for counts/downlinks.
- Portal/Grafana TLS uses the on-device self-signed CA (downloadable at
  `/ca.crt`). ChirpStack's `:8080` API and InfluxDB/Redis/Mosquitto are
  bound for local/internal use; keep them off untrusted networks.

## Customisation

- **Region:** `enabled_regions` in
  `meta-lorawan/recipes-lorawan/chirpstack/files/chirpstack.toml`.
- **Portal parameters:** `SET_PARAMS`, `DOWNLINK_FPORT=10` (JSON payload) in
  `lorawan-portal.conf`. Devices need a codec (or JSON-aware firmware) for
  decoded values/set-parameters to be meaningful; otherwise raw uplink hex
  and link metrics (RSSI/SNR/FPort) are shown/stored.
- **PostgreSQL backend:** drop the SQLite PACKAGECONFIG in
  `chirpstack_4.20.2.bb`, add `postgresql` to the packagegroup, set the DSN.
- **Crates:** `chirpstack-crates.inc` is generated from ChirpStack's
  `Cargo.lock` by `scripts/gen-crate-uris.py`. Regenerate after a bump.
- **Grafana/InfluxDB versions:** Grafana is pinned as the upstream armhf
  `.deb` (see `recipes-lorawan/grafana/grafana_11.6.1.bb`); InfluxDB follows
  meta-oe.

## Status

Core image builds clean (`bitbake core-image-lorawan`, EXIT=0); the HTTPS
portal features are covered by the host-side test in `test.sh`, and the
Grafana/portal recipes build clean. The InfluxDB recipe build and the
full-image rebuild including the new Grafana/InfluxDB stack were still
being verified when this was written. Not yet exercised on real CM3+
hardware / with a live SX130x concentrator and LoRaWAN device.
