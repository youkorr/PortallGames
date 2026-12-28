#!/bin/bash
# Builds the app for this PC: bash client/pc/build.sh FOLDER [sanitizers]. Takes only the headers of Gil's launcher.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$1
raw=https://raw.githubusercontent.com/giltal/ESP32_P4_Launcher/v0.52.0
mkdir -p "$out/inc/papp"
[[ -f /usr/include/jpeglib.h ]] || { sudo apt-get update -q; sudo apt-get install -yq libjpeg-turbo8-dev python3-pil; } >/dev/null
[[ -f $out/inc/papp_abi.h ]] || curl -fsSL "$raw/components/papp_abi/include/papp_abi.h" -o "$out/inc/papp_abi.h"
[[ -f $out/inc/papp/papp.h ]] || curl -fsSL "$raw/papp-sdk/include/papp/papp.h" -o "$out/inc/papp/papp.h"
printf '#define PAPP_APP_VERSION "%s"\n' "$(cat "$here/../retro/version.txt")" > "$out/ver.h"
flags=(-std=gnu++17 -g -O1 -w "-I$out/inc" "-I$here/.." -include "$out/ver.h" -DPG_RETRO -DPG_ONE -DPG_AUTO -DPG_PAD
    ${2:+-fsanitize=$2})
g++ "${flags[@]}" -Dmain=app_main -c "$here/../main.cpp" -o "$out/main.o" &
g++ "${flags[@]}" -c "$here/host.cpp" -o "$out/host.o"
wait $!
g++ "${flags[@]}" "$out/main.o" "$out/host.o" -ljpeg -lpthread -o "$out/app"
g++ "${flags[@]}" "$here/clock.cpp" -o "$out/clock"
"$out/clock"
