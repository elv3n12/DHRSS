#!/bin/busybox sh
# VM sans périphérique sonore. hvc0 pour les états et hvc1 pour le PCM seul.
[ "$$" = 1 ] && [ -f /reference.raw ] && [ -x /engine/soloist ] || exit 2
bb=/bin/busybox
umask 077
$bb mount -t devtmpfs devtmpfs /dev
$bb mount -t proc proc /proc
$bb mount -t sysfs sysfs /sys
exec </dev/hvc0 >/dev/hvc0 2>/dev/null
$bb stty raw -echo || { $bb poweroff -f; exit 1; }
end() {
    [ -z "$client" ] || kill "$client"
    [ -z "$server" ] || kill "$server"
    echo "DHRSS END $1"
    $bb poweroff -f
    exit 1
}
trap 'end stop' INT TERM
$bb mkdir -p /dev/shm /run/pw /state
$bb mount -t tmpfs -o size=32m tmpfs /dev/shm || end memory
$bb mount -t tmpfs -o size=180m tmpfs /tmp || end cache
$bb chmod 700 /run/pw
export HOME=/tmp LANG=C.UTF-8 XDG_RUNTIME_DIR=/run/pw
export PIPEWIRE_CONFIG_DIR=/engine PIPEWIRE_MODULE_DIR=/engine/lib/pipewire-0.3
export SPA_PLUGIN_DIR=/engine/lib/spa-0.2
export LD_LIBRARY_PATH=/engine/lib
ld=/engine/lib/ld-linux-aarch64.so.1
exec 3<>/dev/hvc1
$bb stty raw -echo -opost -onlcr <&3 || end fifo
$bb mkfifo /run/pcm || end fifo
$bb cat /run/pcm >&3 &
$ld /engine/pipewire >/dev/null &
server=$!
n=0
while [ ! -S /run/pw/pipewire-0 ]; do
    n=$((n+1))
    [ "$n" -lt 50 ] || end pipewire
    $bb sleep 0.1
done
route() {
    $ld /engine/pw-link -o >/tmp/outputs
    [ "$($bb wc -l </tmp/outputs)" -eq 2 ] || return 1
    $ld /engine/pw-link -l >/tmp/links
    for ch in FL FR; do
        $bb grep -q "DHRSS:playback_$ch" /tmp/links && continue
        src=$($bb grep ":output_$ch$" /tmp/outputs | $bb head -n1)
        if [ -z "$src" ]; then
            n=1
            [ "$ch" = "FR" ] && n=2
            src=$($bb sed -n "$n"p /tmp/outputs)
        fi
        $ld /engine/pw-link "$src" "DHRSS:playback_$ch" >/dev/null || return 1
    done
    return 0
}
if $bb grep -q 'dhrss=check' /proc/cmdline; then
    $ld /engine/soloist --version >/dev/null || end client
    $ld /engine/pw-cat --playback --raw --rate=44100 --channels=2 --format=f32 --target=0 -P \
        '{ node.name = Player adapter.auto-port-config = { mode = dsp monitor = false position = preserve } }' \
        - </reference.raw >/dev/null &
    client=$!
    $bb sleep 0.7
    route || end route
    wait "$client" || end signal
    $bb sleep 0.3
    end check
fi
$bb hostname dhrss
$bb mount -t virtiofs -o nosuid,nodev,noexec dhrss-state /state || end state
for driver in failover net_failover virtio_net; do $bb insmod /$driver.ko || end net; done
$bb ifconfig lo up
$bb ifconfig eth0 up
$bb udhcpc -f -q -n -i eth0 -t 4 -T 2 -s /dhcp >/dev/null || end dhcp
echo 'DHRSS READY'
IFS= read -r name || end name
IFS= read -r key || end key
if [ -n "$key" ]; then
    printf '%s\n' "$key" | $ld /engine/soloist setup-api-key -D /state >/dev/null || end key
fi
unset key
$ld /engine/soloist -D /state -C /tmp/cache -z 100 -n "$name" --audio-device DHRSS \
    --ws 127.0.0.1:0 --initial-volume 10 >/dev/null &
client=$!
echo 'DHRSS RUNNING'
# L’unique écoute IPv4 non bouclée appartient à la découverte Spotify.
# La commande WebSocket n’écoute que sur 127.0.0.1.
ip=$($bb ip -4 addr show dev eth0 | $bb awk '/inet / { print $2 }')
for k in $($bb seq 1 16); do
    port=$($bb awk '$2 ~ /^00000000:/ && $4=="0A" {print substr($2,10); exit}' /proc/net/tcp)
    if [ -n "$port" ]; then
        echo "DHRSS PAIR $ip $port"
        break
    fi
    $bb sleep 0.3
done
while kill -0 "$client" 2>/dev/null; do
    if route; then echo 'DHRSS ROUTED'; else echo 'DHRSS WAIT'; fi
    if $bb timeout 3 "$ld" /engine/soloist ctl now --json -D /state >/tmp/now; then
        echo 'DHRSS STATUS'
        $bb base64 /tmp/now
        echo 'DHRSS DONE'
    else
        echo 'DHRSS IDLE'
    fi
    if IFS= read -r -t 0.4 cmd; then [ "$cmd" = "STOP" ] && end stop; fi
done
wait "$client"
end "client-$?"
