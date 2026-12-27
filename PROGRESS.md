# Progress — Odroid-N+ port of meta-lorawan (Waveshare SX1302 HAT)

Branch: `Odroid-N+` (from `main` @ d59f7cc). All items in `ToDo.md` are
implemented and pass the hardware-free validation; no full image build has
been run yet.

## Done

Design phase (verified against OE/wic/U-Boot/Linux 7.2 sources):

- Boot chain decisions: mainline `linux-yocto` 7.2, mainline `u-boot`
  (2026.10, SRCREV `5508406582f6f7120dce0c4b3059819a41788db2`), layer-local
  `amlogic-boot-fip` (SRCREV `c4bf0e3b1ab1246c3176d6c3e420a5e1cdf40c4e`,
  MODEL `odroid-n2-plus`), WIC layout (msdos ptable; boot vfat
  `bootimg-partition`; root ext4), U-Boot `odroid-n2_defconfig` with
  `fdtfile = amlogic/meson-g12b-odroid-n2-plus.dtb`, eMMC-only MMC boot
  target (patch of `include/configs/meson64.h`), kernel DTS for
  `serial1 = &uart_A`, `&uart_A` pins, `&spicc0` (spicc0_x_pins +
  cs-gpios GPIOX_10/GPIOA_4) and `semtech,sx1301` spidev nodes.

Boot chain files:

- `meta-lorawan/conf/machine/odroid-n2plus.conf`
- `meta-lorawan/classes/image_types_odroid.bbclass`
- `meta-lorawan/files/wic/sdimage-odroid-n2plus.wks`
- `meta-lorawan/recipes-bsp/trusted-firmware-a/amlogic-boot-fip.bb`
- `meta-lorawan/recipes-bsp/u-boot/u-boot_%.bbappend`
- `meta-lorawan/recipes-bsp/u-boot/files/meson64-mmc-only.patch`

Implementation phase (`ToDo.md` items 1–9):

- `meta-lorawan/recipes-kernel/linux/linux-yocto_%.bbappend`,
  `files/odroid-n2plus.cfg`, `files/0001-arm64-dts-amlogic-odroid-n2-plus-enable-uart_A-and-spicc0.patch`
  (also extends `COMPATIBLE_MACHINE` for `odroid-n2plus`).
- `meta-lorawan/recipes-lorawan/sx1302-packet-forwarder/` —
  `siuwahzhong/sx1302_hal` fork (`ws-dev` @ `fd682035…`; note `ToDo.md`
  spells the owner `siwahongzhong`), Makefile and `lora_pkt_fwd.c` patches,
  `global_conf.json`, `reset_lgw.sh` wrapper and init script.
- `meta-lorawan/recipes-lorawan/sx1302-gpio/` — libgpiod v2 C helper and
  recipe (pidfile `/var/run/sx1302-gpio.pid`, reset sequence).
- `meta-lorawan/recipes-core/sd-mount/` — sysvinit micro SD mount and
  `/mnt/sdcard/logs`.
- `packagegroup-lorawan`, `core-image-lorawan.bb`, `layer.conf`,
  `setup-build.sh` (default `odroid-n2plus`, CM3+ local.conf migration,
  current upstream layer URLs), `test.sh`, `README.md`.

Validation (host-side):

- `./setup-build.sh` — EXIT=0, `MACHINE = "odroid-n2plus"` in local.conf.
- `./test.sh` — portal smoke test, shell/JSON/C checks, all three patch-apply
  checks against Linux 7.2 / `sx1302_hal`, `bitbake -p`, and `bitbake -n`
  for both `odroid-n2plus` and `raspberrypi-cm3-emmc`: EXIT=0.
- `bitbake -p` and `bitbake -n core-image-lorawan`: EXIT=0, kernel 7.2 and
  all new ODROID packages appear in the task graph.

## SD-card installer & HW test preparation

- `conf/machine/odroid-n2plus-installer.conf` + `files/wic/sdimage-odroid-installer.wks`
  — boots from micro SD (`U-Boot boot_targets=mmc0` via `meson64-sd-only.patch`).
