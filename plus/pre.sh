#!/bin/bash
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")"
fail(){ echo "$*" >&2; exit 1; }
vm=Portall-Debian-Plus
dir=/mnt/user/domains/$vm
[[ -c /dev/dri/renderD128 && -d /sys/class/net/br0 ]] || fail "GPU ou br0 absent"
[[ $(virsh domstate Portall-Debian) == 'shut off' ]] || fail "Arrêter Debian proprement avant de continuer"
[[ $(docker inspect -f '{{.State.Running}}' portall-games-auto) == false ]] || fail "Arrêter portall-games-auto"
[[ $(awk '/MemAvailable:/{print $2}' /proc/meminfo) -ge 3145728 ]] || fail 'Moins de 3 Gio libres'
[[ -d /mnt/user/PortallGames && ! -L /mnt/user/PortallGames ]] || fail "Créer le partage privé PortallGames"
cd /mnt/user/PortallGames
[[ ! -L roms ]] || fail "Lien roms refusé"
for d in roms roms/{psp,psx,ps2,nes,snes,gba,gb,gbc,nds,n64,gamecube,wii,arcade,fbneo,mame,dreamcast,saturn,megadrive,mastersystem,gamegear,pcengine,atari,amiga,dos,scummvm,autres}; do
    if [[ ! -e $d && ! -L $d ]]; then install -d -o nobody -g users -m 0755 "$d"; fi
done
cd - >/dev/null
