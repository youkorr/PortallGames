#!/bin/bash
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")"
vm=Portall-Debian
dir=/mnt/user/domains/$vm
name=portall-games-debian
base=portall-games-batocera
fail(){ echo "$*" >&2; exit 1; }
case ${1:-install} in
  install|start) ;;
  *) fail 'Usage: bash install.sh [install|start] [classic|pad]' ;;
esac
case ${2:-classic} in
  classic) pad=0 ;;
  pad) pad=1 ;;
  *) fail 'classic ou pad' ;;
esac
for other in Portall-RetroArch Portall-Batocera; do
  [[ $(virsh domstate "$other") == 'shut off' ]] || fail "Éteindre $other depuis son système."
done
if docker ps --format '{{.Names}}'|grep -E '^portall-games($|-)'|grep -v "^$name$"; then
  fail 'Arrêter les autres passerelles PortallGames ci-dessus.'
fi
[[ -c /dev/dri/renderD128 && -d /sys/class/net/br0 ]] || fail 'GPU ou br0 absent'
image=$(docker inspect -f '{{.Image}}' "$base")
panel=$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$base"|grep '^PANEL=')
[[ $panel == PANEL=* ]] || fail "Adresse de la carte absente"
docker run --rm --network none --read-only --cap-drop=ALL --entrypoint python "$image" -Bc '
import ipaddress,sys
ip=ipaddress.IPv4Address(sys.argv[1])
if not any(ip in ipaddress.ip_network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")):
    raise SystemExit("Adresse privée IPv4 requise")
' "${panel#PANEL=}"
chmod 644 bridge.py
opts=(--network host --read-only --memory=256m --cap-drop=ALL --security-opt=no-new-privileges --log-opt max-size=5m --log-opt max-file=2 -e "$panel" -e PANEL_MODE=waveshare -e PG_DEBIAN=1 -e PG_PAD="$pad" -e PG_DELTA=1 -e PG_QUALITY=80 -v "$PWD/bridge.py:/app/bridge.py:ro")
docker run --rm "${opts[@]}" --entrypoint python "$image" -Bc 'import sys; sys.path.insert(0,"/app");import bridge as b;assert b.DEBIAN and b.jpeg(b.canvas(1024,600),False)'
if [[ ${1:-install} == install ]]; then
  for tool in qemu-img mformat mcopy sha512sum; do command -v "$tool" || fail "Absent: $tool"; done
  virsh list --all --name >domains.txt
  if grep -Fxq "$vm" domains.txt || [[ -e $dir || -L $dir ]] || docker inspect "$name" >/dev/null 2>&1; then
    fail 'Installation existante conservée. Si complète utiliser bash install.sh start'
  fi
  [[ $(df -Pk /mnt/user/domains|awk 'END{print $4}') -gt 13631488 ]] || fail 'Prévoir 13 Gio libres'
  [[ -z $(ss -H -ltn 'sport = :5995 or sport = :15061') ]] || fail 'Port déjà utilisé'
  f=debian-13-generic-amd64-20261209-2687.qcow2
  url=https://cloud.debian.org/images/cloud/trixie/20261209-2687/$f
  hash=57c43b80ddfa1d097bbc97d4cade1b13e6804bbd292e529354a5abe492e43a4f9b215f38ec6229cd517621caa2970fba7905a3df5b7869de26faa42e5ad77795
  tmp=$(mktemp -d "$PWD/build.XXXXXX")
  printf 'instance-id: portall-debian-01\nlocal-hostname: portall-debian\n' >"$tmp/meta-data"
  truncate -s 8M "$tmp/seed.img"
  mformat -i "$tmp/seed.img" -v CIDATA ::
  mcopy -i "$tmp/seed.img" user-data "$tmp/meta-data" ::/
  mcopy -i "$tmp/seed.img" ::/user-data - | cmp - user-data
  curl -fL --retry 3 "$url" -o "$tmp/os"
  echo "$hash  $tmp/os" |sha512sum -c -
  qemu-img resize -f qcow2 "$tmp/os" 12G
  mkdir "$dir"
  mv "$tmp/os" "$dir/debian.qcow2"
  mv "$tmp/seed.img" "$dir/seed.img"
  virsh define --validate vm.xml
fi
[[ $(virsh domblklist "$vm"|awk '$1=="vda"{print $2}') == "$dir/debian.qcow2" ]] || fail 'Disque inattendu'
if [[ $(virsh domstate "$vm") == "shut off" ]]; then
  [[ $(awk '/MemAvailable:/{print $2}' /proc/meminfo) -ge 3145728 ]] || fail 'Moins de 3 Gio libres'
  virsh start "$vm"
fi
virsh domstate "$vm"
virsh domdisplay "$vm"
if docker inspect "$name" >/dev/null 2>&1; then
  [[ $(docker inspect -f '{{index .Config.Labels "org.portall.owner"}}' "$name") == pg-debian-01 ]] || fail 'Conteneur inconnu'
  docker rm -f "$name"
fi
docker run -d --name "$name" --label org.portall.owner=pg-debian-01 --label net.unraid.docker.icon=https://raw.githubusercontent.com/youkorr/PortallGames/feature/batocera-video/client/icon.png "${opts[@]}" "$image"
echo 'Premier démarrage : installation automatique. Suivi :'
echo "tail -f $dir/boot.log"
