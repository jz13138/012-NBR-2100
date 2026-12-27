#!/bin/sh
# Target-side hardware verification for the ODROID-N2+ / Waveshare SX1302 HAT.
# Run on the installed system (or the installer before it reboots):
#   sh /path/to/hw-verify.sh
set -u

fail=0
ok()   { printf 'PASS  %s\n' "$*"; }
bad()  { printf 'FAIL  %s\n' "$*"; fail=1; }
info() { printf '      %s\n' "$*"; }

echo "== boot =="
printf 'kernel: %s\n' "$(uname -r)"
if grep -q 'root=' /proc/cmdline; then
    ok "cmdline: $(cat /proc/cmdline)"
else
    bad "no root= on kernel cmdline"
fi
if [ -b /dev/mmcblk1 ]; then
    ok "internal eMMC present: $(blockdev --getsize64 /dev/mmcblk1 2>/dev/null || echo unknown) bytes"
else
    bad "/dev/mmcblk1 (eMMC) not found"
fi
if [ -b /dev/mmcblk0 ]; then
    info "micro SD: $(blockdev --getsize64 /dev/mmcblk0 2>/dev/null || echo unknown) bytes"
fi
df -h / 2>/dev/null | tail -1 | sed 's/^/      /'

echo "== SX1302 HAT =="
for dev in /dev/spidev0.0 /dev/spidev0.1 /dev/ttyAML1 /dev/gpiochip0; do
    [ -e "$dev" ] && ok "$dev present" || bad "$dev missing"
done
if command -v gpiodetect >/dev/null 2>&1; then
    gpiodetect | sed 's/^/      /'
fi
if command -v gpioinfo >/dev/null 2>&1; then
    gpioinfo /dev/gpiochip0 2>/dev/null | grep -E 'line (65|70|72|81):' | sed 's/^/      /'
fi
if command -v /usr/bin/sx1302-gpio >/dev/null 2>&1; then
    if /usr/bin/sx1302-gpio status >/dev/null 2>&1; then
        ok "sx1302-gpio running"
    else
        bad "sx1302-gpio not running"
    fi
fi

echo "== services =="
for svc in chirpstack chirpstack-gateway-bridge mosquitto redis lorawan-portal; do
    if pidof "$svc" >/dev/null 2>&1; then
        ok "$svc running"
    else
        bad "$svc not running"
    fi
done

echo "== packet forwarder =="
if pidof lora_pkt_fwd >/dev/null 2>&1; then
    ok "lora_pkt_fwd running"
else
    bad "lora_pkt_fwd not running"
fi
for log in /mnt/sdcard/logs/lora_pkt_fwd.log /mnt/sdcard/logs/loragw_hal.log; do
    if [ -f "$log" ]; then
        ok "$log exists"
        tail -5 "$log" | sed 's/^/      /'
    else
        info "$log not found (micro SD not mounted?)"
    fi
done

echo "== RTC / network =="
if [ -c /dev/rtc0 ]; then
    ok "/dev/rtc0 present"
    hwclock -r 2>/dev/null | sed 's/^/      /' || true
else
    bad "/dev/rtc0 missing"
fi
ip -brief addr 2>/dev/null | sed 's/^/      /' || true

echo
if [ "$fail" -eq 0 ]; then
    echo "All checks passed."
else
    echo "Some checks failed (see FAIL lines above)."
fi
exit "$fail"