- `recipes-core/odroid-installer/` — `/usr/bin/odroid-install` and init script
  (10 s debug-UART abort window): writes the embedded target WIC to
  `/dev/mmcblk1`, expands partition 2 with `parted resizepart 2 100%` and
  `resize2fs` so the full eMMC is accessible, invalidates the SD FIP, and
  reboots into the target U-Boot (`boot_targets=mmc1` only, strengthened
  `meson64-mmc-only.patch`).
- `recipes-images/images/core-image-lorawan-installer.bb` — embeds the target
  WIC at `/opt/install/...`.
- `docs/hw-test.md` — bootloader control (SPI/MMC switch + debug UART),
  installer flashing, post-install verification and recovery.
- `test.sh` extended with U-Boot patch-apply checks and installer dry-run.

## Build fixes found during full-build validation

- `odroid-n2plus.conf`: `DEFAULTTUNE` must be set **before** requiring
  `tune-cortexa73-cortexa53.inc` (the previous order included
  `arch-armv8a.inc` twice and produced the invalid `TUNE_CCARGS`
  `+crc+crc -mcpu=...`, breaking `libgcc-initial`).
- `sx1302-packet-forwarder.bb`: removed `S = "${WORKDIR}/git"` (OE master
  sets `S` itself); added `Upstream-Status` to all local patches; the
  `u-boot` patches are machine-scoped (`:odroid-n2plus` /
  `:odroid-n2plus-installer`).
- `setup-build.sh`: `MACHINE ?=` (so `MACHINE=... bitbake` overrides work),
  current upstream layer URLs, `en_US.UTF-8` check.
- Host prerequisites: `chrpath cpio diffstat libcrypt-dev` +
  `kernel.apparmor_restrict_unprivileged_userns=0`.
- `chirpstack_4.20.2.bb`: the existing rquickjs-sys binding symlink only
  covered armv7; added the aarch64 mapping
  (`aarch64-unknown-linux-gnu` → `aarch64-poky-linux-gnu`) for the ODROID
  target.
- `odroid-n2plus.conf`: added `IMAGE_BOOT_FILES` (`Image` +
  `meson-g12b-odroid-n2-plus.dtb`) required by wic's `bootimg-partition`
  plugin, and `do_image_wic[depends] += virtual/kernel:do_deploy` in
  `image_types_odroid.bbclass`.
- `u-boot` board patch: `fdtfile` now omits the `amlogic/` source-tree
  prefix because the WIC boot partition stores the DTB at its root
  (`IMAGE_BOOT_FILES`), so `fdtdir /` + `fdtfile` resolves correctly.
- Installer image: `util-linux-partprobe` does not exist in current
  util-linux (partprobe was dropped); use `util-linux-blockdev`
  (`blockdev --rereadpt`) instead.
- Kernel console: `CONFIG_PINCTRL_MESON` was not enabled (only the G12A
  sub-option), so the Meson pinctrl driver was absent and the AO UART pins
  were never muxed — the kernel booted but the debug console was dead.
  Added `CONFIG_PINCTRL_MESON=y` to `odroid-n2plus.cfg`.
- Kernel MMC: `CONFIG_RESET_MESON`/`CONFIG_RESET_MESON_AUX` and
  `CONFIG_PWRSEQ_EMMC`/`CONFIG_PWRSEQ_SIMPLE` were missing, so the SD/eMMC
  controllers deferred probe (`device reset failed` / `error parsing DT`).
  Added to `odroid-n2plus.cfg`.
- Kernel block: `CONFIG_MMC_BLOCK` was not set, so the MMC host controllers
  detected the cards but never created `/dev/mmcblk*` block devices or
  partitions; the kernel waited forever for the root PARTUUID. Added
  `CONFIG_MMC_BLOCK=y`.
- Kernel `alldefconfig`: the custom machine names have no BSP `.scc` in the
  linux-yocto kernel-meta, so `do_kernel_metadata` found no BSP definition
  and, because a `KBUILD_DEFCONFIG` was supplied, `do_kernel_configme` ran
  `merge_config.sh -n` (allnoconfig). The arm64 `defconfig` does not spell
  out default-y options, so `CONFIG_BINFMT_ELF`/`CONFIG_BINFMT_SCRIPT`
  ended up disabled and the kernel could not exec anything
  (`Starting init: /sbin/init exists but couldn't execute it (error -8)`,
  `No working init found`). Fixed by setting
  `KCONFIG_MODE = "alldefconfig"` for both machines (the same effect as a
  normal `make defconfig`). Applying the full `ktypes/standard/standard.scc`
  instead is not possible: it drags in the 32-bit ARM patch set, which does
  not apply to arm64.
