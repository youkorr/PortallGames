#!/bin/bash
# PortallGames catalogue 3. No service state changes. Builds and tests in isolation.
set -euo pipefail
fail(){ echo "$*" >&2; exit 1; }
image=portall-games:1.0-catalogue3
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
group=
device=
action=${1:-aide}
case "$action" in
    ci) folder=$PWD ;;
    installer|preparer|jeux)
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
            roms=$(docker container inspect -f '{{range .Mounts}}{{if eq .Destination "/roms"}}{{.Source}}{{end}}{{end}}' "$app")
            data=$(docker container inspect -f '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Source}}{{end}}{{end}}' "$app")
            [[ -d $roms && -d $data && $roms != / && $data != / ]] || fail 'Vérifier /roms et /data dans le modèle.'
        fi
        for tag in catalogue2 catalogue1; do
            if docker image inspect "portall-games:1.0-$tag" >/dev/null 2>&1; then
                base="portall-games:1.0-$tag"
                break
            fi
        done ;;
    *) echo "bash $0 preparer | installer ID_ECRAN | jeux [ps2 wii ...]"; exit 0 ;;
esac
[[ $(uname -m) == x86_64 ]] || fail 'Hôte x86-64 requis.'
[[ $mode == intel || $mode == cpu ]] || fail 'Choisir intel ou cpu.'
opts=(--rm --init --network none --shm-size=512m --read-only --memory=2g --cpus=2 --pids-limit=192
    --cap-drop=ALL --security-opt=no-new-privileges
    --tmpfs /tmp:rw,nosuid,nodev,size=256m,mode=1777
    --tmpfs /data:rw,nosuid,nodev,size=64m,mode=1777 -e PG_RENDER="$mode")
if [[ $mode == intel ]]; then
    [[ -c $node && $(cat /sys/class/drm/renderD128/device/vendor) == 0x8086 ]] || fail 'GPU Intel renderD128 absent.'
    group=--group-add=$(stat -c %g "$node")
    opts+=(--device "$node:$node:rw" "$group")
    device="<Config Name=\"GPU Intel\" Target=\"\" Default=\"\" Mode=\"\" Description=\"Intel DRM\" Type=\"Device\" Display=\"always\" Required=\"false\" Mask=\"false\">$node:$node:rw</Config>"
fi
if docker image inspect "$image" >/dev/null 2>&1; then
    [[ $(docker image inspect -f '{{index .Config.Labels "org.portall.owner"}}' "$image") == community-03 ]] || fail 'Tag déjà utilisé par une autre image.'
elif [[ $action == jeux ]]; then
    fail 'Exécuter preparer avant ce test.'
fi
if [[ $action == jeux ]]; then
    shift
    echo 'Essai isolé, sans réseau. Les jeux et les données sont montés en lecture seule.'
    docker run "${opts[@]}" --mount "type=bind,src=$roms,dst=/roms,readonly" \
        --mount "type=bind,src=$data,dst=/reference,readonly" \
        -e PG_PS2="${ps2:-auto}" --entrypoint python3 "$image" -Bu games.py "$@"
    exit
