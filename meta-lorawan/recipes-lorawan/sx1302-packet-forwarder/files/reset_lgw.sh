#!/bin/sh
# Compatibility wrapper invoked by lora_pkt_fwd for HAT reset/power control.
# The real GPIO handling uses libgpiod v2 (sysfs GPIO is not used).
exec /usr/bin/sx1302-gpio "$@"
