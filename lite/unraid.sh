#!/bin/bash
set -euo pipefail
export LC_ALL=C
cd /mnt/user/appdata/portall-lite/lite
old=portall-games-batocera
new=portall-games-lite
vm=Portall-Lite
case ${1:-} in
build)
  if virsh dominfo "$vm" >/dev/null 2>&1; then echo "Lite existe déjà"; exit 1; fi
  mkdir -p out
  docker run --rm --name portall-lite-build --memory=1g --cpus=2 \
    -v "$(dirname "$PWD"):/source:ro" -v "$PWD/out:/source/lite/out:rw" \
    debian:13-slim bash -euc '
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -qq
    apt-get install -y --no-install-recommends ca-certificates curl gcc libc6-dev pkg-config libsdl2-dev libsdl2-ttf-dev libsdl2-image-dev libdrm-dev libfreetype-dev zlib1g-dev fonts-dejavu-core cpio xz-utils \
      libqt5core5t64 libqt5gui5t64 libqt5widgets5t64 libqt5network5t64 \
      libjack-jackd2-0 libpipewire-0.3-0t64 libv4l-0t64 \
      libavcodec61 libavformat61 libavutil59 libswscale8 libswresample5
    mkdir -p /tmp/gil/launcher
    cd /tmp/gil
    while read -r hash file; do
      curl -fsSL --retry 3 "https://raw.githubusercontent.com/giltal/RetroArch-PI/32688c5bb34904707c28fc1f9ad1559b01d4753d/$file" -o "$file"
    done < /source/lite/gil.sha256
    bash /source/lite/image.sh /tmp/gil'
  chmod 644 out/linux out/initrd.gz bridge.py
  gzip -t out/initrd.gz
  ls -lh out
  ;;
start)
  test -s out/linux && test -s out/initrd.gz || { echo "Image absente ou incomplète. Relancer bash unraid.sh build." >&2; exit 1; }
  virsh list >/dev/null
  if virsh dominfo "$vm" >/dev/null 2>&1 || docker inspect "$new" >/dev/null 2>&1; then echo 'Lite déjà présent'; exit 1; fi
  if [ "$(docker inspect -f '{{.State.Running}}' "$old")" != false ]; then echo "Arrêter la passerelle Batocera avant le test"; exit 1; fi
  img=$(docker inspect -f '{{.Image}}' "$old")
  panel=$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$old" | grep '^PANEL=')
  awk '/MemAvailable/{exit ($2<1400000)}' /proc/meminfo || { echo 'Mémoire insuffisante'; exit 1; }
  virsh create --validate lite.xml
  virsh domuuid "$vm" >out/session
  docker run -d --rm --name "$new" --network host --read-only --memory=256m --cap-drop=ALL --security-opt=no-new-privileges \
    --log-opt max-size=5m --log-opt max-file=2 -v "$PWD/bridge.py:/app/bridge.py:ro" -e "$panel" -e PANEL_MODE=waveshare "$img"
  ;;
stop)
  id=$(cat out/session)
  if [ "$(virsh domuuid "$vm")" = "$id" ] && [ "$(virsh domname "$id")" = "$vm" ]; then
    if docker inspect "$new" >/dev/null 2>&1; then docker stop -t 3 "$new"; fi
    virsh destroy "$id"
  else echo 'Session Lite introuvable'; exit 1; fi
  ;;
*) echo 'bash unraid.sh build | start | stop'; exit 1;;
esac
