#!/bin/bash
# PortallRetro • édition publique de PortallGames. Aucun jeu, BIOS, firmware, clé ni licence de jeu inclus.
# Construit et teste une image isolée sur Unraid ou toute machine Linux x86-64 avec Docker (Proxmox, Debian, Ubuntu…).
# Ne modifie ni ne supprime aucun autre conteneur, image ou VM.
# Guide : https://github.com/youkorr/PortallGames/tree/claude/eloquent-wright-8rxrli/console/portallretro
set -euo pipefail
# Messages: French, then English.
say(){ printf '%s\n' "$@"; }
fail(){ say "$@" >&2; exit 1; }
image=portallretro:1.1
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
[[ $folder == /* && $folder != / ]] || fail 'PORTALLRETRO_DIR doit être un chemin absolu.' 'PORTALLRETRO_DIR must be an absolute path.'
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
    echo 'PortallRetro includes no game, BIOS, system software, key or game licence. Use your own, legally obtained files.'
}
case "$action" in
    ci) folder=$PWD ;;
    installer|preparer|jeux|diagnostic)
        [[ $(id -u) == 0 ]] || fail 'Exécuter en root (sudo bash PortallRetro.sh …).' 'Run as root (sudo bash PortallRetro.sh …).'
        command -v docker >/dev/null || fail 'Docker est requis : installer Docker Engine puis relancer.' 'Docker is required: install Docker Engine, then run this again.'
        docker info >/dev/null 2>&1 || fail 'Docker ne répond pas : démarrer le service Docker.' 'Docker does not answer: start the Docker service.'
        [[ $(docker info -f '{{.OSType}} {{.OperatingSystem}}') != *'Docker Desktop'* ]] ||
            fail 'Docker Desktop n’est pas pris en charge : utiliser Docker Engine sous Linux.' 'Docker Desktop is not supported: use Docker Engine on Linux.'
        if [[ $platform == docker ]]; then
            docker compose version >/dev/null 2>&1 ||
                fail 'L’extension Docker compose manque (paquet docker-compose-plugin).' 'The Docker compose plugin is missing (package docker-compose-plugin).'
        fi
        for tool in curl base64 tar od awk; do command -v "$tool" >/dev/null || fail "Outil manquant : $tool" "Missing tool: $tool"; done
        if [[ $action == installer ]]; then
            screen=${2:-}
            screen=${screen^^}
            screen=${screen//[[:space:]]/}
            if [[ -n $screen ]]; then
                [[ $screen =~ ^[0-9A-F]{8}$ && $screen != 00000000 ]] || fail 'ID invalide : 8 caractères 0-9 et A-F, comme affiché par l’app.' 'Invalid ID: 8 characters 0-9 and A-F, as the app shows it.'
            fi
            if docker container inspect "$app" >/dev/null 2>&1; then fail 'Conteneur PortallRetro existant. Utiliser preparer.' 'The PortallRetro container exists already. Use preparer to update.'; fi
            if [[ $platform == unraid ]]; then
                [[ ! -e $xml && ! -L $xml ]] || fail "Modèle PortallRetro existant : l’ajouter dans Docker, ou écarter $xml." "A PortallRetro template exists already: add it in Docker, or move $xml away."
                [[ -d $share && ! -L $share ]] || fail 'Créer d’abord le partage privé PortallRetro dans Unraid.' 'First create the private share PortallRetro in Unraid.'
            else
                [[ ! -e $compose && ! -L $compose ]] || fail "$compose existe déjà : cd $folder && docker compose up -d, puis preparer pour mettre à jour." "$compose exists already: cd $folder && docker compose up -d, then preparer to update."
                [[ ! -e $folder/.env && ! -L $folder/.env ]] || fail "$folder/.env existe déjà." "$folder/.env exists already."
                [[ ! -L $folder ]] || fail "Lien symbolique inattendu $folder"
            fi
            if [[ -c $node && $(cat /sys/class/drm/renderD128/device/vendor 2>/dev/null) == 0x8086 ]]; then mode=intel; fi
            mkdir -p "$folder"
        else
            docker container inspect "$app" >/dev/null 2>&1 || fail 'Conteneur PortallRetro absent. Utiliser installer.' 'No PortallRetro container. Use installer.'
            env=$(docker container inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$app")
            previous=$(docker container inspect -f '{{.Config.Image}}' "$app")
            mode=$(sed -n 's/^PG_RENDER=//p' <<<"$env")
            ps2=$(sed -n 's/^PG_PS2=//p' <<<"$env")
            roms=$(docker container inspect -f '{{range .Mounts}}{{if eq .Destination "/roms"}}{{.Source}}{{end}}{{end}}' "$app")
            data=$(docker container inspect -f '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Source}}{{end}}{{end}}' "$app")
            [[ -d $roms && -d $data && $roms != / && $data != / ]] || fail 'Vérifier /roms et /data dans le modèle.'
        fi ;;
    *) echo "bash $0 installer | preparer | diagnostic | jeux [console ...]"
       echo '  installer = install   preparer = update   jeux = try one game per console, without the screen'
       notice; exit 0 ;;
esac
notice
[[ $(uname -m) == x86_64 ]] || fail 'Hôte x86-64 requis.' 'An x86-64 host is required.'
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
# A full Docker disk stops the build half-way: say so first.
store=$(docker info -f '{{.DockerRootDir}}')
free=$(df -Pk "$store" 2>/dev/null | awk 'NR==2 {print int($4/1048576)}')
if [[ -n $free ]] && ((free < 8)); then
    say "Attention : $free Gio libres pour Docker ($store). Prévoir 8 Gio pour la construction." \
        "Warning: $free GiB free for Docker ($store). Allow 8 GiB for the build."
fi
tmp=$(mktemp -d "$folder/.build-retro.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
base64 -d <<'PG_FILES' | tar xzf - -C "$tmp"
H4sIAAAAAAAC/+y9W4zkWHYg1t2zkgaxK+zIWAvjtbG+E60ekpmMCDLemV1RM1mZWdU5nVWVzqzu
6ZnsVAyDZESyK4KMIRmZkV1dwnysDGuBEQQYsLULCBAG8EolYID9EAzYwAIrlP0hfc2n/WVhPgz5
w4J/FgbWBuRzzr0kLxmMrGpJ0yNDwe7K4OM+zz33vO655+4HMzd2674bvfEzuwy4uu02/cJV+O0a
RjN9J973ut3uG8x44wu4FlFshVDlG38/r0eHZ//0zTez5+X/8qO/+ld/8dtvsN9+k/32V76pv8XY
3T+B/1+wH/4i++1fZC/e+P1/8MNfYn/xk//wX/3k/37xDf7y3x78Cb77c/aTf//ir370xu+98RZ8
/9Eb/9b5E7z986/+5N//6I1/UalUvK/83lffevEPfu8/eevFG7/3T9/CV5WvPv/qW7/3n771F3D9
+X/2k//1xTu/+QZW98YPv8RevPXDf/JNuPsFBv+/+Cc/fJO9ePOHv4pvfvWbP/rFH//qN//sJ/8B
/mpv/l//6MdfeutPf/F3fuH/+NIPv/SW9Op//ze/4NGrL731Ve/LP/ylt/7yy/j/j7/81p/+T7/z
uz/+h2/1/0/88ot/+h//m6/95S+/9eNffutP//Hv/OcvfuGHv/zWX/7KWz/+FXz8Cjz+ylvHb/8J
vYbbF//sh19+6797o1Lpu2946m++of1vX/X+0Q//4VvH//zfAbi+8v98703d+NXCv//oTRV+DR3+
GcafvfnG8s/e/OYP/tlbb372lV9465/Dv0+/8qU3/Tc21+baXJtrc22uzbW5Ntfm2lyba3Ntrs21
uTbX5tpcm2tzba7Ntbk21+baXJtrc22uzbW5Ntfm2lyba3Ntrs21uTbX5tpcm2tzba7Ntbk21+ba
XJtrc22uzbW5Ntfm2lyba3Ntrjfe+Hf0X+F680u/9I+/8Vf/75fx7he/+qUvf/XOb/zVX/3Gna++
8eWvMEow5o/p7xtvfDlXwPzk5GQuPbPvMSY/z78y/2bh+SvyM+T+ylfk79/Mf4fnk3z+r+TTnxS+
n+Tzb67Ntbk21+baXJtrc22uzbW5Ntfm2lyba3Ntrs21uTbX5tpcm2tzba7Ntbk21+baXJtrc/3/
/DoI7KduOPam7s+ujtvP/zA6ZqdbPP+j196c//GFXG+zkyCMren01I3DgM0Xo6lnM9fxYi/w62xv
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
OV42/2bT2KMZHks3Pz+2IjEr6ObRzuW6Yz8zVWVNnXfcmDq2LPfqbu3JN+ySPw2YSGnet/TOraem
+2Oa56XUmo455jZ++q8R0W8mLJvfMJZTouxbn8eZxg01syo+scKL3agSkdHvpset+ZvLipMvXC8c
VnGks3Kj+XeDJ3eiz8Q4j1kxw/11mGWlA+ujTTr3eOyhFeS584w/9r/84LPB+a9Gt76d73BYuSBN
UXVm0PLS1Ruua0dGP+EE+Vo0HDY/s2KK9bsRr5TMuC+CjSOfGHcEDAscpK6UnzK9vk6lNnFz+bXp
S9JjHRdvmnOGan58edJJ+713BceqV5+lKDfKWLUfeP1l4y7i9+kWGc7T5Qo+eQyySv302bN48lOn
TV8YJ5e4avs1VNaQUoZYHar+RMhojnS5/2Ng1PZhii8NZ6m78OROOKnM2RVGzFf+eN+kjJLCWek1
1WTRm0kLPrOCAtsVVudsrF/Zd1npR9sVaz4n/ThKPnSg6PIBB68cl1kp7x87B9hfu3vuXpmRWxLH
IcRKrsSzoO9EYLr6BcdsNXvIzlkne+vIzBOZZexVxttvLNx/hHrmSe348qB89eip56kX+a8veb8C
1v3cQynOM8/NVVg/woFWEGLR2H5nL21uXnlrU6b3iLC/ap9WTFr55hL/dUvn+JUXht/SUus3N37E
Nt1ISt5ZaoT9I1Xzx5dZ9E1yZmYFT669+HUpcMrEu+fe7nqYTphJylz9fgYp077+6J0Jq1tGPhXc
Z69uGr4ur8D3XcayV9Pj3nzcJdf3PP+efiZjQ86PaVNzTG9URM56Jh8/UvvcgMU5Bk8V+oO53OBe
UKbpN3ZcUYkbJf/16jVrWEovXvist2g8qkec48fpu0uv+dTHazvGT746J/GH/uyEObVjr3sQDioO
tP38IlDtZMSyfKNFQ0Lpg5d4tpe4b11jo5EydFETvW+5bL3mMj9l9yarFP0xW7edcshUWuVJPuB+
NiSD/9PCdcTTsontfSPdrPqRc/s7rGxqdFbMyHeK2nzmLLX48+7OWTTnYSaR5uXV26qNzzQ1qSl8
ecHW96KediOtVS5av1XXvaHNetrkg87mt98omQTfurr6fHH60V9Xrk1bs9WN5EZSqjidSaqKXr5n
6MobuyoMfYcsufz2qINtecyy+Hbf7DFPzmlZke0+u7Dd9te9/TXyOvf74DUrdc9H1XzRbaitUE7M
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
i9knfO6Pb1p4zPz/+urP/dWLal+44xsPv+v2Lzzh3/8u84pbPvRbryn+cuvvfvku49HOr3z1PTd9
wnae9MHXPeN9t3z4RYPSxR/+8kt/+1XPv+j1b/3Te99S+JT27bsfeuzwt9e/+Vq7cdHs2w9/a+vf
vt79xtcyf1D7p39+8I+/9kGPee/FX3/b+3/v3NNqz6y86mNvyL3+xktXnn/T216w723Pt37hk5++
2PqzK/Ove/glv3Dm5Edv+R+nzn3mrjycrZ597mfedf7Ff/LGj23/2eNv/uO3/NbSq549f4/1/nff
UXz1LX9zV+Zhz7nx11uFf/mDv3ri//3rf3ro697SfZn2/tXsW0785CXPHf/j//m5b31h85XPr1w3
+ar2RS/+3Zt/6vbrvpC97eNP2feOU39uZz5U23ZeMPW8l3789YOp3PpPH73lj9JvesInv+u8ovO0
b7/b+a2HP+Kzj/6LG3761v032Re/6scu/9cPljs//6DVu5d/vfqEW1/8vrkPfOH4j9s333z7TYde
/qjPNv/0XHrlvQ97TeNpZ97wp3/z2Zf+9B/99S8eO1ypP/lLD1k49JXJ44/73upS9pqfvPX68Ydu
pb6z70cr/7x6/OcfUn3QdY/5xzte/Ws3feSL3Q98/fYnvGam+dIbjl7+wkfd/FedfP5Ng9/70BNf
u/zYv7v3FYdueNRfvviJKx978r98/ZXO0f9z7wtvvvhxt/9Z7w+fk/+dqcvf+4jei4/dULUfcuvD
rHceMkcnNr/0xj90X3rXnWc/fclTr1nOXrU2eeMbf+fUiRN/+Jnxf7m7d8eD7v7Eofd4C+U3X/OW
f/3Kn/64Xn/Fax/zleu//ORPPeprm1e94UL7f3zot1/+lBe+6je++itv/3r22f+SetK7nvm1Q4CN
//2I5/xz78Crf//aX/y3Vzzsmle/0pn7x/Nfe9trzKc/9uJzM/Unv/gTH7/jvc/09Mvueckj3v+Q
hTfp//f65zzrinsOzz5kafry5/7Te3/z8x//sV958Om77zr7uy9/9aKZfvr797/rl172lE+9+u1f
/tyDjQ95D/742370EY99wqnW9d8s/rf3fu5b77/hlYub7/pI6qNHL7/nloXXnf3Ut298zF23lb8D
x+IHe5/+xRtf8ta1F3zgwZ+/6KG3veDsx+/69BU3nfzW0a+P/4k3dvelh85+4kO3X3XbK0vGC1/+
ulf8xr8eOPShm6755b/9mv0ztx18ypcecuRnC28aPOOON7x665P3vuwJ1pdM6yXvy57/yMW/9Mjz
f3HD3zziQ3+377/d9LNPOfex/zV1Y2n9IUeef9Mn7v3yP//TQ7/8nJf/+1Mf9byPvfmfUoc+8YnS
h/v/+GfP+/aF72q/eNfDf1J787Odd935jn13v/af/+KuzU/N9f7uYO96513HWh/OfeOj11zxkvdd
PHPxjVf+ycYNb1h7zcem3/Hcnv30R7z83w48ZvszB83R3/3vD288+d6Zr47+zPL1F92CxoBX3d34
td9eesenp7/0N299739/1cPuvuGdH/zuHcUvvPNz12zc+45nVLef/qhnXfWIl43f9q2pZ//uRQd/
9FN//7D/vXngry95zYkffc3XX1v9nHbT7E/OvuR9P3/3xe6vbj933zMfX4VF+wsf/uaHz1s/9bRP
3fKRz9z9+Suav9b8YvbHLv+fj3nzR+/+h8///BMG537cetnUl776la8ufOVTn6y87vy94z/zmSXb
uHB2ffaFL3nUsx750+t3fuLxGy/47hfueNr+W//tyTccfeePvPStt704/bz089755f3PfOg73vuV
ew5dnnl37jEPuWX7Kb/zJmj6177r5p55+KPPvfyV73llZvbnls23FcyDt73l2Z/76I9Z2YV3feRV
j6s03nhmRZ/OHLnraRf98m/ecv1Frz50dvOXf/PF9df/0sN/c/T6D9yVevLPFqavefTzar/zXHv+
5VsvWr77hte//gt//vzzj/+Rt//x3957bf+mF35y61u/f/vHH/kjv3fp1p/ftPSa19nnLgJhp3DN
jWdv//Cvv+4nblr9qevf+YyHPuLT37rs3x/lvPAr1731xlcffNHTH7nPe5N57a9+84jW/8M7gJvo
U5vfnnrfc776nic9fenXHn/mW/964R8+8pkXrnzxId/79+98zLy8+qTXv35+/GWffpx51S3Xn37k
rc/LX/N7v7+4/6HLN33lju9233BLafanegdShVd94vPWHz36c4PPvvHG0pnfuvrWsf9z7dU3//0T
f/buv+zqL3lod/O2zbdf/bDvlt3NNz/5D4vvmP/MNw+9XHv/HU//nT83Lr/t5l/5xc/vv/xNKyOv
dO5584vOLt9z7eXPWvqHi35q/9uf88UP/sQXv/ein/7OmdGVDz4l99F9H/zxZz7kPW878rwb39Z4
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
AAUA
PG_FILES
mkdir "$tmp/inputs"
get(){
    curl --proto '=https' --proto-redir '=https' -fLsS --retry 3 --connect-timeout 15 --max-time 360 \
        --max-filesize 314572800 "$1" -o "$tmp/inputs/$2"
}
say "Construction de $image à partir de Debian • rendu $mode. Compter plusieurs minutes." "Building $image from Debian, $mode rendering. This takes several minutes."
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
        [[ -n $row ]] || fail "Le cœur $1 n’est pas publié pour Linux x86-64 par Libretro. Aucune image créée : réessayer plus tard." "Libretro does not publish the core $1 for Linux x86-64 right now. No image made: try again later."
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
    fail "Archive et index Libretro différents pour $1. Réessayer plus tard." "Libretro is updating the core $1. Try again later."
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
    fail 'Échec du test. Aucune image publiée : la version installée reste en place.' 'The test failed. No image published: the installed version stays.'
fi
grep -E '^OK •|^Autotest|^DRM OK|\[GL\]: Vendor:' "$tmp/check.log" || true
grep -Fq 'Autotest catalogue 4 OK' "$tmp/check.log" || fail 'Test incomplet.'
if [[ $mode == intel ]]; then
    renderer=$(grep -F '[GL]: Vendor:' "$tmp/check.log" | tail -1)
    [[ $renderer =~ Renderer:.*[Ii]ntel && $(grep -c '^DRM OK' "$tmp/check.log") == 2 ]] || fail 'Rendu Intel non confirmé.'
fi
docker image tag "$built" "$image"
say "PortallRetro prêt • $image" "PortallRetro is ready • $image"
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
        say "Aucun service modifié. Unraid → Docker → $app → Modifier → Référentiel : $image → Appliquer." \
            "No service changed. Unraid → Docker → $app → Edit → Repository: $image → Apply." \
            "Retour / Rollback : $previous"
    else
        say "Aucun service modifié. Pour utiliser la nouvelle image, puis revenir à l’ancienne au besoin :" \
            "No service changed. To use the new image (and the old one again if needed):" \
            "  cd $folder && sed -i 's|image: .*|image: $image|' docker-compose.yml && docker compose up -d --force-recreate" \
            "  cd $folder && sed -i 's|image: .*|image: $previous|' docker-compose.yml && docker compose up -d --force-recreate"
    fi
    exit
fi
warn_plus(){
    if docker container inspect PortallGames-Plus >/dev/null 2>&1 &&
       [[ $(docker container inspect -f '{{.State.Running}}' PortallGames-Plus) == true ]]; then
        say 'PortallGames-Plus est démarré. Les deux serveurs utilisent les mêmes ports : arrêter l’un avant de démarrer l’autre.' 'PortallGames-Plus is running and uses the same ports: stop one before starting the other.'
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
# No game, BIOS, key or game licence included. Trusted local network only: never forward these ports.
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
    printf '# ID affiché par l’app PortallRetro sur le P4 (8 caractères) / the ID the app shows\nPG_SCREEN=%s\n' "$screen" > "$folder/.env"
    set +C
    chmod 600 "$folder/.env"
    say "Fichier prêt / File ready: $compose"
    if [[ -z $screen ]]; then
        say "Écrire l’ID affiché par l’app après PG_SCREEN= dans $folder/.env (par exemple : nano $folder/.env)." "Write the ID the app shows after PG_SCREEN= in $folder/.env (for example: nano $folder/.env)."
    fi
    say "Démarrer / Start: cd $folder && docker compose up -d" \
        "Changer d’ID plus tard : modifier $folder/.env puis relancer cette commande." "To change the ID later: edit $folder/.env and run that command again." \
        "Copier ses propres jeux dans $roms/<console>, par exemple $roms/snes." "Copy your own games to $roms/<console>, for example $roms/snes."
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
<Config Name="Jeux / Games" Target="/roms" Default="$roms" Mode="ro" Description="Partage privé en lecture seule pour le conteneur. Uniquement vos propres jeux, obtenus légalement" Type="Path" Display="always" Required="true" Mask="false">$roms</Config>
<Config Name="Sauvegardes et BIOS / Saves and BIOS" Target="/data" Default="$data" Mode="rw" Description="Écriture requise pour UID 99 et GID 100. BIOS personnels obtenus légalement" Type="Path" Display="always" Required="true" Mask="false">$data</Config>
<Config Name="ID écran / Screen ID" Target="PG_SCREEN" Default="" Mode="" Description="8 caractères affichés par l’app sur le P4 / the 8 characters the app shows on the P4" Type="Variable" Display="always" Required="true" Mask="false">$screen</Config>
<Config Name="Rendu / Rendering" Target="PG_RENDER" Default="intel|cpu" Mode="" Description="Intel EGL ou rendu logiciel" Type="Variable" Display="always" Required="true" Mask="false">$mode</Config>
$device
<Config Name="PS2" Target="PG_PS2" Default="auto|pcsx2|play" Mode="" Description="Auto choisit Play! sans BIOS personnel" Type="Variable" Display="always" Required="true" Mask="false">auto</Config>
<Config Name="Cadence cible / Target rate" Target="PG_FPS" Default="60|45|30|0" Mode="" Description="0 pour cadence libre" Type="Variable" Display="always" Required="true" Mask="false">60</Config>
<Config Name="Langue initiale / First language" Target="PG_LANG" Default="en|fr|es|de|it|pt|nl|pl|tr|ja" Mode="" Description="La langue choisie dans le menu a priorité" Type="Variable" Display="always" Required="true" Mask="false">en</Config>
</Container>
XML
say "Modèle prêt. Docker → Ajouter un conteneur → $app." "Template ready. Docker → Add Container → $app."
if [[ -z $screen ]]; then
    say "Dans le formulaire, saisir dans « ID écran / Screen ID » les 8 caractères affichés par l’app PortallRetro, puis Appliquer." "In the form, type the 8 characters the PortallRetro app shows into “Screen ID”, then Apply."
fi
warn_plus
