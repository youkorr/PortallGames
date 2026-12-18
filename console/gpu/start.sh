#!/bin/bash
# Upgrade only an existing managed Preview 1. Never manipulate libvirt or other containers.
set -euo pipefail
cd "$(dirname "$0")"
old=portall-games-one
name=portall-games-gpu
image=portall-games:1.0-preview2
node=/dev/dri/renderD128
roms=/mnt/user/PortallGames/roms
data=/mnt/user/appdata/portall-games/one-data
fail(){ echo "$*" >&2; exit 1; }
exists(){ docker container inspect "$1" >/dev/null 2>&1; }
running(){ [[ $(docker inspect -f '{{.State.Running}}' "$1" 2>/dev/null) == true ]]; }
owner(){ docker inspect -f '{{index .Config.Labels "org.portall.owner"}}' "$1"; }
screen_id(){ docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$1" | sed -n 's/^PG_SCREEN=//p'; }
[[ -f /etc/unraid-version ]] || fail "Unraid requis."
docker info >/dev/null 2>&1 || fail "Docker indisponible."
exists "$old" && [[ $(owner "$old") == one-preview1 ]] || fail "Preview 1 requise. Conserver portall-games-one."
if exists "$name"; then
    [[ $(owner "$name") == one-preview2 ]] || fail "Ce nom de conteneur est déjà utilisé."
fi
case "${1:-start}" in
    retour)
        if running "$name"; then docker stop -t 15 "$name"; fi
        if ! running "$old"; then docker start "$old"; fi
        exit ;;
    fps)
        case "${2:-}" in 0|30|45|60) ;; *) fail "Choisir 30, 45, 60 ou 0 pour libre." ;; esac
        running "$name" || fail "Démarrer la Preview 2."
        docker exec "$name" python3 -Bc 'import os,sys,tempfile
with tempfile.NamedTemporaryFile(dir="/tmp",delete=False) as f:
    f.write(sys.argv[1].encode())
os.replace(f.name,"/tmp/pg-fps")' "$2"
        echo "Cadence $2 au prochain relevé. Retour à 60 au redémarrage."
        exit ;;
    start|test) ;;
    *) fail "Utiliser start, test, fps ou retour." ;;
esac
screen=$(screen_id "$old")
[[ $screen =~ ^[0-9A-F]{8}$ && $screen != 00000000 ]] || fail "ID de la Preview 1 invalide."
if exists "$name"; then
    [[ $(screen_id "$name") == "$screen" ]] || fail "Écran différent sur la Preview 2."
    if running "$name"; then docker logs --tail 12 "$name"; exit; fi
fi
[[ -d $roms && -d $data && ! -L $roms && ! -L $data ]] || fail "Dossiers de la Preview 1 absents."
[[ -c $node && $(cat /sys/class/drm/renderD128/device/vendor) == 0x8086 ]] || fail "Le périphérique renderD128 Intel est introuvable. Preview 1 conservée."
[[ $(awk '/MemAvailable:/{print $2}' /proc/meminfo) -ge 1572864 ]] || fail "Prévoir au moins 1,5 Gio disponibles."
if ! docker image inspect "$image" >/dev/null 2>&1; then bash build.sh; fi
if exists "$name"; then
    [[ $(docker inspect -f '{{.Image}}' "$name") == "$(docker image inspect -f '{{.Id}}' "$image")" ]] || fail "Le conteneur d'essai utilise une autre image."
fi
options=(--read-only --memory=2g --cpus=2 --pids-limit=192 --init --cap-drop=ALL
    --security-opt=no-new-privileges --tmpfs /tmp:rw,nosuid,nodev,size=256m,mode=1777
    --device "$node:$node:rw" --group-add "$(stat -c '%g' "$node")"
    -e "PG_SCREEN=$screen" --log-opt max-size=5m --log-opt max-file=2)
echo "Autotest Intel hors réseau, la Preview 1 reste disponible."
# Smoke test gets neither the user's ROMs nor writable access to the saves.
if ! docker run --rm --network none "${options[@]}" --tmpfs /data:rw,nosuid,nodev,size=64m,mode=1777 \
     "$image" --check >intel.log 2>&1 || ! bash check.sh intel.log; then
    grep -Ei 'EGL|VGL|error|renderer|DRM|failed|renderD' intel.log | tail -28 || true
    tail -5 intel.log
    fail "Rendu Intel non confirmé. Preview 1 conservée. Voir gpu/intel.log."
fi
echo "Autotest Intel OK pour l'écran $screen"
if [[ ${1:-start} == test ]]; then exit; fi
if ! exists "$name"; then
    docker create --name "$name" --label org.portall.owner=one-preview2 \
        --label net.unraid.docker.icon=https://raw.githubusercontent.com/youkorr/PortallGames/1f9609cf25bb17dfca9e7b787123b0a83794552e/client/icon.png \
        --mount "type=bind,src=$roms,dst=/roms,readonly" --mount "type=bind,src=$data,dst=/data" \
        --network host "${options[@]}" "$image"
fi
restore=0
rollback(){
    if ((restore)); then
        if running "$name"; then docker stop -t 15 "$name" || return; fi
        docker start "$old" || true
    fi
}
trap rollback EXIT
if running "$old"; then
    restore=1
    docker stop -t 15 "$old"
fi
docker start "$name"
sleep 5
docker logs --tail 15 "$name"
running "$name" || fail "Démarrage interrompu."
restore=0
echo "Preview 2 démarrée. Ouvre PortallGames ou PortallAuto sur la carte $screen."
