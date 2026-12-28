#!/bin/bash
# Build from a self-contained release directory. Never include the user's ROMs in the build.
set -euo pipefail
cd "$(dirname "$0")"
[[ $(uname -m) == x86_64 ]] || { echo "Unraid x86-64 requis"; exit 1; }
image=portall-games:1.0-preview1
context=$(mktemp -d "$PWD/.pg-build.XXXXXXXX")
trap 'rm -rf -- "$context"' EXIT
cp Dockerfile deps.sh adapters.sh pad.c cores.py app.py between.py connect.py edges.py frames.py psp.py retro.py library.py ui.py smoke.py test_console.py Comete.nes icon.png "$context/"
mkdir "$context/inputs"
get() {
    curl --proto '=https' --proto-redir '=https' -fLsS --retry 3 --connect-timeout 15 --max-time 240 \
        --max-filesize 67108864 "$1" -o "$context/inputs/$2"
}
base=https://buildbot.libretro.com/nightly/linux/x86_64/latest
echo "Téléchargement des cœurs supplémentaires depuis Libretro"
# "latest" is cached independently from its index. Ask for the current
# index and version the ZIP URL by its expected CRC. cores.py checks it again.
get "$base/.index-extended?pg=$(date +%s)" index
for core in ppsspp genesis_plus_gx pcsx_rearmed; do
    file="${core}_libretro.so.zip"
    crc=$(awk -v file="$file" '$3==file {print $2}' "$context/inputs/index")
    [[ $crc =~ ^[0-9a-f]{8}$ ]] || { echo "Index Libretro invalide pour $core" >&2; exit 1; }
    get "$base/$file?crc=$crc" "$core.zip"
done
get https://buildbot.libretro.com/assets/system/PPSSPP.zip assets.zip
docker build -t "$image" "$context"
