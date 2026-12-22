#!/bin/bash
# PortallGames catalogue 4. No service state changes. Builds and tests in isolation.
set -euo pipefail
fail(){ echo "$*" >&2; exit 1; }
image=portall-games:1.0-catalogue4
app=PortallGames-Plus
node=/dev/dri/renderD128
templates=/boot/config/plugins/dockerMan/templates-user
xml=$templates/my-$app.xml
base=debian:13-slim
folder=/mnt/user/appdata/portall-games
roms=/mnt/user/PortallGames/roms
data=$folder/one-data
mode=cpu
ps2=auto
vita=vulkan
group=
device=
action=${1:-aide}
case "$action" in
    ci) folder=$PWD ;;
    installer|preparer|jeux|diagnostic)
        [[ -f /etc/unraid-version && -d /mnt/user/appdata ]] || fail 'Unraid requis.'
        if [[ $action == installer ]]; then
            screen=${2:-}
            screen=${screen^^}
            [[ $screen =~ ^[0-9A-F]{8}$ && $screen != 00000000 ]] || fail 'Indiquer les 8 caractères de la PAPP.'
            [[ ! -e $xml && ! -L $xml ]] || fail 'Modèle existant. Utiliser preparer.'
            if docker container inspect "$app" >/dev/null 2>&1; then fail 'Conteneur existant. Utiliser preparer.'; fi
            [[ -d /mnt/user/PortallGames && ! -L /mnt/user/PortallGames ]] || fail 'Créer le partage privé PortallGames dans Unraid.'
            if [[ -c $node && $(cat /sys/class/drm/renderD128/device/vendor) == 0x8086 ]]; then mode=intel; fi
            mkdir -p "$folder"
        else
            mode=$(docker container inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$app" | sed -n 's/^PG_RENDER=//p')
            ps2=$(docker container inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$app" | sed -n 's/^PG_PS2=//p')
            vita=$(docker container inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$app" | sed -n 's/^PG_VITA_VIDEO=//p')
            roms=$(docker container inspect -f '{{range .Mounts}}{{if eq .Destination "/roms"}}{{.Source}}{{end}}{{end}}' "$app")
            data=$(docker container inspect -f '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Source}}{{end}}{{end}}' "$app")
            [[ -d $roms && -d $data && $roms != / && $data != / ]] || fail 'Vérifier /roms et /data dans le modèle.'
        fi
        # Use the running configuration's precise Catalogue 3 tag, including PAL1.
        if [[ $action == preparer ]]; then
            active=$(docker container inspect -f '{{.Config.Image}}' "$app")
            if [[ $active == portall-games:1.0-catalogue3 || $active == portall-games:1.0-catalogue3-pal1 ]]; then
                [[ $(docker image inspect -f '{{index .Config.Labels "org.portall.owner"}}' "$active") == community-03 ]] || fail 'Base Catalogue 3 inattendue.'
                [[ $(docker image inspect -f '{{.Id}}' "$active") == "$(docker container inspect -f '{{.Image}}' "$app")" ]] || fail 'Le tag de base a changé depuis la création du conteneur.'
                base=$active
            fi
        fi
        for tag in catalogue3-pal1 catalogue3 catalogue2 catalogue1; do
            [[ $base == debian:* ]] || break
            if docker image inspect "portall-games:1.0-$tag" >/dev/null 2>&1; then
                if [[ $tag == catalogue3* ]]; then
                    [[ $(docker image inspect -f '{{index .Config.Labels "org.portall.owner"}}' "portall-games:1.0-$tag") == community-03 ]] || continue
                fi
                base="portall-games:1.0-$tag"
                break
            fi
        done ;;
    *) echo "bash $0 preparer | installer ID_ECRAN | diagnostic | jeux [xbox xbox360 ...]"; exit 0 ;;
esac
[[ $(uname -m) == x86_64 ]] || fail 'Hôte x86-64 requis.'
[[ $mode == intel || $mode == cpu ]] || fail 'Choisir intel ou cpu.'
opts=(--rm --init --network none --shm-size=512m --read-only --memory=2g --cpus=2 --pids-limit=192
    --cap-drop=ALL --security-opt=no-new-privileges
    --tmpfs /tmp:rw,nosuid,nodev,size=256m,mode=1777
    --tmpfs /data:rw,nosuid,nodev,size=64m,mode=1777 -e PG_RENDER="$mode" -e PG_VITA_VIDEO="${vita:-vulkan}")
if [[ $mode == intel ]]; then
    [[ -c $node && $(cat /sys/class/drm/renderD128/device/vendor) == 0x8086 ]] || fail 'GPU Intel renderD128 absent.'
    group=--group-add=$(stat -c %g "$node")
    opts+=(--device "$node:$node:rw" "$group")
    device="<Config Name=\"GPU Intel\" Target=\"\" Default=\"\" Mode=\"\" Description=\"Intel DRM\" Type=\"Device\" Display=\"always\" Required=\"false\" Mask=\"false\">$node:$node:rw</Config>"
fi
if docker image inspect "$image" >/dev/null 2>&1; then
    [[ $(docker image inspect -f '{{index .Config.Labels "org.portall.owner"}}' "$image") == community-04 ]] || fail 'Tag déjà utilisé par une autre image.'
elif [[ $action == jeux || $action == diagnostic ]]; then
    fail 'Exécuter preparer avant ce test.'
fi
inventory(){
    docker run "${opts[@]}" --mount "type=bind,src=$roms,dst=/roms,readonly" \
        --mount "type=bind,src=$data,dst=/reference,readonly" \
        --entrypoint python3 "$1" -Bu diagnostic.py --inventory
}
if [[ $action == diagnostic ]]; then
    inventory "$image"
    docker run "${opts[@]}" --entrypoint python3 "$image" -Bu diagnostic.py --video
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
tmp=$(mktemp -d "$folder/.build-pg4.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
base64 -d <<'PG_FILES' | tar xzf - -C "$tmp"
@ARCHIVE@
PG_FILES
mkdir "$tmp/inputs"
get(){
    curl --proto '=https' --proto-redir '=https' -fLsS --retry 3 --connect-timeout 15 --max-time 360 \
        --max-filesize 314572800 "$1" -o "$tmp/inputs/$2"
}
echo "Base $base • rendu $mode • Vita3K, xemu et Xenia Edge"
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
        [[ $row =~ ^[0-9-]+\ ([0-9a-f]{8})\ [a-z0-9_]+\.so\.zip$ ]] || fail "Index Libretro invalide pour $1."
        crc=${BASH_REMATCH[1]}
        if [[ $seen != "$crc" ]]; then
            echo "$1 $crc"
            get "$lib/$file?crc=$crc&pg=$RANDOM" "$1.zip"
            # The buildbot ships one ELF per ZIP. On x86-64 the first local
            # header has a little-endian CRC at byte 14. This is only an
            # early stale-cache check. Python still verifies the actual member.
            seen=$(od -An -tx4 -j14 -N4 "$tmp/inputs/$1.zip" | tr -d '[:space:]')
        fi
        if [[ $seen == "$crc" || $seen == 00000000 ]]; then
            # Freeze each verified index row separately across nightly changes.
            printf '%s\n' "$row" >> "$tmp/inputs/index"
            return 0
        fi
        if [[ $attempt != 4 ]]; then
            echo "Publication Libretro en cours pour $1 • nouvelle vérification de l’index"
            sleep "$((attempt * 2))"
            refresh_index
        fi
    done
    fail "Archive et index Libretro différents pour $1. Conserver l’image actuelle et réessayer plus tard."
}
for core in vita3k xemu xenia_edge; do download_core "$core"; done
if [[ $base == portall-games:1.0-catalogue3* ]]; then
    touch "$tmp/inputs/catalogue3"
else
    get "$assets/Dolphin.zip" Dolphin.zip
    get "$assets/LRPS2.zip" LRPS2.zip
    download_core play
fi
if [[ $base == debian:* ]]; then
    get https://github.com/VirtualGL/virtualgl/releases/download/3.1.5/virtualgl_3.1.5_amd64.deb virtualgl.deb
    get "$assets/PPSSPP.zip" assets.zip
    for core in ppsspp genesis_plus_gx pcsx_rearmed mupen64plus_next azahar dolphin flycast mednafen_saturn fbneo mame pcsx2 cemu rpcs3; do
        download_core "$core"
    done
else
    touch "$tmp/inputs/virtualgl.local"
fi
# Do not move the release tag until all tests have passed.
docker build --pull=false --build-arg BASE="$base" --iidfile "$tmp/.built" "$tmp"
built=$(cat "$tmp/.built")
docker run "${opts[@]}" --entrypoint python3 "$built" -Bu probe.py
docker run "${opts[@]}" --entrypoint python3 "$built" -B -m unittest test_salon test_team test_resources test_platforms
echo 'Vérification des pilotes avec Comète, sans jeu Vita ou Xbox'
docker run "${opts[@]}" --entrypoint python3 "$built" -Bu diagnostic.py --video
echo 'Tests vidéo Play!, Dolphin et consoles rétro sans jeux utilisateur'
docker run "${opts[@]}" --entrypoint python3 "$built" -Bu games.py --fixtures
echo 'Test RetroArch sur deux écrans simulés'
if ! docker run "${opts[@]}" "$built" --check >"$tmp/check.log" 2>&1; then
    tail -65 "$tmp/check.log"
    fail 'Échec du test. Conserver le catalogue actuel.'
fi
grep -E '^OK •|^Autotest|^DRM OK|\[GL\]: Vendor:' "$tmp/check.log" || true
grep -Fq 'Autotest catalogue 4 OK' "$tmp/check.log" || fail 'Test incomplet.'
if [[ $mode == intel ]]; then
    renderer=$(grep -F '[GL]: Vendor:' "$tmp/check.log" | tail -1)
    [[ $renderer =~ Renderer:.*[Ii]ntel && $(grep -c '^DRM OK' "$tmp/check.log") -ge 2 ]] || fail 'Rendu Intel non confirmé.'
fi
docker image tag "$built" "$image"
echo "Catalogue 4 prêt • $image"
if [[ $action == ci ]]; then
    # In a repository checkout, exercise the offline upgrade against the local image too.
    patch="$(dirname "$0")/Portall-Vita-BIOS1.tar.gz"
    if [[ -f $patch ]]; then
        echo 'Test de la mise à jour hors ligne BIOS et Vita3K'
        docker build --network=none --pull=false - < "$patch"
    fi
    exit 0
fi
create_console_dirs(){
    [[ -d $roms && ! -L $roms ]] || fail 'Racine des jeux absente ou lien symbolique.'
    for dir in "$roms"/{psvita,xbox,xbox360,saturn,bios,bios/psvita,bios/xbox,bios/saturn}; do
        [[ ! -L $dir ]] || fail "Lien symbolique inattendu $dir"
        if [[ ! -e $dir ]]; then install -d -o nobody -g users -m 2775 "$dir"; fi
        [[ -d $dir ]] || fail "Dossier attendu $dir"
    done
}
if [[ $action == preparer ]]; then
    create_console_dirs
    inventory "$built"
    echo 'Vue avancée → Paramètres supplémentaires → conserver --shm-size=512m ou ajouter cette option si elle manque.'
    echo "Aucun service modifié. Unraid → Docker → $app → Modifier → Référentiel → $image → Appliquer."
    exit
fi
for dir in "$data" "$roms" "$roms/bios" "$roms/bios/ps2"; do
    [[ ! -L $dir ]] || fail "Lien symbolique inattendu $dir"
    if [[ ! -e $dir ]]; then install -d -o nobody -g users -m 2775 "$dir"; fi
done
create_console_dirs
for sys in psp psx nes snes gb gbc gba nds megadrive mastersystem gamegear n64 3ds gamecube wii wiiu dreamcast saturn fbneo neogeo mame ps2 ps3 megacd sg1000; do
    if [[ ! -e $roms/$sys && ! -L $roms/$sys ]]; then install -d -m 2775 -o nobody -g users "$roms/$sys"; fi
done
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
<Overview>PortallGames. Image locale. Un écran sur un réseau de confiance. CPU Pinning en vue avancée.</Overview>
<Category>GameServers:</Category>
<Icon>https://raw.githubusercontent.com/youkorr/PortallGames/1f9609cf25bb17dfca9e7b787123b0a83794552e/client/icon.png</Icon>
<ExtraParams>--init --shm-size=512m --read-only --cpus=2 --pids-limit 192 $group --cap-drop=ALL --security-opt=no-new-privileges --tmpfs /tmp:rw,nosuid,nodev,size=256m,mode=1777 --log-opt max-size=5m --log-opt max-file=2</ExtraParams>
<CPUset/>
<Memory>2g</Memory>
<Config Name="Jeux" Target="/roms" Default="$roms" Mode="ro" Description="Partage privé en lecture seule" Type="Path" Display="always" Required="true" Mask="false">$roms</Config>
<Config Name="Sauvegardes et BIOS" Target="/data" Default="$data" Mode="rw" Description="Écriture requise pour UID 99 GID 100" Type="Path" Display="always" Required="true" Mask="false">$data</Config>
<Config Name="ID écran" Target="PG_SCREEN" Default="" Mode="" Description="ID de la PAPP" Type="Variable" Display="always" Required="true" Mask="false">$screen</Config>
<Config Name="Rendu" Target="PG_RENDER" Default="intel|cpu" Mode="" Description="Intel EGL ou logiciel" Type="Variable" Display="always" Required="true" Mask="false">$mode</Config>
$device
<Config Name="PS2" Target="PG_PS2" Default="auto|pcsx2|play" Mode="" Description="Auto sélectionne Play! en absence de BIOS pour les formats compatibles" Type="Variable" Display="always" Required="true" Mask="false">auto</Config>
<Config Name="PS Vita" Target="PG_VITA_VIDEO" Default="vulkan|glcore" Mode="" Description="Pilote Vita3K. Xbox 360 utilise Vulkan." Type="Variable" Display="always" Required="false" Mask="false">vulkan</Config>
<Config Name="Cadence cible" Target="PG_FPS" Default="60|45|30|0" Mode="" Description="0 pour cadence libre" Type="Variable" Display="always" Required="true" Mask="false">60</Config>
<Config Name="Langue initiale" Target="PG_LANG" Default="en|fr|es|de|it|pt|nl|pl|tr|ja" Mode="" Description="La langue choisie dans le menu a priorité" Type="Variable" Display="always" Required="true" Mask="false">en</Config>
</Container>
XML
echo "Modèle prêt. Docker → Ajouter un conteneur → $app."
