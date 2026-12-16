#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
fail(){ echo "$*" >&2; exit 1; }
panel=${1:?Indiquer IP du P4}
vm=Portall-Batocera
base=/mnt/user/domains
dir="$base/$vm"
disk="$dir/batocera.img"
image=batocera-x86_64-44-20261116.img.gz
md5=d8176192b9ea449f6de75c55c8b3a336
for cmd in docker virsh curl md5sum gzip ss truncate; do command -v "$cmd" >/dev/null || fail "Commande absente $cmd"; done
[[ -c /dev/kvm && -d /sys/class/net/br0 && -d /mnt/user ]] || fail 'KVM, br0 ou /mnt/user absent'

virsh list --all >/dev/null
if virsh dominfo "$vm" >/dev/null 2>&1 || docker inspect portall-games-batocera >/dev/null 2>&1; then fail 'Installation existante. Consulter le guide de reprise.'; fi
if ss -ltn | grep -q ':5998 '; then fail 'Port 5998 occupé'; fi
[[ ! -e "$dir" && ! -L "$dir" ]] || fail "Dossier existant préservé $dir"
checkram(){ awk '/MemAvailable:/{exit ($2<3145728)}' /proc/meminfo || fail 'Moins de 3 Gio disponibles'; }
checkram
mkdir -p "$base"
[[ $(df -Pk "$base" | awk 'END{print $4}') -gt 26214400 ]] || fail '25 Gio libres nécessaires'
if ! docker image inspect portall-games:0.1.0 >/dev/null 2>&1; then
  curl -fL --retry 2 https://raw.githubusercontent.com/youkorr/PortallGames/v0.1.0/downloads/PortallGames-Server.tar.gz -o base.tar.gz
  echo '4881ce9ea8129c88403581bd14fbf1ea100ad9a73ed3731312701d6cb65e748a  base.tar.gz' | sha256sum -c -
  docker load -i base.tar.gz
fi
docker build -t portall-games:0.3.1 .
docker run --rm --network none --entrypoint python portall-games:0.3.1 -c 'import ipaddress,sys; ip=ipaddress.IPv4Address(sys.argv[1]); assert ip.is_private and not ip.is_loopback and not ip.is_unspecified' "$panel"
if [[ ! -e "$image" ]]; then
  curl -fL --retry 3 -C - "https://mirrors.o2switch.fr/batocera/x86_64/stable/44/$image" -o "$image.part"
  mv -n "$image.part" "$image"
fi
echo "$md5  $image" | md5sum -c -
bash icon.sh --copy-only
mkdir "$dir"
gzip -dc "$image" > "$disk.part"
[[ $(stat -c %s "$disk.part") -le 17179869184 ]] || fail 'Image supérieure à 16 Gio, arrêt sans réduction'
truncate -s 16G "$disk.part"
mv -n "$disk.part" "$disk"
chmod 660 "$disk"
chown nobody:users "$disk"
virsh define vm.xml
docker create --name portall-games-batocera --network host --read-only --memory=256m --cap-drop=ALL --security-opt=no-new-privileges --log-opt max-size=5m --log-opt max-file=2 -e PANEL="$panel" portall-games:0.3.1
checkram
virsh start "$vm"
for c in portall-games portall-games-360p portall-games-silent portall-games-nes; do
  if [[ $(docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null || true) == true ]]; then docker stop -t 3 "$c"; fi
done
docker start portall-games-batocera
bash docker-icon.sh || echo "Icône Docker à vérifier dans Unraid"
echo 'Premier démarrage en cours. Ne pas interrompre le redimensionnement.'
virsh domdisplay "$vm"
