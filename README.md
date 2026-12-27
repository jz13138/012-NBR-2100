# NBR-2100 — LoRaWAN Gateway Image (Yocto / Poky)

A Yocto Project layer (`meta-lorawan`) that builds a minimal, headless Linux
image for a **Hardkernel ODROID-N+ / ODROID-N2+ (Amlogic S922X, 2 GB RAM,
eMMC boot)** with a **Waveshare SX1302 LoRaWAN Gateway HAT**, running
**ChirpStack v4** as a LoRaWAN network/application server, with an HTTPS
status portal backed by a local SQLite telemetry dataset (portal-native
time-series charts — deliberately no separate TSDB/dashboard daemon, see
Scope). sysvinit only — no systemd, no X11/Wayland, no package manager in
the field image.

The earlier **Raspberry Pi Compute Module 3+ (2 GB RAM, 32 GB eMMC)** target
is still supported: set `MACHINE = "raspberrypi-cm3-emmc"` in `local.conf`.

## Scope / features

| Component | Role | Notes |
|---|---|---|
| Linux kernel (mainline `linux-yocto` 7.2 on ODROID-N2+; Raspberry Pi vendor 6.18.33-v7 on CM3+) | SPI enabled for the SX1302 concentrator | `odroid-n2plus.cfg` fragment + DTS patch for `spicc0` / `uart_A`; `lorawan-spi.cfg` on CM3+ |
| **sx1302-packet-forwarder + sx1302-gpio** | Semtech UDP packet forwarder for the Waveshare SX1302 HAT | `siuwahzhong/sx1302_hal`, libgpiod v2 reset helper, `/etc/sx1302_hal/global_conf.json` |
| **sd-mount** | Mounts the ODROID micro SD card at `/mnt/sdcard` | Creates `/mnt/sdcard/logs` for packet forwarder logs |
| **core-image-lorawan-installer / odroid-installer** | SD-card installer for the eMMC | Writes target WIC to `/dev/mmcblk1`, grows rootfs to full eMMC, invalidates SD FIP; `boot_targets=mmc0` vs `mmc1` U-Boot variants |
| **ChirpStack 4.20.2** | Network + application server, REST/gRPC API on `:8080` | SQLite backend (no PostgreSQL), embedded web UI is a placeholder page |
| **chirpstack-gateway-bridge 4.1.2** | Semtech UDP ↔ MQTT bridge | Go binary, listens on UDP 1700, MQTT to local Mosquitto |
| **lorawan-portal** | HTTPS status/device dashboard on `:443` (HTTP `:80` redirects) | Python stdlib only; SQLite dataset + built-in charts, see below |
| Redis + Mosquitto | ChirpStack session cache / MQTT bus | Small upstream recipes |

**Portal:** HTTPS with a self-signed root CA generated on first boot
(download at `/ca.crt`, button on the dashboard). Subscribes to ChirpStack
MQTT join/uplink events: new devices get a dataset row on first join (or
first uplink), readings are stored in a retention-pruned SQLite dataset
(`/var/lib/lorawan-portal/dataset.sqlite`, default 90 days) which also
serves the time-series charts. The dashboard shows 4 latest read-only
parameters per device and a set-parameter form (submitted as a JSON
downlink via the ChirpStack queue API, FPort configurable in
`/etc/lorawan-portal.conf`).

**Why no InfluxDB/Grafana/TSDB daemon?** At LoRaWAN write rates (seconds to
minutes per device) SQLite + portal-native charts give the same visibility
at a fraction of the image size and RAM (Grafana alone was >250 MB on disk).
Zero extra daemons also means predictable eMMC wear via retention pruning.
Uplink batches can still be shipped off-device later if heavy dashboards
are needed (local-first ring buffer pattern).

![LoRaWAN portal dashboard](docs/images/portal-top.png)

Full page (device parameters, downlink form, time-series chart):
[docs/images/portal-overview.png](docs/images/portal-overview.png)

**Shutdown:** the dashboard has a “Shut down gateway” button
(`POST /api/shutdown`). It requires `X-Requested-With: lorawan-portal`
(CSRF protection) and `{"confirm":"shutdown"}`, then runs
`/sbin/shutdown -h now`. Disable it with `SHUTDOWN_ENABLED=false` in
`/etc/lorawan-portal.conf`. The portal runs as root, so the button is
effectively a local-administration feature; protect the portal with the
self-signed CA / network access control if exposed.

