#!/bin/bash
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")"
old=portall-games-debian
new=portall-games-auto
if [[ ${1:-} == retour ]]; then
    if docker inspect "$new" >/dev/null 2>&1; then
        [[ $(docker inspect -f '{{index .Config.Labels "org.portall.owner"}}' "$new") == auto07 ]] || exit 1
        docker stop "$new"
    fi
    docker start "$old"
    exit
fi
vm=
for candidate in Portall-Debian-Plus Portall-Debian; do
    if [[ $(virsh domstate "$candidate" 2>/dev/null) == running ]] &&
       [[ $(virsh domdisplay "$candidate" --type vnc) == vnc://127.0.0.1:95 ]]; then
        vm=$candidate
        break
    fi
done
[[ -n $vm ]] || { echo "Aucune VM Debian active avec VNC local sur 5995"; exit 1; }
echo "VM sélectionnée $vm"
image=$(docker inspect -f '{{.Image}}' "$old")
screen=${1:-}
if [[ -z $screen ]]; then read -rp "ID affiché dans PortallAuto ou IP:port en mode manuel > " screen; fi
mode=${2:-keyboard}
case "$mode" in keyboard|auto|virtio) ;; *) echo "Mode inconnu"; exit 1 ;; esac
opts=(-e PG_INPUT="$mode" --network host --read-only --memory=256m --cap-drop=ALL --security-opt=no-new-privileges
 --log-opt max-size=5m --log-opt max-file=2 -e PG_SCREEN="$screen" -e PANEL_MODE=legacy-native
 -e PG_DELTA=1 -e PG_QUALITY=80 -v "$PWD/bridge.py:/app/bridge.py:ro"
 -v "$PWD/connect.py:/app/connect.py:ro" --entrypoint python)
[[ -f bridge.py && -f connect.py ]] || exit 1
docker run --rm "${opts[@]}" -e PG_CHECK=1 "$image" -Bu /app/connect.py
if docker inspect "$new" >/dev/null 2>&1; then
    [[ $(docker inspect -f '{{index .Config.Labels "org.portall.owner"}}' "$new") == auto07 ]] || exit 1
    docker rm -f "$new"
fi
running=$(docker inspect -f '{{.State.Running}}' "$old")
if [[ $running == true ]]; then docker stop "$old"; fi
if ! docker run -d --name "$new" --label org.portall.owner=auto07 "${opts[@]}" "$image" -Bu /app/connect.py; then
    if [[ $running == true ]]; then docker start "$old"; fi
    exit 1
fi
sleep 5
docker logs --tail 10 "$new"
