# ToDo — Odroid-N+ port of meta-lorawan

Outstanding work:

1. Kernel (Linux 7.2) for `odroid-n2plus`:
   - `meta-lorawan/recipes-kernel/linux/linux-yocto_%.bbappend`
     (FILESEXTRAPATHS prepend, SRC_URI patch entries, `KBUILD_DEFCONFIG:odroid-n2plus = "defconfig"`)
   - config fragment `meta-lorawan/recipes-kernel/linux/files/odroid-n2plus.cfg`
     (CONFIG_SPI, CONFIG_SPI_MESON_SPICC, CONFIG_SPI_SPIDEV, CONFIG_RTC_DRV_PCF8563,
     CONFIG_RTC_HCTOSYS, CONFIG_RTC_HCTOSYS_DEVICE="rtc0", CONFIG_RTC_SYSTOHC,
     CONFIG_STMMAC_ETH, CONFIG_DWMAC_MESON, CONFIG_MESON_GXL_PHY, CONFIG_PWM_MESON,
     CONFIG_PINCTRL_MESON_G12A, CONFIG_COMMON_CLK_G12A, CONFIG_GPIOLIB)
   - DTS patch for `arch/arm64/boot/dts/amlogic/meson-g12b-odroid-n2-plus.dts`
     (aliases serial1 = &uart_A; enable &uart_A with uart_a_pins;
     enable &spicc0 with spicc0_x_pins and cs-gpios = GPIOX_10, GPIOA_4;
     add semtech,sx1301 spidev@0 (reg 0) and spidev@1 (reg 1)).
   - test that the patches apply to the Linux 7.2 tree.
2. Waveshare SX1302 LoRaWAN Gateway HAT:
   - packet forwarder recipe building the `siwahongzhong/sx1302_hal`
     fork (SRCREV fd682035c9f7f90b99edb5992c7617840a282e89):
     `make -C libtools all`, `make -C libloragw libloragw.a`,
     `make -C packet_forwarder all` with CROSS_COMPILE=$(TARGET_PREFIX);
     install /usr/bin/lora_pkt_fwd, /etc/sx1302_hal/global_conf.json
     (server 127.0.0.1:1700, com_path /dev/spidev0.0,
     sx1261_conf.spi_path /dev/spidev0.1, gps_tty_path /dev/ttyAML1),
     license handling (LICENSE.TXT md5 d2119120bd616e725f4580070bd9ee19).
   - libgpiod v2 reset helper (`/usr/bin/sx1302-gpio`, C, lines GPIOX_0=65,
     GPIOX_5=70, GPIOX_7=72, GPIOX_16=81 on /dev/gpiochip0; CS lines
     GPIOX_10/GPIOA_4 are kernel cs-gpios), pidfile /var/run/sx1302-gpio.pid,
     start/stop with the reset sequence (POWER_EN=1, SX1302_RESET=1,0,
     SX1261_RESET=0,1, AD5338R_RESET=0,1).
   - `/usr/bin/reset_lgw.sh` wrapper (start/stop -> sx1302-gpio);
     patch `lora_pkt_fwd.c` to call `/usr/bin/reset_lgw.sh` instead of
     `./reset_lgw.sh`.
   - packet forwarder init script (logs to /mnt/sdcard/logs).
3. Micro SD mount: sysvinit script mounting the SD card (mmcblk0p1 or
   mmcblk0) at /mnt/sdcard; wire logging to /mnt/sdcard/logs.
4. packagegroup-lorawan: add the sx1302 HAT packages, libgpiod, SD mount.
5. core-image-lorawan description update (ODROID), layer.conf comment.
6. setup-build.sh: default MACHINE = "odroid-n2plus"; migrate an existing
   local.conf (MACHINE = "raspberrypi-cm3-emmc" -> "odroid-n2plus").
7. README.md: ODROID deploy/boot/flash instructions, HAT wiring, micro SD
   logging; keep CM3+ docs.
8. test.sh: extend for ODROID (bitbake -p, dry-run, patch-apply checks).
9. Validate: ./setup-build.sh, ./test.sh, bitbake -p, bitbake -n core-image-lorawan.