**OTAA provisioning:** Join handling is enabled — the portal subscribes to
ChirpStack `join` events and records them (the device list shows "joined"
and the last join time). ChirpStack v4 in this image exposes gRPC only
(no REST JSON API) and its embedded web UI is a placeholder, so devices
are provisioned with the `lorawan-add-device` helper, which writes the
application / device-profile / device rows to ChirpStack's SQLite DB:

```bash
/etc/init.d/chirpstack stop
lorawan-add-device --list                 # show applications/profiles
lorawan-add-device --dev-eui <16 hex> --join-eui <16 hex> \
    --app-key <32 hex> --name "node-1"
/etc/init.d/chirpstack start
```

If no application/profile exists, the helper creates "LoRaWAN Gateway"
and an OTAA EU868 profile; use `--app`/`--profile` to target existing
ones. After the device joins over the air, the portal records the join
and the device appears in the dataset.

## Repository layout (checked in)

```
.
├── README.md                  # this file
├── setup-build.sh             # clones layers, initialises build tree + local.conf
├── test.sh                    # fast hardware-free checks (portal test, patch checks, bitbake -p, dry-run)
├── meta-lorawan/              # the layer (recipes, configs, scripts)
│   ├── conf/                  # layer.conf + odroid-n2plus.conf + raspberrypi-cm3-emmc.conf
│   ├── classes/               # image_types_odroid.bbclass (Amlogic FIP in wic)
│   ├── files/wic/             # sdimage-odroid-n2plus.wks
│   ├── recipes-bsp/           # amlogic-boot-fip, u-boot MMC-only patch
│   ├── recipes-kernel/linux/  # linux-yocto / linux-raspberrypi bbappends + fragments + DTS patch
│   ├── recipes-core/          # glibc bbappends, packagegroup-lorawan, sd-mount
│   ├── recipes-images/        # core-image-lorawan + core-image-lorawan-installer
│   ├── recipes-lorawan/       # chirpstack, chirpstack-gateway-bridge,
│   │                          # lorawan-portal, sx1302-packet-forwarder, sx1302-gpio
│   ├── recipes-core/          # glibc, packagegroup-lorawan, sd-mount, odroid-installer
│   └── scripts/               # patch-master-compat.py (local oe-core
│                              #  patches, applied by setup-build.sh),
│                              # gen-crate-uris.py, test-portal.py,
│                              # hw-verify.sh (target-side HW checklist)
├── docs/
│   ├── hw-test.md             # HW test, bootloader control, installation
│   └── images/                # portal screenshots
├── sources/                   # GENERATED: upstream layer clones (gitignored)
└── build-data/                # GENERATED: downloads + sstate-cache (gitignored)
```

Only `meta-lorawan/`, the two shell scripts, `ToDo.md`, `PROGRESS.md` and this
README are version controlled. `sources/` (bitbake, openembedded-core,
meta-openembedded, meta-raspberrypi, meta-yocto — all master/garburn) is
cloned by `setup-build.sh`; downloads/sstate and the build tree (`TMPDIR`,
default `/tmp/opencode/yocto-build` unless `YOCTO_BUILD`/`YOCTO_TMPDIR` are
set) are local artefacts.

## Build

Prerequisites (Ubuntu 24.04): `chrpath cpio diffstat git cmake g++ gcc make
patch python3 curl wget tar xz-utils bzip2 gzip zstd libcrypt-dev`, the
`en_US.UTF-8` locale, network access for the first build, and user
namespaces enabled once:

```bash
sudo locale-gen en_US.UTF-8
sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0
```

```bash
./setup-build.sh        # clones layers if needed, patches oe-core, writes local.conf
source sources/openembedded-core/oe-init-build-env /tmp/opencode/yocto-build
bitbake core-image-lorawan
```

`setup-build.sh` defaults to `MACHINE = "odroid-n2plus"` and migrates an
existing `local.conf` from `raspberrypi-cm3-emmc` to `odroid-n2plus`.
To build for the CM3+ instead, set `MACHINE = "raspberrypi-cm3-emmc"` in
`$BUILD/conf/local.conf`.

Outputs for the ODROID-N2+ in `$TMPDIR/deploy/images/odroid-n2plus/`:
`core-image-lorawan-odroid-n2plus.rootfs.wic.bz2` (flashable eMMC image),
`...rootfs.tar.bz2`, `.wic.bmap`, `.manifest`, `Image`,
`meson-g12b-odroid-n2-plus.dtb`, `u-boot.bin.sd.bin`.