- Modular rebuilds: added `dev-build.sh` (kernel/rootfs/image/installer/
  recipe/fast/deploy/status targets) and enabled `ccache` in
  `setup-build.sh`/`local.conf`.
- Root login: target and installer images now enable empty root
  password login (`empty-root-password` + `allow-empty-password` +
  `allow-root-login`, the current-OE replacement for `debug-tweaks`).
  The images previously had root locked (`*` in `/etc/shadow`), so
  neither serial nor SSH password login worked.
- U-Boot autoboot prompt: the countdown still wrapped because the long
  string also exists in `common/menu.c` (boot menu path), which the
  first patch did not touch. Both prompt sites are now patched to
  "Hit any key: N"; the menu prompt lost its trailing space and the
  single-key path dropped the ANSI erase-line (plain CR is enough).
  Verified the long string is absent from the built u-boot.bin.
- Portal shutdown button: added a "Shut down gateway" button
  (`POST /api/shutdown`, requires the `X-Requested-With: lorawan-portal`
  header and `{"confirm":"shutdown"}`, then `/sbin/shutdown -h now`),
  with `SHUTDOWN_ENABLED` in the portal config (default true). Verified
  locally: 403 without header, 400 without confirmation, 200 + detached
  shutdown command with both.
- OTAA provisioning: join handling was already implemented (portal
  subscribes to ChirpStack `join` events, records them and shows the
  last join). However ChirpStack v4 in this image exposes gRPC only
  (no REST JSON API) and its embedded web UI is a placeholder, and the
  DB had no application/device-profile/device. Added
  `lorawan-add-device`, which provisions an application, OTAA EU868
  device-profile and device directly in ChirpStack's SQLite DB
  (reusing existing rows when present), plus README instructions.
  Known issue: the portal's `/api/v4/...` count/downlink calls fail
  against v4 (gRPC-only); the portal's join ingest via MQTT works.
- Portal ports: HTTPS now uses the default `:443` and a plain-HTTP
  listener on `:80` returns 301 redirects to the HTTPS URL (path and
  query preserved). Config keys `PORT=443`, `HTTP_PORT=80`; kiosk
  `PORTAL_URL` is `https://127.0.0.1/`.
- HDMI hotplug: the kiosk init script now runs a supervisor loop that
  polls the DRM HDMI connector every 2 s, restarts Weston if it died,
  and (re)launches the browser when a display is connected — the GUI
  recovers after monitor disconnect/reconnect or a browser crash/OOM
  (the browser was OOM-killed once under software rendering; Weston
  itself handled hotplug at the DRM level, but nothing relaunched it).
  Weston is pinned to 1920x1080@60 (EDID-preferred modes could leave
  the sink with no signal). Branding: portal subtitle and login banner
  now read "012-NBR2100 · Service Tool" (banner keeps the git hash).
