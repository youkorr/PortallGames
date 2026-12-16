#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
panel="${1:?Indiquer IP du P4}"
dir=/mnt/user/appdata/portall-games/roms/nes
mkdir -p "$dir"
docker image inspect portall-games:0.1.0 >/dev/null
curl -fLsS --retry 2 'https://deb.debian.org/debian/pool/main/libr/libretro-nestopia/libretro-nestopia_1.53.0+20250119.git5b56b6b-1_amd64.deb' -o core.deb
echo 'ce1c9c85bc3c46c8547ece3bb988c53059e72ab3458bbecfaa87474070987fd4  core.deb' | sha256sum -c -
docker build -t portall-games:0.2.0 .
docker run --rm --read-only --network none --cap-drop=ALL --security-opt=no-new-privileges -i --entrypoint python portall-games:0.2.0 - <test_nes.py
if docker container inspect portall-games-nes >/dev/null 2>&1; then
  echo 'Conteneur existant. Vérifier PANEL puis utiliser docker start portall-games-nes.'
  exit 1
fi
docker create --name portall-games-nes --cpuset-cpus=10,11 --memory=2g --read-only --cap-drop=ALL --security-opt=no-new-privileges --log-opt max-size=5m --log-opt max-file=2 -v "$dir:/roms:ro" -e PANEL="$panel" portall-games:0.2.0
for name in portall-games portall-games-360p portall-games-silent; do
  if [ "$(docker inspect -f '{{.State.Running}}' "$name" 2>/dev/null || true)" = true ]; then docker stop -t 2 "$name"; fi
done
docker start portall-games-nes
docker logs --tail 8 portall-games-nes