To build the **SD-card installer image** (which writes the target image to
internal eMMC, expands the root filesystem to the full eMMC capacity, and
leaves a U-Boot that boots only from internal eMMC):

```bash
MACHINE=odroid-n2plus bitbake core-image-lorawan
MACHINE=odroid-n2plus-installer bitbake core-image-lorawan-installer
```

See [docs/hw-test.md](docs/hw-test.md) for the full HW test procedure,
bootloader control (SPI/MMC switch and debug UART), installation steps and
verification checklist.

Fast checks without a full build:

```bash
./test.sh   # portal smoke test, patch-apply checks, bitbake -p, dry-run
```

## Fast / modular rebuilds

The full build is slow because it builds the kernel twice (target and
installer) and regenerates both images. `dev-build.sh` rebuilds only the part
you changed:

```bash
./dev-build.sh kernel           # target kernel + modules
./dev-build.sh kernel-installer # installer kernel + modules
./dev-build.sh rootfs           # target rootfs after a recipe change
./dev-build.sh image            # target rootfs + WIC
./dev-build.sh installer        # installer rootfs + WIC (embeds target WIC)
./dev-build.sh recipe <bb>      # rebuild one recipe, then target image
./dev-build.sh fast             # incremental target image only
./dev-build.sh status           # build tree / sstate / disk usage
```

`setup-build.sh` enables `ccache` when the host tool is installed, so
recompiles reuse previous object files. For source-level iteration use
BitBake's `devtool`:

```bash
devtool modify linux-yocto      # or a recipe name
# edit files, then:
devtool build
devtool deploy-target -s root@<target-ip>
```

Useful task-level commands:

```bash
bitbake -c compile -f <recipe>          # force recompile one recipe
bitbake -c rootfs core-image-lorawan    # rootfs only
bitbake -c image_wic core-image-lorawan # WIC only
```

The installer image embeds the target WIC at build time, so rebuild it after
any target-image change (`./dev-build.sh installer`). Note that this
embedding is not tracked by sstate: if the target image changed, force the
installer rootfs with
`MACHINE=odroid-n2plus-installer bitbake -c rootfs -f core-image-lorawan-installer`.

### Writing the installer to the microSD card

`write-sdcard.sh` writes the installer WIC to the card and verifies it:

```bash
./write-sdcard.sh                      # auto-detect the USB card, write, verify
./write-sdcard.sh --device /dev/sdb    # explicit device
./write-sdcard.sh --build              # rebuild the installer first
./write-sdcard.sh --verify-only        # only check an already-written card
```

It only offers USB-attached whole disks of 1-512 GiB that do not hold the
root filesystem or the build tree, shows model/size/serial, and asks for
confirmation before erasing anything. Afterwards it checks the FIP
(`boot_targets=mmc0`), `extlinux.conf`, the embedded target WIC size and
`e2fsck`. Move the card to the ODROID-N2+ (boot switch MMC) and power on; if
the eMMC boots first, interrupt U-Boot and run `setenv boot_targets mmc0` then
`boot`, and let the installer run.

Both images enable empty root password login (the modern equivalent of
`debug-tweaks`: `empty-root-password` + `allow-empty-password` +
`allow-root-login`) on the serial console and SSH. Set a real root
password with `passwd` before any production deployment.

### Optional HDMI kiosk GUI

With `LORAWAN_HDMI_GUI = "1"` in `local.conf` (default `0`), the target
image adds an HDMI graphical interface: Weston (Wayland, DRM/KMS via
`seatd`) runs a fullscreen WebKitGTK kiosk browser
(`/usr/bin/lorawan-kiosk-browser`, init script `lorawan-kiosk`) showing
the portal HTTPS UI (default `https://127.0.0.1/`, override with
the `PORTAL_URL` environment variable in `/etc/init.d/lorawan-kiosk`),
controlled with USB keyboard/mouse. The keyboard layout toggles
between US and German with Super+Space (`grp:win_space_toggle` in
`weston.ini`; also triggers with Shift held). TLS errors are ignored
in the kiosk (the portal uses a self-signed certificate); failed
loads are retried until the portal answers. Requires `wayland` +
`opengl` in
`DISTRO_FEATURES` (kept by `setup-build.sh`) and considerably more
rootfs space (the image recipe enlarges `IMAGE_ROOTFS_SIZE` to 1 GiB
when the GUI is enabled). The installer image also enlarges its rootfs
in that case, because it embeds the larger target WIC.