- Optional HDMI GUI behind the `LORAWAN_HDMI_GUI` compiler switch
  (default off; set `LORAWAN_HDMI_GUI = "1"` in local.conf): new
  `lorawan-kiosk` recipe (fullscreen WebKitGTK browser, TLS errors
  ignored for the portal's self-signed cert, load-failure retries)
  running on Weston DRM/KMS via seatd under sysvinit, showing the
  portal HTTPS UI on HDMI with USB keyboard/mouse control. Wayland is
  no longer removed from DISTRO_FEATURES in setup-build.sh;
  `screen` machine feature added; rootfs sizes enlarged when enabled.
  No Chromium recipe exists in the included layers, hence WebKitGTK.
- HAT GPIO mapping (found by auditing against the Waveshare SX1302 HAT
  schematic + ODROID-N2 Rev 0.6 schematic): `sx1302-gpio` had POWER_EN
  and SX1302_RESET swapped and the AD5338R reset on the wrong pin.
  Correct physical-pin mapping: POWER_EN = pin 12 (`GPIOX_16`, line 81),
  SX1302_RESET = pin 16 (`GPIOX_0`, line 65), SX1261_RESET = pin 15
  (`GPIOX_7`, line 72), AD5338R_RESET = pin 33 (`GPIOX_5`, line 70),
  sequence as in upstream `tools/reset_lgw.sh`.
- Header I2C: enabled `i2c2` (GPIOX_17/18, header pins 3/5) in the DTS
  patch with `i2c0=&i2c3`/`i2c1=&i2c2` aliases. libloragw requires
  `/dev/i2c-1` to find the HAT temperature sensor (STTS751) or
  `lgw_start()` fails; the RTC stays on i2c-0.
- Kernel fragment: replaced the irrelevant `CONFIG_MESON_GXL_PHY` with
  `CONFIG_REALTEK_PHY=y` (RTL8211F), and made the header I2C drivers,
  `CONFIG_SENSORS_GPIO_FAN`, `CONFIG_MESON_GXBB_WATCHDOG` and
  `CONFIG_EXFAT_FS` explicit built-ins (the installer rootfs has no
  kernel modules).
- Schematic audit otherwise OK: upstream `meson-g12b-odroid-n2.dtsi`
  covers RTL8211F Ethernet (GPIOZ_14/15), GL3523 USB hub, HDMI/CEC,
  PCF8563 on i2c3, gpio-fan on GPIOAO_10, blue SYS_LED on GPIOAO_11,
  IR on GPIOAO_5, TF/eMMC power regulators, SARADC and the PWM DVFS
  regulators. Known non-gaps: CVBS composite output is not connected
  in the ODROID DTS (headless gateway, optional); PCF8563 INT
  (GPIOAO_7) is not wired as an IRQ (timekeeping works via polling);
  SPI NOR is disabled because its pins are shared with the 8-bit eMMC
  bus (SW1 must stay in MMC position for eMMC boot).

## Full build status

- `MACHINE=odroid-n2plus bitbake core-image-lorawan` — **EXIT=0**
  (3457 tasks). Artefacts in `build-data/tmp/deploy/images/odroid-n2plus/`:
  `core-image-lorawan-odroid-n2plus.rootfs.wic.bz2` (~72 MB),
  `...rootfs.tar.bz2`, `.wic.bmap`, `Image`, `meson-g12b-odroid-n2-plus.dtb`,
  `u-boot.bin.sd.bin`, `u-boot.bin.mmc.bin`.
- `MACHINE=odroid-n2plus-installer bitbake core-image-lorawan-installer`
  — **EXIT=0** (2949 tasks). Artefacts in
  `build-data/tmp/deploy/images/odroid-n2plus-installer/`:
  `core-image-lorawan-installer-odroid-n2plus-installer.rootfs.wic.bz2`
  (~89 MB). Verified:
  - `/opt/install/core-image-lorawan-odroid-n2plus.rootfs.wic.bz2` present
    and `bzip2 -t` clean;
  - `/usr/bin/odroid-install`, `/etc/init.d/odroid-installer`, `parted`,
    `e2fsck`, `resize2fs`, `blockdev`, `findmnt`, `bzip2` present;
  - installer WIC FIP contains `boot_targets=mmc0`, target WIC FIP contains
    `boot_targets=mmc1`;
  - both WICs have `Image`, `meson-g12b-odroid-n2-plus.dtb` and
    `extlinux/extlinux.conf` (`kernel /Image`, `fdtdir /`,
    `root=PARTUUID=... rootwait console=ttyAML0,115200`);
  - installer init script gives a 10 s UART abort window and then
    `exec /bin/sh`; automatic run uses `/usr/bin/odroid-install`.
- Final `./test.sh` — **EXIT=0**: portal smoke test, shell/JSON/C checks,
  all five patch-apply checks, `bitbake -p`, and `bitbake -n` for
  `odroid-n2plus`, `raspberrypi-cm3-emmc` and `odroid-n2plus-installer`.

## Hardware bring-up (ODROID-N2+, debug UART `/dev/ttyUSB0`)

- Console works on `ttyAML0` (mainline `meson_uart`, AO UART
  `0xff803000`); `meson-gx-mmc` probes both `ffe05000.mmc` (SD, `mmc0`)
  and `ffe07000.mmc` (eMMC, `mmc1`, HS200) after adding
  `CONFIG_PINCTRL_MESON`, `CONFIG_RESET_MESON(_AUX)`,
  `CONFIG_PWRSEQ_EMMC`/`CONFIG_PWRSEQ_SIMPLE` and `CONFIG_MMC_BLOCK`.
- `CONFIG_MMC_BLOCK` was the last blocker: the controllers detected
  `mmc0`/`mmc1` but no `/dev/mmcblk*` nodes were created, so the kernel
  waited forever for the root `PARTUUID`.
- Host note: the microSD card is **not** a USB disk. It is the card in the
  Genesys microSD reader `05e3:0751` (USB path `2-1.2.1.3`, i.e. the same
  path as `/dev/sdg`). `/dev/sdg` (119.3 GiB) **is** the 128 GB microSD
  card; write the installer to it with `dd`, then move the card into the
  ODROID's microSD slot.
- The fixed installer WIC has been written to `/dev/sdg` and verified:
  FIP `boot_targets=mmc0`, `extlinux.conf` with `console=ttyAML0,115200`,
  new `Image` (28,100,616 bytes), embedded target WIC identical to the
  deploy artefact (74,550,996 bytes), `e2fsck -fn` clean.
- Third hardware boot (new installer): root mounts and init runs, but
  the automatic installer aborts at the first write step — BusyBox `dd`
  has no `conv=fsync` option (`Usage: dd [if=FILE] [of=FILE] [bs=N]
  [count=N] [skip=N] [seek=N]`), and with `set -e` the script exits
  before writing anything to eMMC (eMMC shows no partitions; BootROM
  falls back to SD). Removed `conv=fsync` from both `dd` calls in
  `odroid-install` (the following `sync` provides durability) and made
  the reboot `/sbin/reboot -f`.
- Next boot: image write succeeded (115318 records, `mmcblk1: p1 p2`),
  but `blockdev --rereadpt` after `parted resizepart` failed with
  `BLKRRPART: Device or resource busy` and `set -e` aborted before
  `resize2fs`/SD-FIP invalidation. Made partition rereads retry-tolerant
  in `odroid-install` (the kernel re-reads the table on its own).
- Installer embedding is not tracked by sstate: after a target-only
  change, `bitbake core-image-lorawan-installer` can reuse the cached
  rootfs with the old embedded target WIC. Force it with
  `MACHINE=odroid-n2plus-installer bitbake -c rootfs -f
  core-image-lorawan-installer` and verify the embedded WIC size
  matches the deploy artefact.
- Portal on target: died silently at boot (`ModuleNotFoundError:
  json`, then `html` via `http.server`) because `lorawan-portal`
  RDEPENDS missed OE-split stdlib packages. Added `python3-json`,
  `python3-html`, and explicit `python3-netclient`/`python3-netserver`
  (sqlite3 was already there), and made the portal init script log to
  `/var/log/lorawan-portal.log` instead of `/dev/null`. The kiosk then
  showed a white page (portal down, browser retrying).
  On the target the RTL8211F PHY attaches fine (`mdio_mux-0.0:00`);
  the earlier installer-kernel `ENODEV` was because the installer
  rootfs carries no kernel modules (mdio mux driver =m).
- Also seen in that boot: `meson8b-dwmac ... eth0: cannot attach to PHY
  (error: -ENODEV)` — RTL8211F not responding on MDIO at probe time in
  the installer kernel. Investigate on the installed target
  (`/sys/bus/mdio_bus/devices/`, PHY reset GPIOZ_15) once eMMC boot works.
- Second hardware boot reached `VFS: Mounted root` (`mmcblk0: p1 p2`)
  but panicked: `Starting init: /sbin/init exists but couldn't execute
  it (error -8)`. Root cause was the `allnoconfig` kernel config
  (see `KCONFIG_MODE` fix above). After the schematic audit fixes
  (HAT GPIO swap, header I2C, Realtek PHY, fan/watchdog built-ins),
  both kernels and images were rebuilt and the new installer written
  to `/dev/sdg` and re-verified (FIP `boot_targets=mmc0`, `Image`
  41,949,696 bytes, embedded target WIC 94,468,151 bytes identical to
  deploy, `e2fsck -fn` clean).

## Not yet done

- Boot the rewritten card in the ODROID and confirm `mmc0`/`mmc1` both
  produce `/dev/mmcblk*`, root mounts, and the installer writes eMMC +
  grows partition 2.
- Hardware validation on a real ODROID-N2+ with the Waveshare SX1302 HAT and
  a LoRaWAN device (see `docs/hw-test.md`).
