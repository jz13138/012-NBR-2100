# The gateway uses dhcpcd for IPv4+IPv6 on eth0 (see the dhcpcd
# bbappend).  Keep only the loopback interface in ifupdown so its
# BusyBox udhcpc does not race dhcpcd for eth0.
do_install:append() {
    install -d ${D}${sysconfdir}/network
    cat > ${D}${sysconfdir}/network/interfaces <<'EOF'
# /etc/network/interfaces - loopback only; eth0 is managed by dhcpcd.
auto lo
iface lo inet loopback
EOF
}
