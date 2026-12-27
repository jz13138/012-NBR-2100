# Hardware test & installation guide — ODROID-N2+ / Waveshare SX1302 HAT

This guide describes how to install `core-image-lorawan` into the internal
eMMC of the ODROID-N2+ using a micro SD installer image, how to control the
bootloader via the hardware boot switch or the debug UART, and how to verify
the Waveshare SX1302 LoRaWAN Gateway HAT.

## Boot chain overview

| Stage | Location | Boot target list |
|---|---|---|
| Amlogic BootROM | SoC ROM | SPI/MMC switch = `MMC`: tries eMMC (`mmc 1`) first, then micro SD (`mmc 0`) if eMMC FIP is invalid; switch = `SPI`: SPI NOR first |
| U-Boot (installer image) | micro SD FIP (first 4 MB) | `boot_targets=mmc0` — micro SD only |
| U-Boot (target image) | eMMC FIP (first 4 MB) | `boot_targets=mmc1` — internal eMMC only (SD, USB, network targets removed by `meson64-mmc-only.patch`) |

The FIP (BL2 + U-Boot) is prepended to both WIC images by
`image_types_odroid.bbclass` using `amlogic-boot-fip` (`odroid-n2-plus`).
The BootROM looks for the FIP signature at **sector 1 (offset 512)** of the
boot device.

The target WIC is intentionally small: `IMAGE_ROOTFS_SIZE = "262144"` (256 MiB)
plus a 64 MiB boot partition. On a 16/32 GiB eMMC the installer must therefore
grow partition 2 and the ext4 filesystem to use the whole eMMC — this is what
`odroid-install` does with `parted resizepart 2 100%` + `resize2fs`.

## Build the images

Build the target image first, then the installer (which embeds the target WIC):

```bash
./setup-build.sh
source sources/openembedded-core/oe-init-build-env /tmp/opencode/yocto-build

MACHINE=odroid-n2plus bitbake core-image-lorawan
MACHINE=odroid-n2plus-installer bitbake core-image-lorawan-installer
```

Resulting artefacts in `$TMPDIR/deploy/images/`:

- `odroid-n2plus/core-image-lorawan-odroid-n2plus.rootfs.wic.bz2` — the target image
- `odroid-n2plus-installer/core-image-lorawan-installer-odroid-n2plus-installer.rootfs.wic.bz2` — the SD installer image

The installer rootfs carries the target WIC at
`/opt/install/core-image-lorawan-odroid-n2plus.rootfs.wic.bz2`.

## Prepare the installer micro SD card

On the host PC (replace `/dev/sdX` with the actual USB card reader — check
`lsblk` carefully):

```bash
sudo bmaptool copy \
  core-image-lorawan-installer-odroid-n2plus-installer.rootfs.wic.bz2 \
  /dev/sdX
```

Or: `bzcat <...>.wic.bz2 | sudo dd of=/dev/sdX bs=4M conv=fsync`.

## Controlling the bootloader for SD boot

### Hardware boot switch (jumper)

The ODROID-N2+ has a 2-position **SPI / MMC** boot switch near the eMMC slot:

- **`MMC`** (normal): BootROM loads the FIP from internal eMMC (`mmc 1`);
  if the eMMC FIP is missing/invalid it falls through to micro SD (`mmc 0`).
- **`SPI`**: BootROM loads SPI NOR (Petitboot if installed); use only if you
  want to bypass eMMC/SD completely.

With a **blank eMMC** (or after erasing its first 4 MB from U-Boot as shown
below) and the switch in `MMC`, power-on boots the installer directly from
the micro SD card.

### Debug UART console (115200 8N1)

Connect a 3.3 V USB-UART adapter to the **debug serial console header**
(next to HDMI; `ttyAML0`, 115200 baud). U-Boot prints its countdown there;
press any key to get the U-Boot prompt:

```text
Hit any key to stop autoboot:  0
ODROID-N2# mmc list
ODROID-N2# mmc dev 0      # micro SD
ODROID-N2# mmc dev 1      # internal eMMC
```

Useful commands:

```text
# Inspect available boot targets (installer vs installed U-Boot)
ODROID-N2# print boot_targets

# Force a one-shot boot from SD when eMMC already has a valid FIP
ODROID-N2# run bootcmd_mmc0

# Override the boot target for this boot only
ODROID-N2# setenv boot_targets mmc0
ODROID-N2# boot

# Make the BootROM fall through to SD on the next cold boot by
# invalidating the eMMC FIP (first 4 MB = 0x2000 sectors of 512 B)
ODROID-N2# mmc dev 1
ODROID-N2# mmc erase 0 0x2000
ODROID-N2# reset
```

An HDMI DDC EEPROM dongle programmed with `boot@SDC` at offset `0xf8`
(I2C address `0x52`) is another way to force SD boot without changing the
switch.

## Installation procedure

1. Set the boot switch to **`MMC`** and insert the installer micro SD card.
2. Power on with the debug UART connected. The installer init script gives a
   **10-second window** — press **Enter** on the UART console to abort and
   get a root shell for manual inspection (`/usr/bin/odroid-install
   --dry-run` is useful there), or let it continue automatically.
3. `/usr/bin/odroid-install` performs:
   - safety check that `/` is on `/dev/mmcblk0p2` (micro SD) and that
     `/dev/mmcblk1` (eMMC) is large enough;
   - writes the embedded target WIC image to `/dev/mmcblk1`
     (including its Amlogic FIP + eMMC-only U-Boot, vfat `/boot`, ext4 `/`);
   - grows eMMC partition 2 to `100%` with `parted resizepart` and expands
     ext4 with `resize2fs` so the **whole eMMC capacity is accessible**;
   - unmounts the SD `/boot` and zeroes the first 8 sectors of
     `/dev/mmcblk0` (invalidating the SD FIP), so the BootROM cannot fall
     back to SD;
   - logs everything to `/var/volatile/log/odroid-install.log` and reboots.
4. The board now boots **only from internal eMMC** (`boot_targets=mmc1`).
   Remove the micro SD card (its bootloader is invalidated).

For debugging without rebooting, run `/usr/bin/odroid-install --dry-run` or
`/usr/bin/odroid-install --no-reboot` from the installer shell.

## Post-install verification

A target-side checklist script is included in the layer at
`meta-lorawan/scripts/hw-verify.sh` (copy it to the board, e.g. over SCP, and
run `sh hw-verify.sh`). It checks boot device, full eMMC size, HAT devices,
`sx1302-gpio`, packet forwarder, services, RTC and network.

Manual checks:

```sh
# Bootloader / boot device
cat /proc/cmdline                 # root=UUID=... from eMMC rootfs
fw_printenv boot_targets 2>/dev/null || true
lsblk                            # mmcblk1 = eMMC (boot0/boot1 + p1/p2), mmcblk0 = SD

# Whole eMMC accessible
df -h /                          # / should be ~ full eMMC size minus 64 MB boot
blockdev --getsize64 /dev/mmcblk1

# SX1302 HAT
ls -l /dev/spidev0.0 /dev/spidev0.1 /dev/ttyAML1 /dev/gpiochip0
dmesg | grep -E 'spicc0|spidev|pcf8563|meson-g12a|dwmac'
gpioinfo /dev/gpiochip0 | grep -E 'line (65|70|72|81):'
cat /var/run/sx1302-gpio.pid
ps | grep -E 'lora_pkt_fwd|sx1302-gpio'
tail -50 /mnt/sdcard/logs/lora_pkt_fwd.log
tail -50 /mnt/sdcard/logs/loragw_hal.log

# Services
ps | grep -E 'chirpstack|mosquitto|redis|lorawan-portal'
hwclock -r                       # PCF8563 RTC on rtc0
```

Expected: `lora_pkt_fwd` talking to `127.0.0.1:1700`, gateway visible in
ChirpStack (`:8080`), portal on `https://<ip>/`.

## Recovery / re-installing

If the eMMC image needs to be replaced: boot the installer SD again by
invalidating the eMMC FIP from the debug UART (`mmc dev 1; mmc erase 0
0x2000; reset`), or re-flash a fresh installer SD card and boot with a blank
eMMC. The installation is idempotent — it overwrites eMMC and re-grows the
root filesystem.