## Waveshare SX1302 LoRaWAN Gateway HAT wiring (ODROID-N2+)

The HAT sits on the ODROID-N2+ 40-pin header. The kernel DTS patch enables
`spicc0` with `spicc0_x_pins` and two GPIO chip-selects, `uart_A` as
`serial1` (`/dev/ttyAML1`, GPS), and the header I2C bus (`i2c2` on pins
3/5 as `/dev/i2c-1`, HAT temperature sensor/DAC). Physical pin numbers
follow the Waveshare HAT schematic (Raspberry Pi pinout) translated to
ODROID-N2+ GPIOs via `meson-g12b-odroid-n2.dtsi` `gpio-line-names`.

| Signal | ODROID-N2+ pin / GPIO | Linux device |
|---|---|---|
| SX1302 SPI MOSI/MISO/CLK | pins 19/21/23 (`spicc0_x_pins`) | `/dev/spidev0.0` (CS0) |
| SX1302 CS | pin 24, `GPIOX_10` (75) | kernel `cs-gpios` |
| SX1261 CS | pin 26, `GPIOA_4` (53) | `/dev/spidev0.1` (CS1) |
| SX1302 POWER_EN | pin 12, `GPIOX_16` (81) | `/dev/gpiochip0` line 81 |
| SX1302_RESET | pin 16, `GPIOX_0` (65) | `/dev/gpiochip0` line 65 |
| SX1261_RESET | pin 15, `GPIOX_7` (72) | `/dev/gpiochip0` line 72 |
| AD5338R_RESET | pin 33, `GPIOX_5` (70) | `/dev/gpiochip0` line 70 |
| GPS / aux UART | `uart_A` (`serial1`) | `/dev/ttyAML1` |
| HAT I2C (temp sensor/DAC) | pins 3/5, `GPIOX_17/18` (`i2c2`) | `/dev/i2c-1` |

`/usr/bin/reset_lgw.sh` (called by `lora_pkt_fwd`) delegates to the
libgpiod v2 helper `/usr/bin/sx1302-gpio`, which requests the four control
lines, applies `POWER_EN=1`, `SX1302_RESET=1,0`, `SX1261_RESET=0,1`,
`AD5338R_RESET=0,1`, and stays resident holding the lines (pidfile
`/var/run/sx1302-gpio.pid`) until stopped. The CS lines are owned by the
kernel `spicc0` driver.

`/etc/sx1302_hal/global_conf.json` points the packet forwarder at
`127.0.0.1:1700` (local `chirpstack-gateway-bridge`), `/dev/spidev0.0`,
`/dev/spidev0.1` and `/dev/ttyAML1`.

## Micro SD logging (ODROID-N2+)

On ODROID-N2+ the on-board eMMC is `mmc1` (`/dev/mmcblk1`, rootfs) while the
micro SD slot is `mmc0` (`/dev/mmcblk0`). The `sd-mount` sysvinit script runs
early at boot, mounts `/dev/mmcblk0p1` (or `/dev/mmcblk0` if unpartitioned)
at `/mnt/sdcard`, and creates `/mnt/sdcard/logs`. The packet forwarder logs
to `/mnt/sdcard/logs/lora_pkt_fwd.log`, and `global_conf.json` writes
`loragw_hal.log` to the same directory. If no card is present the system
still boots normally; logs then go to `/var/log` via volatile storage.

## Deploy to ODROID-N2+ eMMC

The generated `wic.bz2` image contains the Amlogic FIP (BL2 + U-Boot) in the
first 4 MB followed by the msdos partition table (vfat `/boot`, ext4 `/`),
and U-Boot is configured to boot from the on-board eMMC only (`mmc 1`).

**Recommended: SD-card installer.** Flash
`core-image-lorawan-installer-odroid-n2plus-installer.rootfs.wic.bz2` to a
micro SD card, set the SPI/MMC boot switch to `MMC`, and boot from SD (with a
blank eMMC, or force SD boot from the debug UART — see
[docs/hw-test.md](docs/hw-test.md)). The installer writes the target image to
`/dev/mmcblk1`, grows the root partition/filesystem to the full eMMC size,
invalidates the SD FIP, and reboots into the eMMC-only bootloader.

**Direct flash** (e.g. eMMC-to-USB adapter):

