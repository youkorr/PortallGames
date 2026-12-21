#!/bin/bash
# PortallRetro • édition publique de PortallGames. Aucun jeu, BIOS, firmware, clé ni licence de jeu inclus.
# Construit et teste une image isolée sur Unraid ou toute machine Linux x86-64 avec Docker (Proxmox, Debian, Ubuntu…).
# Ne modifie ni ne supprime aucun autre conteneur, image ou VM.
set -euo pipefail
fail(){ echo "$*" >&2; exit 1; }
image=portallretro:1.0
owner=portallretro-1
app=PortallRetro
node=/dev/dri/renderD128
templates=/boot/config/plugins/dockerMan/templates-user
xml=$templates/my-$app.xml
if [[ -f /etc/unraid-version && -d /mnt/user/appdata ]]; then
    platform=unraid
    share=/mnt/user/PortallRetro
    folder=/mnt/user/appdata/portallretro
    roms=$share/roms
else
    # Any other Docker host. PORTALLRETRO_DIR chooses another folder.
    platform=docker
    folder=${PORTALLRETRO_DIR:-/opt/portallretro}
    roms=$folder/roms
fi
[[ $folder == /* && $folder != / ]] || { echo 'PORTALLRETRO_DIR doit être un chemin absolu.' >&2; exit 1; }
data=$folder/data
compose=$folder/docker-compose.yml
mode=cpu
ps2=auto
group=
device=
systems='psp psx nes snes gb gbc gba nds megadrive megacd mastersystem gamegear sg1000 n64 3ds gamecube wii wiiu dreamcast saturn neogeo mame ps2 ps3 atari2600 atari7800 lynx atarist amiga'
cores='play ppsspp clownmdemu gearsystem pcsx_rearmed mupen64plus_next azahar dolphin flycast mednafen_saturn yabause mame pcsx2 cemu rpcs3 stella prosystem handy hatari puae'
action=${1:-aide}
notice(){
    echo 'PortallRetro ne fournit aucun jeu, BIOS, logiciel système, clé ni licence de jeu.'
    echo 'Chaque joueur fournit ses propres fichiers, obtenus légalement. Voir MENTIONS-LEGALES.md.'
}
case "$action" in
    ci) folder=$PWD ;;
    installer|preparer|jeux|diagnostic)
        [[ $(id -u) == 0 ]] || fail 'Exécuter en root (sudo bash PortallRetro.sh …).'
        command -v docker >/dev/null || fail 'Docker est requis : installer Docker Engine puis relancer.'
        docker info >/dev/null 2>&1 || fail 'Docker ne répond pas : démarrer le service Docker.'
        for tool in curl base64 tar od awk; do command -v "$tool" >/dev/null || fail "Outil manquant : $tool"; done
        if [[ $action == installer ]]; then
            screen=${2:-}
            screen=${screen^^}
            screen=${screen//[[:space:]]/}
            if [[ -n $screen ]]; then
                [[ $screen =~ ^[0-9A-F]{8}$ && $screen != 00000000 ]] || fail 'ID invalide : 8 caractères 0-9 et A-F, comme affiché par l’app.'
            fi
            if docker container inspect "$app" >/dev/null 2>&1; then fail 'Conteneur PortallRetro existant. Utiliser preparer.'; fi
            if [[ $platform == unraid ]]; then
                [[ ! -e $xml && ! -L $xml ]] || fail 'Modèle PortallRetro existant. Utiliser preparer.'
                [[ -d $share && ! -L $share ]] || fail 'Créer d’abord le partage privé PortallRetro dans Unraid.'
            else
                [[ ! -e $compose && ! -L $compose ]] || fail "$compose existe déjà. Utiliser preparer."
                [[ ! -e $folder/.env && ! -L $folder/.env ]] || fail "$folder/.env existe déjà. Utiliser preparer."
                [[ ! -L $folder ]] || fail "Lien symbolique inattendu $folder"
            fi
            if [[ -c $node && $(cat /sys/class/drm/renderD128/device/vendor 2>/dev/null) == 0x8086 ]]; then mode=intel; fi
            mkdir -p "$folder"
        else
            docker container inspect "$app" >/dev/null 2>&1 || fail 'Conteneur PortallRetro absent. Utiliser installer.'
            env=$(docker container inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$app")
            mode=$(sed -n 's/^PG_RENDER=//p' <<<"$env")
            ps2=$(sed -n 's/^PG_PS2=//p' <<<"$env")
            roms=$(docker container inspect -f '{{range .Mounts}}{{if eq .Destination "/roms"}}{{.Source}}{{end}}{{end}}' "$app")
            data=$(docker container inspect -f '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Source}}{{end}}{{end}}' "$app")
            [[ -d $roms && -d $data && $roms != / && $data != / ]] || fail 'Vérifier /roms et /data dans le modèle.'
        fi ;;
    *) echo "bash $0 installer | preparer | diagnostic | jeux [console ...]"; notice; exit 0 ;;
esac
notice
[[ $(uname -m) == x86_64 ]] || fail 'Hôte x86-64 requis.'
[[ $mode == intel || $mode == cpu ]] || fail 'Choisir intel ou cpu.'
opts=(--rm --init --network none --shm-size=512m --read-only --memory=2g --cpus=2 --pids-limit=192
    --cap-drop=ALL --security-opt=no-new-privileges
    --tmpfs /tmp:rw,nosuid,nodev,size=256m,mode=1777
    --tmpfs /data:rw,nosuid,nodev,size=64m,mode=1777 -e PG_RENDER="$mode")
if [[ $mode == intel ]]; then
    [[ -c $node && $(cat /sys/class/drm/renderD128/device/vendor 2>/dev/null) == 0x8086 ]] || fail 'GPU Intel renderD128 absent.'
    group=--group-add=$(stat -c %g "$node")
    opts+=(--device "$node:$node:rw" "$group")
    device="<Config Name=\"GPU Intel\" Target=\"\" Default=\"\" Mode=\"\" Description=\"Chemin hôte:chemin interne. Conserver renderD128 côté conteneur. Vérifier le groupe dans Extra Parameters si le GPU change.\" Type=\"Device\" Display=\"always\" Required=\"false\" Mask=\"false\">$node:$node:rw</Config>"
fi
if docker image inspect "$image" >/dev/null 2>&1; then
    [[ $(docker image inspect -f '{{index .Config.Labels "org.portall.owner"}}' "$image") == "$owner" ]] || fail 'Tag déjà utilisé par une autre image.'
elif [[ $action == jeux || $action == diagnostic ]]; then
    fail 'Exécuter installer ou preparer avant ce test.'
fi
if [[ $action == diagnostic ]]; then
    docker run "${opts[@]}" --mount "type=bind,src=$roms,dst=/roms,readonly" \
        --mount "type=bind,src=$data,dst=/reference,readonly" \
        --entrypoint python3 "$image" -Bu diagnostic.py --inventory
    docker run "${opts[@]}" --entrypoint python3 "$image" -Bu probe.py
    exit
fi
if [[ $action == jeux ]]; then
    shift
    echo 'Essai isolé, sans réseau. Les jeux et les données sont montés en lecture seule.'
    docker run "${opts[@]}" --mount "type=bind,src=$roms,dst=/roms,readonly" \
        --mount "type=bind,src=$data,dst=/reference,readonly" \
        -e PG_PS2="${ps2:-auto}" --entrypoint python3 "$image" -Bu games.py "$@"
    exit
fi
tmp=$(mktemp -d "$folder/.build-retro.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
base64 -d <<'PG_FILES' | tar xzf - -C "$tmp"
@ARCHIVE@
PG_FILES
mkdir "$tmp/inputs"
get(){
    curl --proto '=https' --proto-redir '=https' -fLsS --retry 3 --connect-timeout 15 --max-time 360 \
        --max-filesize 314572800 "$1" -o "$tmp/inputs/$2"
}
echo "Construction de $image à partir de Debian • rendu $mode"
assets=https://buildbot.libretro.com/assets/system
lib=https://buildbot.libretro.com/nightly/linux/x86_64/latest
refresh_index(){
    get "$lib/.index-extended?pg=$(date +%s)-$RANDOM" latest
}
refresh_index
download_core(){
    local file=${1}_libretro.so.zip row crc seen= attempt
    for attempt in 1 2 3 4; do
        row=$(awk -v file="$file" '$3==file {print $1,$2,$3}' "$tmp/inputs/latest")
        [[ -n $row ]] || fail "Le cœur $1 n’est pas publié pour Linux x86-64 par Libretro. Aucune image créée."
        [[ $row =~ ^[0-9-]+\ ([0-9a-f]{8})\ [a-z0-9_]+\.so\.zip$ ]] || fail "Index Libretro invalide pour $1."
        crc=${BASH_REMATCH[1]}
        if [[ $seen != "$crc" ]]; then
            echo "$1 $crc"
            get "$lib/$file?crc=$crc&pg=$RANDOM" "$1.zip"
            # Early stale-cache check only. Python verifies the member itself.
            seen=$(od -An -tx4 -j14 -N4 "$tmp/inputs/$1.zip" | tr -d '[:space:]')
        fi
        if [[ $seen == "$crc" || $seen == 00000000 ]]; then
            printf '%s\n' "$row" >> "$tmp/inputs/index"
            return 0
        fi
        if [[ $attempt != 4 ]]; then
            echo "Publication Libretro en cours pour $1 • nouvelle vérification de l’index"
            sleep "$((attempt * 2))"
            refresh_index
        fi
    done
    fail "Archive et index Libretro différents pour $1. Réessayer plus tard."
}
get "$assets/Dolphin.zip" Dolphin.zip
get "$assets/LRPS2.zip" LRPS2.zip
get "$assets/PPSSPP.zip" assets.zip
get https://github.com/VirtualGL/virtualgl/releases/download/3.1.5/virtualgl_3.1.5_amd64.deb virtualgl.deb
# EmuTOS (GPL-2.0), free TOS replacement for the Atari ST. install.py checks its SHA-256.
get https://downloads.sourceforge.net/project/emutos/emutos/1.4/emutos-192k-1.4.zip emutos.zip
# IBM Plex Sans (OFL-1.1), the menu font, from IBM's npm package. install.py checks its SHA-256.
get https://registry.npmjs.org/@ibm/plex-sans/-/plex-sans-2.0.0.tgz plex-sans.tgz
for core in $cores; do download_core "$core"; done
# The release tag moves only after every test has passed.
docker build --pull=false --iidfile "$tmp/.built" "$tmp"
built=$(cat "$tmp/.built")
docker run "${opts[@]}" --entrypoint python3 "$built" -Bu probe.py
docker run "${opts[@]}" --entrypoint python3 "$built" -B -m unittest test_edition test_extras test_menu test_window test_salon test_team test_resources
echo 'Tests vidéo Play!, Dolphin et consoles rétro avec des programmes originaux, sans jeux utilisateur'
docker run "${opts[@]}" --entrypoint python3 "$built" -Bu games.py --fixtures
echo 'Test RetroArch sur deux écrans simulés'
if ! docker run "${opts[@]}" "$built" --check >"$tmp/check.log" 2>&1; then
    tail -65 "$tmp/check.log"
    fail 'Échec du test. Aucune image publiée.'
fi
grep -E '^OK •|^Autotest|^DRM OK|\[GL\]: Vendor:' "$tmp/check.log" || true
grep -Fq 'Autotest catalogue 4 OK' "$tmp/check.log" || fail 'Test incomplet.'
if [[ $mode == intel ]]; then
    renderer=$(grep -F '[GL]: Vendor:' "$tmp/check.log" | tail -1)
    [[ $renderer =~ Renderer:.*[Ii]ntel && $(grep -c '^DRM OK' "$tmp/check.log") == 2 ]] || fail 'Rendu Intel non confirmé.'
fi
docker image tag "$built" "$image"
echo "PortallRetro prêt • $image"
[[ $action == ci ]] && exit 0
# The image runs as UID 99 GID 100 (nobody:users on Unraid), numeric everywhere else.
for dir in "$data" "$roms" "$roms/bios"; do
    [[ ! -L $dir ]] || fail "Lien symbolique inattendu $dir"
    if [[ ! -e $dir ]]; then install -d -o 99 -g 100 -m 2775 "$dir"; fi
done
# Missing console folders only. Existing folders and files are left as they are.
for sys in $systems; do
    if [[ ! -e $roms/$sys && ! -L $roms/$sys ]]; then install -d -m 2775 -o 99 -g 100 "$roms/$sys"; fi
done
# Optional personal BIOS of the Atari and Amiga systems (see LICENCES.md).
for sys in atari7800 lynx atarist amiga; do
    if [[ ! -e $roms/bios/$sys && ! -L $roms/bios/$sys ]]; then install -d -m 2775 -o 99 -g 100 "$roms/bios/$sys"; fi
done
if [[ $action == preparer ]]; then
    if [[ $platform == unraid ]]; then
        echo "Aucun service modifié. Unraid → Docker → $app → Modifier → Appliquer pour utiliser la nouvelle image."
    else
        echo "Aucun service modifié. Pour utiliser la nouvelle image : cd $folder && docker compose up -d --force-recreate"
    fi
    exit
fi
warn_plus(){
    if docker container inspect PortallGames-Plus >/dev/null 2>&1 &&
       [[ $(docker container inspect -f '{{.State.Running}}' PortallGames-Plus) == true ]]; then
        echo 'PortallGames-Plus est démarré. Les deux serveurs utilisent les mêmes ports : arrêter l’un avant de démarrer l’autre.'
    fi
}
if [[ $platform == docker ]]; then
    devices=
    if [[ $mode == intel ]]; then
        devices="    devices: [\"$node:$node:rw\"]
    group_add: [\"$(stat -c %g "$node")\"]"
    fi
    set -C
    cat > "$compose" <<YAML
# PortallRetro • aucun jeu, BIOS, clé ni licence de jeu inclus.
# Chaque joueur fournit ses propres fichiers, obtenus légalement. Voir MENTIONS-LEGALES.md.
# Réseau local de confiance uniquement : ne jamais rediriger ces ports vers Internet.
services:
  portallretro:
    image: $image
    container_name: $app
    network_mode: host
    restart: unless-stopped
    init: true
    read_only: true
    shm_size: 512m
    mem_limit: 2g
    cpus: 2
    pids_limit: 192
    oom_score_adj: 1000
    cap_drop: [ALL]
    security_opt: [no-new-privileges]
    tmpfs:
      - /tmp:rw,nosuid,nodev,size=256m,mode=1777
$devices
    volumes:
      - $roms:/roms:ro
      - $data:/data:rw
    environment:
      PG_SCREEN: "\${PG_SCREEN:?Indiquer l’ID écran dans .env}"
      PG_RENDER: "$mode"
      PG_PS2: auto
      PG_FPS: "60"
      PG_LANG: en
    logging:
      driver: json-file
      options: {max-size: 5m, max-file: "2"}
YAML
    # The private screen ID lives in .env, next to the compose file.
    [[ ! -e $folder/.env && ! -L $folder/.env ]] || fail "$folder/.env existe déjà."
    printf '# ID affiché par l’app PortallRetro sur le P4 (8 caractères)\nPG_SCREEN=%s\n' "$screen" > "$folder/.env"
    set +C
    chmod 600 "$folder/.env"
    echo "Fichier prêt : $compose"
    if [[ -z $screen ]]; then
        echo "Écrire l’ID affiché par l’app après PG_SCREEN= dans $folder/.env (par exemple : nano $folder/.env)."
    fi
    echo "Démarrer : cd $folder && docker compose up -d"
    echo "Changer d’ID plus tard : modifier $folder/.env puis relancer cette commande."
    echo "Copier ses propres jeux dans $roms/<console>, par exemple $roms/snes."
    warn_plus
    exit 0
fi
mkdir -p "$templates"
set -C
cat > "$xml" <<XML
<?xml version="1.0" encoding="utf-8"?>
<Container version="2">
<Name>$app</Name>
<Repository>$image</Repository>
<Registry/>
<Network>host</Network>
<Shell>sh</Shell>
<Privileged>false</Privileged>
<Support>https://github.com/youkorr/PortallGames</Support>
<Project>https://github.com/youkorr/PortallGames</Project>
<Overview>PortallRetro, édition publique de PortallGames. Image locale. Un écran sur un réseau de confiance. Aucun jeu, BIOS, clé ni licence de jeu inclus : chaque joueur fournit ses propres fichiers obtenus légalement.</Overview>
<Category>GameServers:</Category>
<Icon>https://raw.githubusercontent.com/youkorr/PortallGames/9e90b3aa0053e251f4a1945e1366853595e802f5/console/portallretro/icon.png</Icon>
<ExtraParams>--init --shm-size=512m --read-only --cpus=2 --pids-limit 192 $group --cap-drop=ALL --security-opt=no-new-privileges --oom-score-adj=1000 --tmpfs /tmp:rw,nosuid,nodev,size=256m,mode=1777 --log-opt max-size=5m --log-opt max-file=2</ExtraParams>
<CPUset/>
<Memory>2g</Memory>
<Config Name="Jeux" Target="/roms" Default="$roms" Mode="ro" Description="Partage privé en lecture seule pour le conteneur. Uniquement vos propres jeux, obtenus légalement" Type="Path" Display="always" Required="true" Mask="false">$roms</Config>
<Config Name="Sauvegardes et BIOS" Target="/data" Default="$data" Mode="rw" Description="Écriture requise pour UID 99 et GID 100. BIOS personnels obtenus légalement" Type="Path" Display="always" Required="true" Mask="false">$data</Config>
<Config Name="ID écran" Target="PG_SCREEN" Default="" Mode="" Description="8 caractères affichés par la PAPP" Type="Variable" Display="always" Required="true" Mask="false">$screen</Config>
<Config Name="Rendu" Target="PG_RENDER" Default="intel|cpu" Mode="" Description="Intel EGL ou rendu logiciel" Type="Variable" Display="always" Required="true" Mask="false">$mode</Config>
$device
<Config Name="PS2" Target="PG_PS2" Default="auto|pcsx2|play" Mode="" Description="Auto choisit Play! sans BIOS personnel" Type="Variable" Display="always" Required="true" Mask="false">auto</Config>
<Config Name="Cadence cible" Target="PG_FPS" Default="60|45|30|0" Mode="" Description="0 pour cadence libre" Type="Variable" Display="always" Required="true" Mask="false">60</Config>
<Config Name="Langue initiale" Target="PG_LANG" Default="en|fr|es|de|it|pt|nl|pl|tr|ja" Mode="" Description="La langue choisie dans le menu a priorité" Type="Variable" Display="always" Required="true" Mask="false">en</Config>
</Container>
XML
echo "Modèle prêt. Docker → Ajouter un conteneur → $app."
if [[ -z $screen ]]; then
    echo "Dans le formulaire, saisir dans « ID écran » les 8 caractères affichés par l’app PortallRetro, puis Appliquer."
fi
warn_plus
