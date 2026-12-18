#!/bin/busybox sh
bb=/bin/busybox
case "$1" in
    bound|renew)
        $bb ifconfig "$interface" "$ip" netmask "$subnet" up
        set -- $router
        $bb route add default gw "$1" dev "$interface"
        for server in $dns; do echo "nameserver $server"; done >/etc/resolv.conf
        ;;
esac
