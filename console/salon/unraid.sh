#!/bin/bash
# SPDX-License-Identifier: MIT
# PortallGames / Unraid. Lire console/salon/README.md avant le retrait.
set -euo pipefail
export LC_ALL=C
umask 077
app=PortallGames-Plus
base=portall-games:1.0-catalogue1
next=portall-games:1.0-catalogue2
folder=/mnt/user/appdata/portall-games
fail(){ echo "$*" >&2; exit 1; }
[[ -f /etc/unraid-version && -d $folder && ! -L $folder ]] || fail 'Installation Unraid PortallGames requise.'
docker info >/dev/null
# Only retire historical instances once the standalone replacement is running.
check_plus(){
    local live
    live=$(docker container inspect -f '{{.State.Running}} {{.Config.Image}}' "$app")
    [[ $live == "true $base" || $live == "true $next" ]] ||
        fail 'PortallGames-Plus doit être démarré avec le catalogue 1 ou 2.'
}
candidates=(portall-games-{auto,batocera,debian,lakka,gpu,one})
machines=(Portall-Batocera Portall-RetroArch Portall-Debian Portall-Debian-Plus)
declare -A containers=() domains=()
old_container(){
    local name=$1 meta id label
    meta=$(docker container inspect "$name") || return 1
    case "$name" in
        portall-games-one) label=one-preview1 ;;
        portall-games-gpu) label=one-preview2 ;;
        portall-games-auto) label=auto07 ;;
        portall-games-debian) label=pg-debian-01 ;;
        portall-games-batocera|portall-games-lakka) label="" ;;
        *) return 1 ;;
    esac
    id=$(jq -er --arg n "/$name" --arg l "$label" '
      .[0] | select(.Name==$n and .State.Status=="exited" and .State.Running==false
       and .HostConfig.ReadonlyRootfs==true and .HostConfig.Privileged==false
       and (if $l=="" then any(.Config.Env[]?; startswith("PANEL=")) else
            .Config.Labels["org.portall.owner"]==$l end)) | .Id' <<<"$meta") || return 1
    [[ $id =~ ^[0-9a-f]{64}$ ]] || return 1
    if [[ -z $label ]]; then
        local image
        image=$(docker image inspect -f '{{.Id}}' portall-games:0.3.1) || return 1
        [[ $image == sha256:* && $(jq -r '.[0].Image' <<<"$meta") == "$image" ]] || return 1
    fi
    echo "$id"
}
old_vm(){
    local name=$1 file uid disks
    case "$name" in
        Portall-Batocera) file=batocera.img ;;
        Portall-RetroArch) file=lakka.img ;;
        Portall-Debian|Portall-Debian-Plus) file=debian.qcow2 ;;
        *) return 1 ;;
    esac
    uid=$(virsh domuuid "$name") || return 1
    [[ $uid =~ ^[a-fA-F0-9-]{36}$ && $(virsh domstate "$uid") == 'shut off' ]] || return 1
    disks=$(virsh domblklist "$uid" --inactive) || return 1
    awk -v file="/mnt/user/domains/$name/$file" '$2==file{ok=1} END{exit !ok}' <<<"$disks" || return 1
    echo "$uid"
}
inventory(){
    check_plus
    command -v jq >/dev/null
    local name id
    echo 'Conservés : PortallGames-Plus, tous les disques, images, volumes, partages et données.'
    for name in "${candidates[@]}"; do
        if id=$(old_container "$name"); then
            containers[$name]=$id
            echo "Retrait prévu du conteneur arrêté $name"
        else echo "Ignoré (absent, actif ou différent) $name"; fi
    done
    virsh list --all --name >/dev/null
    for name in "${machines[@]}"; do
        if id=$(old_vm "$name"); then
            domains[$name]=$id
            echo "Retrait prévu de la définition de VM éteinte $name"
        else echo "Ignorée (absente, active ou différente) $name"; fi
    done
}
retire(){
    inventory
    if (( ${#containers[@]} + ${#domains[@]} == 0 )); then echo 'Rien à retirer.'; return; fi
    local save name
    save=$(mktemp -d "$folder/retrait-XXXXXXXX")
    echo "Sauvegarde des définitions et métadonnées dans $save"
    # Back up all definitions before any mutation. Do not execute data from inspect.
    for name in "${!containers[@]}"; do
        docker container inspect "${containers[$name]}" >"$save/$name.json"
        jq -e 'length==1' "$save/$name.json" >/dev/null
    done
    for name in "${!domains[@]}"; do
        virsh dumpxml --inactive "${domains[$name]}" >"$save/$name.xml"
        grep -Fq "<uuid>${domains[$name]}</uuid>" "$save/$name.xml"
    done
    check_plus
    for name in "${!containers[@]}"; do
        [[ $(old_container "$name") == "${containers[$name]}" ]] || fail "État modifié pour $name"
        docker container rm "${containers[$name]}"
        echo "Conteneur retiré $name" | tee -a "$save/journal"
    done
    for name in "${!domains[@]}"; do
        [[ $(old_vm "$name") == "${domains[$name]}" ]] || fail "État modifié pour $name"
        virsh dumpxml --inactive "${domains[$name]}" | cmp - "$save/$name.xml"
        virsh undefine "${domains[$name]}"
        echo "VM retirée, disque conservé $name" | tee -a "$save/journal"
    done
    check_plus
}

# BEGIN INSTALL
unpack(){
base64 -d <<'PG_FILES' | tar xzf - -C "$tmp"
@ARCHIVE@
PG_FILES
}
prepare(){
    check_plus
    local mode node gid renderer
    docker image inspect "$base" >/dev/null || fail "Image locale requise $base"
    mode=$(docker container inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$app" | sed -n 's/^PG_RENDER=//p')
    [[ $mode == intel || $mode == cpu ]] || fail 'Rendu inconnu, choisir intel ou cpu dans le modèle.'
    local opts=(--rm --init --network none --read-only --memory=2g --cpus=2 --pids-limit=192
        --cap-drop=ALL --security-opt=no-new-privileges
        --tmpfs /tmp:rw,nosuid,nodev,size=256m,mode=1777
        --tmpfs /data:rw,nosuid,nodev,size=64m,mode=1777)
    if [[ $mode == intel ]]; then
        node=/dev/dri/renderD128
        [[ -c $node && $(cat /sys/class/drm/renderD128/device/vendor) == 0x8086 ]] ||
            fail 'GPU Intel renderD128 absent.'
        gid=$(stat -c %g "$node")
        opts+=(--device "$node:$node:rw" --group-add "$gid")
    fi
    if docker image inspect "$next" >/dev/null 2>&1; then
        [[ $(docker image inspect -f '{{index .Config.Labels "org.portall.owner"}}' "$next") == salon-02 ]] ||
            fail "Étiquette déjà utilisée par une autre image $next"
    fi
    tmp=$(mktemp -d "$folder/.build-salon.XXXXXXXX")
    trap 'rm -rf -- "$tmp"' EXIT
    unpack
    echo 'Construction locale sans téléchargement de cœurs'
    docker build --network=none --pull=false -t "$next" "$tmp"
    echo 'Contrôle des 20 modules et des menus sans montage de tes données'
    docker run "${opts[@]}" --entrypoint python3 "$next" -B probe.py | tee "$tmp/probe.log"
    [[ $(grep -c '^OK pad/' "$tmp/probe.log") == 20 ]] || fail 'Catalogue incomplet.'
    docker run "${opts[@]}" --entrypoint python3 "$next" -B -m unittest test_salon
    echo 'Test du jeu Comète sur deux écrans simulés'
    if ! docker run "${opts[@]}" -e PG_RENDER="$mode" "$next" --check >"$tmp/check.log" 2>&1; then
        tail -65 "$tmp/check.log"
        fail 'Échec du test. Conserver le catalogue actuel.'
    fi
    grep -E '^OK •|^Autotest|^DRM OK|\[GL\]: Vendor:' "$tmp/check.log" || true
    grep -Fq 'Autotest catalogue 2 OK' "$tmp/check.log" || fail 'Test incomplet.'
    if [[ $mode == intel ]]; then
        renderer=$(grep -F '[GL]: Vendor:' "$tmp/check.log" | tail -1)
        [[ $renderer =~ Renderer:.*[Ii]ntel && $(grep -c '^DRM OK' "$tmp/check.log") == 2 ]] ||
            fail 'Rendu Intel non confirmé.'
    fi
    echo 'Catalogue 2 prêt. PortallGames-Plus reste sur son image actuelle.'
    echo "Dans Unraid, modifier le référentiel de $app en $next et appliquer."
}
case ${1:-bilan} in
    bilan) inventory ;;
    nettoyer) retire ;;
    preparer) prepare ;;
    *) fail 'Choisir bilan, nettoyer ou preparer.' ;;
esac
