#!/bin/bash
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")"
base=portall-games-batocera
vm=Portall-RetroArch
app=portall-games-lakka
dir=/mnt/user/domains/$vm
disk=$dir/lakka.img
archive=Lakka-x11.x86_64-6.1.img.gz
digest=cc139235344142f0f30f4f667128fea6f54077425ce8b81cbbdac7a9cb4bb9d7
fail(){ echo "$*" >&2; exit 1; }
[[ -d /sys/class/net/br0 && -c /dev/dri/renderD128 ]] || fail 'br0 ou GPU absent'
[[ $(virsh domstate Portall-Batocera) == "shut off" ]] || fail 'Éteindre Batocera depuis son menu avant de continuer.'
[[ -z $(docker ps -q --filter name=portall-games-pad060 --filter name=portall-games-video-trial) ]] || fail 'Terminer le test en cours avec Ctrl+C.'
image=$(docker inspect -f '{{.Image}}' "$base")
panel=$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$base" | grep '^PANEL=')
[[ $panel == PANEL=192.168.1.18 ]] || fail "Vérifier IP Waveshare : $panel"
if [[ ${1:-install} == install ]]; then
  virsh list --all --name >domains.txt
  if grep -Fxq "$vm" domains.txt || [[ -e $dir || -L $dir ]] || docker inspect "$app" >/dev/null 2>&1; then
    fail "Installation existante détectée, aucun remplacement. Vérifier virsh list --all et docker ps -a."
  fi
  [[ $(df -Pk /mnt/user/domains | awk 'END{print $4}') -gt 14680064 ]] || fail 'Prévoir 14 Gio libres'
  [[ -z $(ss -H -ltn 'sport = :5996') ]] || fail '5996 occupé'
  chmod 644 bridge.py
  opts=(--network host --read-only --memory=256m --cap-drop=ALL --security-opt=no-new-privileges --log-opt max-size=5m --log-opt max-file=2 -e "$panel" -e PANEL_MODE=waveshare -e PG_LAKKA=1 -e PG_QUALITY=80 -e PG_DELTA=1 -v "$PWD/bridge.py:/app/bridge.py:ro")
  docker run --rm "${opts[@]}" --entrypoint python "$image" -Bc 'import sys; sys.path.insert(0,"/app");import bridge as b;assert b.LAKKA and not b.PAD and b.jpeg(b.canvas(1024,600),False)'
  if [[ ! -f $archive ]]; then
    curl -fL --retry 3 "https://le.builds.lakka.tv/x11.x86_64/$archive" -o "$archive.part"
    mv "$archive.part" "$archive"
  fi
  echo "$digest  $archive" | sha256sum -c -
  mkdir "$dir"
  gzip -dc "$archive" >"$disk.part"
  [[ $(stat -c %s "$disk.part") == 2186280960 ]] || fail 'Taille brute inattendue'
  truncate -s 12G "$disk.part"
  mv "$disk.part" "$disk"
  virsh define --validate vm.xml
  docker create --name "$app" "${opts[@]}" --label net.unraid.docker.icon=https://raw.githubusercontent.com/youkorr/PortallGames/feature/batocera-video/client/icon.png "$image"
elif [[ $1 != start ]]; then fail 'Usage: bash install.sh [start]'; fi
[[ $(virsh domblklist "$vm" | awk '$1=="sda"{print $2}') == "$disk" ]] || fail 'Disque inattendu'
docker inspect "$app" >/dev/null
if [[ $(virsh domstate "$vm") == "shut off" ]]; then
  [[ $(awk '/MemAvailable:/{print $2}' /proc/meminfo) -ge 3145728 ]] || fail 'Moins de 3 Gio disponibles. Réessayer avec bash install.sh start'
  virsh start "$vm"
fi
virsh domdisplay "$vm"
if [[ $(docker inspect -f '{{.State.Running}}' "$base") == true ]]; then docker stop -t 3 "$base"; fi
docker start "$app"
echo 'Premier boot : laisser le mode live démarrer. Ne pas interrompre le redimensionnement.'
sleep 8
virsh list --all
docker logs --since 15s --tail 10 "$app"
