#!/bin/bash
# PortallGames 1.0 preview. No VM changes, no privileged devices, no Docker socket in the app.
set -euo pipefail
cd "$(dirname "$0")"
name=portall-games-one
image=portall-games:1.0-preview1
old=portall-games-auto
roms=/mnt/user/PortallGames/roms
data=/mnt/user/appdata/portall-games/one-data
fail(){ echo "$*" >&2; exit 1; }
exists(){ docker container inspect "$1" >/dev/null 2>&1; }
running(){ [[ $(docker inspect -f '{{.State.Running}}' "$1" 2>/dev/null) == true ]]; }
owner(){ docker inspect -f '{{index .Config.Labels "org.portall.owner"}}' "$1"; }
[[ -f /etc/unraid-version ]] || fail "Ce script est prévu pour Unraid."
docker info >/dev/null 2>&1 || fail "Docker indisponible"
if exists "$name"; then
    [[ $(owner "$name") == one-preview1 ]] || fail "Nom déjà utilisé, conteneur conservé."
fi
if [[ ${1:-} == retour ]]; then
    exists "$old" && [[ $(owner "$old") == auto07 ]] || fail "Passerelle 0.7 absente."
    [[ $(LC_ALL=C virsh domstate Portall-Debian-Plus 2>/dev/null) == running ]] || fail "Démarrer Portall-Debian-Plus avant le retour."
    if running "$name"; then docker stop -t 15 "$name"; fi
    docker start "$old"
    exit
fi
screen=${1:-}
if [[ -z $screen ]]; then read -rp "ID affiché sur la carte (8 caractères) > " screen; fi
screen=${screen^^}
[[ $screen =~ ^[0-9A-F]{8}$ && $screen != 00000000 ]] || fail "Identifiant d'écran incorrect."
if exists "$name"; then
    previous=$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$name" | sed -n 's/^PG_SCREEN=//p')
    [[ $screen == "$previous" ]] || fail "Ce conteneur utilise déjà l'écran $previous. Voir le guide pour changer de carte."
    if running "$name"; then docker logs --tail 8 "$name"; exit; fi
fi
[[ -d /mnt/user/PortallGames && ! -L /mnt/user/PortallGames ]] || fail "Créer le partage privé PortallGames dans Unraid."
for dir in "$roms" "$roms"/{psp,psx,nes,snes,gb,gbc,gba,nds,megadrive,mastersystem,gamegear}; do
    [[ ! -L $dir ]] || fail "Lien symbolique refusé $dir"
    if [[ ! -e $dir ]]; then install -d -o nobody -g users -m 0775 "$dir"; fi
    [[ -d $dir ]] || fail "Dossier attendu $dir"
done
[[ ! -L $data && ! -L ${data%/*} ]] || fail "Lien appdata refusé."
if [[ ! -d $data ]]; then install -d -o nobody -g users -m 0750 "$data"; fi
[[ $(awk '/MemAvailable:/{print $2}' /proc/meminfo) -ge 1572864 ]] || fail "Prévoir au moins 1,5 Gio disponibles. Tu peux arrêter proprement la VM de jeu."
if ! docker image inspect "$image" >/dev/null 2>&1; then bash build.sh; fi
options=(--read-only --memory=2g --cpus=2 --pids-limit=192 --init --cap-drop=ALL
    --security-opt=no-new-privileges --tmpfs /tmp:rw,nosuid,nodev,size=256m,mode=1777
    --mount "type=bind,src=$roms,dst=/roms,readonly" --mount "type=bind,src=$data,dst=/data"
    -e "PG_SCREEN=$screen" --log-opt max-size=5m --log-opt max-file=2)
echo "Vérification de RetroArch et du jeu de démonstration"
if ! docker run --rm --network none "${options[@]}" "$image" --check >autotest.log 2>&1; then
    tail -40 autotest.log
    fail "Échec de l’autotest. La passerelle existante est conservée."
fi
tail -2 autotest.log
if ! exists "$name"; then
    docker create --name "$name" --label org.portall.owner=one-preview1 \
        --label net.unraid.docker.icon=https://raw.githubusercontent.com/youkorr/PortallGames/72377f9656bf5c6a3ae8fb753c9289f12446d7a4/client/icon.png \
        --network host "${options[@]}" "$image"
fi
restore=0
rollback(){
    if ((restore)); then
        echo "Rétablissement de la passerelle 0.7"
        if running "$name"; then docker stop -t 15 "$name" || true; fi
        docker start "$old" || true
    fi
}
trap rollback EXIT
if running "$old"; then
    [[ $(owner "$old") == auto07 ]] || fail "La passerelle existante n'appartient pas à PortallAuto."
    restore=1
    docker stop -t 15 "$old"
fi
docker start "$name"
sleep 4
docker logs --tail 12 "$name"
running "$name" || fail "Démarrage interrompu."
restore=0
echo "PortallGames attend l'écran $screen. Ouvre la PAPP sur le réseau local."