fi
tmp=$(mktemp -d "$folder/.build-pg3.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
base64 -d <<'PG_FILES' | tar xzf - -C "$tmp"
@ARCHIVE@
PG_FILES
mkdir "$tmp/inputs"
get(){
    curl --proto '=https' --proto-redir '=https' -fLsS --retry 3 --connect-timeout 15 --max-time 360 \
        --max-filesize 314572800 "$1" -o "$tmp/inputs/$2"
}
echo "Base $base • rendu $mode • téléchargement des ressources Dolphin et PS2"
assets=https://buildbot.libretro.com/assets/system
get "$assets/Dolphin.zip" Dolphin.zip
get "$assets/LRPS2.zip" LRPS2.zip
lib=https://buildbot.libretro.com/nightly/linux/x86_64/latest
get "$lib/.index-extended?pg=$(date +%s)" index
download_core(){
    local file=${1}_libretro.so.zip crc
    crc=$(awk -v file="$file" '$3==file {print $2}' "$tmp/inputs/index")
    [[ $crc =~ ^[0-9a-f]{8}$ ]] || fail "Index Libretro invalide pour $1."
    echo "$1 $crc"
    get "$lib/$file?crc=$crc" "$1.zip"
}
download_core play
if [[ $base == debian:* ]]; then
    get https://github.com/VirtualGL/virtualgl/releases/download/3.1.5/virtualgl_3.1.5_amd64.deb virtualgl.deb
    get "$assets/PPSSPP.zip" assets.zip
    for core in ppsspp genesis_plus_gx pcsx_rearmed mupen64plus_next azahar dolphin flycast mednafen_saturn fbneo mame pcsx2 cemu xemu rpcs3 xenia_edge; do
        download_core "$core"
    done
else
    touch "$tmp/inputs/virtualgl.local"
fi
# Do not move the release tag until all tests have passed.
docker build --pull=false --build-arg BASE="$base" --iidfile "$tmp/.built" "$tmp"
built=$(cat "$tmp/.built")
docker run "${opts[@]}" --entrypoint python3 "$built" -Bu probe.py
docker run "${opts[@]}" --entrypoint python3 "$built" -B -m unittest test_salon test_team test_resources
echo 'Tests vidéo Play!, Dolphin et consoles rétro sans jeux utilisateur'
docker run "${opts[@]}" --entrypoint python3 "$built" -Bu games.py --fixtures
echo 'Test RetroArch sur deux écrans simulés'
if ! docker run "${opts[@]}" "$built" --check >"$tmp/check.log" 2>&1; then
    tail -65 "$tmp/check.log"
    fail 'Échec du test. Conserver le catalogue actuel.'
fi
grep -E '^OK •|^Autotest|^DRM OK|\[GL\]: Vendor:' "$tmp/check.log" || true
grep -Fq 'Autotest catalogue 3 OK' "$tmp/check.log" || fail 'Test incomplet.'
if [[ $mode == intel ]]; then
    renderer=$(grep -F '[GL]: Vendor:' "$tmp/check.log" | tail -1)
    [[ $renderer =~ Renderer:.*[Ii]ntel && $(grep -c '^DRM OK' "$tmp/check.log") == 2 ]] || fail 'Rendu Intel non confirmé.'
fi
docker image tag "$built" "$image"
echo "Catalogue 3 prêt • $image"
if [[ $action == ci ]]; then exit; fi
if [[ $action == preparer ]]; then
    echo 'Important • Vue avancée → Paramètres supplémentaires → ajouter --shm-size=512m (remplacer une éventuelle option --shm-size existante).'
    echo "Aucun service modifié. Unraid → Docker → $app → Modifier → Référentiel → $image → Appliquer."
    exit
fi
for dir in "$data" "$roms" "$roms/bios" "$roms/bios/ps2"; do
    [[ ! -L $dir ]] || fail "Lien symbolique inattendu $dir"
    if [[ ! -e $dir ]]; then install -d -o nobody -g users -m 2775 "$dir"; fi
done
for sys in psp psx nes snes gb gbc gba nds megadrive mastersystem gamegear n64 3ds gamecube wii wiiu dreamcast saturn fbneo neogeo mame ps2 ps3 xbox xbox360 megacd sg1000; do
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
<Config Name="Cadence cible" Target="PG_FPS" Default="60|45|30|0" Mode="" Description="0 pour cadence libre" Type="Variable" Display="always" Required="true" Mask="false">60</Config>
<Config Name="Langue initiale" Target="PG_LANG" Default="en|fr|es|de|it|pt|nl|pl|tr|ja" Mode="" Description="La langue choisie dans le menu a priorité" Type="Variable" Display="always" Required="true" Mask="false">en</Config>
</Container>
XML
echo "Modèle prêt. Docker → Ajouter un conteneur → $app."
