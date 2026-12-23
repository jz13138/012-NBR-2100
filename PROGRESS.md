# Progress — Odroid-N+ port of meta-lorawan (Waveshare SX1302 HAT)

Branch: `Odroid-N+` (from `main` @ d59f7cc). All design/research work from
the earlier session is finished; no full image build has been run yet.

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

Files created so far (untracked, to be committed):

- `meta-lorawan/conf/machine/odroid-n2plus.conf`
- `meta-lorawan/classes/image_types_odroid.bbclass`
- `meta-lorawan/files/wic/sdimage-odroid-n2plus.wks`
- `meta-lorawan/recipes-bsp/trusted-firmware-a/amlogic-boot-fip.bb`
- `meta-lorawan/recipes-bsp/u-boot/u-boot_%.bbappend`
- `meta-lorawan/recipes-bsp/u-boot/files/meson64-mmc-only.patch`

## Not yet done

See `ToDo.md`.