```bash
lsblk                       # identify the eMMC device (e.g. /dev/mmcblk1)
sudo bmaptool copy <...>-odroid-n2plus.rootfs.wic.bz2 /dev/mmcblk1
# grow the last partition + ext4 afterwards to use the full eMMC
```

Insert a formatted micro SD card for `/mnt/sdcard/logs`, then boot from eMMC
(serial console `ttyAML0` @ 115200). First boot: create the ChirpStack admin
at `http://<ip>:8080/`, the SX1302 packet forwarder starts automatically and
sends UDP to the local gateway bridge, then use the portal at
`https://<ip>/` (accept/download the CA from the dashboard button).

Target config files: `/etc/chirpstack/chirpstack.toml` (+ `region_*.toml`),
`/etc/chirpstack-gateway-bridge/chirpstack-gateway-bridge.toml`,
`/etc/sx1302_hal/global_conf.json`, `/etc/lorawan-portal.conf`. Data:
`/var/lib/chirpstack/` (SQLite), `/var/lib/lorawan-portal/dataset.sqlite`;
certificates in `/etc/lorawan-portal/ssl/`.

## Deploy to CM3+ eMMC (legacy target)

Expose the eMMC over USB with `rpiboot` on the CM IO board (eMMC-boot-disable
jumper), verify the device with `lsblk`, then flash (bmaptool handles the
bzip2 + bmap; or `bzcat $IMG | sudo dd of=/dev/mmcblk0 bs=4M conv=fsync`):

```bash
sudo bmaptool copy <...>-raspberrypi-cm3-emmc.rootfs.wic.bz2 /dev/mmcblk0
```

Remove the jumper, boot from the IO board (serial console `ttyAMA0` @ 115200).
First boot: create the ChirpStack admin at `http://<ip>:8080/`, point your
SX130x packet forwarder at UDP 1700, then use the portal at
`https://<ip>/` (accept/download the CA from the dashboard button).

## Security notes (change before production)

- `chirpstack.toml` ships a demo API `secret` — replace it; set a
  ChirpStack API key in `lorawan-portal.conf` (`API_TOKEN=`) for
  counts/downlinks.
- `global_conf.json` ships the default gateway ID `AA555A0000000000` — set
  the real gateway EUI/ID from your HAT before connecting to ChirpStack.
- Portal TLS uses the on-device self-signed CA (downloadable at
  `/ca.crt`). ChirpStack's `:8080` API and Redis/Mosquitto are bound for
  local/internal use; keep them off untrusted networks.

## Customisation

- **Region:** `enabled_regions` in
  `meta-lorawan/recipes-lorawan/chirpstack/files/chirpstack.toml` and the
  radio/channel plan in
  `meta-lorawan/recipes-lorawan/sx1302-packet-forwarder/files/global_conf.json`.
- **Portal parameters:** `SET_PARAMS`, `DOWNLINK_FPORT=10` (JSON payload) in
  `lorawan-portal.conf`. Devices need a codec (or JSON-aware firmware) for
  decoded values/set-parameters to be meaningful; otherwise raw uplink hex
  and link metrics (RSSI/SNR/FPort) are shown/stored.
- **PostgreSQL backend:** drop the SQLite PACKAGECONFIG in
  `chirpstack_4.20.2.bb`, add `postgresql` to the packagegroup, set the DSN.
- **Crates:** `chirpstack-crates.inc` is generated from ChirpStack's
  `Cargo.lock` by `scripts/gen-crate-uris.py`. Regenerate after a bump.
- **Telemetry retention:** `RETENTION_DAYS` in `lorawan-portal.conf`
  (readings older than this are pruned from the SQLite dataset).

## Status

ODROID-N2+ / Waveshare SX1302 HAT port: boot chain, Linux 7.2 kernel config
and DTS patch, packet forwarder, libgpiod v2 reset helper, micro SD logging,
SD-card installer and eMMC rootfs growth are implemented and build clean
(`bitbake core-image-lorawan` and
`MACHINE=odroid-n2plus-installer bitbake core-image-lorawan-installer`,
both EXIT=0). `./test.sh` validates portal behaviour, parsing, dry-run,
patch application and all three machine task graphs. The CM3+ core image
also builds clean and its HTTPS portal features (CA download, join dataset,
SQLite series, downlinks) are covered by the host-side test. Neither target
has yet been exercised on real hardware with a live SX1302 concentrator and
LoRaWAN device; see [docs/hw-test.md](docs/hw-test.md) for the procedure.
