#!/bin/bash
# Unraid Docker Manager. Only update PortallGames' two PNGs and its UI entry.
set -euo pipefail
name=${1:-portall-games-batocera}
case "$name" in portall-games-batocera|portall-games-lakka|portall-games-debian) ;; *) exit 2 ;; esac
src=/boot/config/plugins/dynamix.vm.manager/templates/images/portallgames.png
state=/usr/local/emhttp/state/plugins/dynamix.docker.manager
store=/var/lib/docker/unraid/images
json=$state/docker.json
icon=$name-icon.png
url=/state/plugins/dynamix.docker.manager/images/$icon
[[ -f /etc/unraid-version && -d /var/lib/docker/unraid ]] || { echo 'Unraid avec Docker actif requis'; exit 1; }
docker container inspect "$name" --format 'Image={{.Config.Image}}  Logo={{index .Config.Labels "net.unraid.docker.icon"}}'
echo "7e768dcdb0197c586b086c498a74215553970e864e5d081f15dbd7e2e760ff21  $src" | sha256sum -c -
for dir in "$store" "$state/images"; do
  mkdir -p "$dir"
  if ! cmp -s "$src" "$dir/$icon"; then
    tmp=$(mktemp "$dir/.pg-icon.XXXXXX")
    cp "$src" "$tmp"
    chmod 644 "$tmp"
    mv -fT "$tmp" "$dir/$icon"
  fi
  cmp "$src" "$dir/$icon"
done
if [[ ! -s "$json" ]]; then echo "PNG installés. Ouvrir Docker dans Unraid."; exit 0; fi
if ! command -v jq >/dev/null; then echo 'PNG installés, jq requis pour actualiser docker.json'; exit 1; fi
json=$(readlink -f "$json")
jq -e 'type=="object" or .==[]' "$json" >/dev/null
if ! jq -e --arg n "$name" 'type=="object" and (.[$n]|type=="object")' "$json" >/dev/null; then
  echo 'PNG installés. Ouvrir Docker pour initialiser la fiche du conteneur.'
  exit 0
fi
echo "Ancien chemin : $(jq -r --arg n "$name" '.[$n].icon' "$json")"
if ! jq -e --arg n "$name" --arg u "$url" '.[$n].icon==$u' "$json" >/dev/null; then
  backup=$(mktemp /tmp/portallgames-ui.XXXXXX)
  cat "$json" > "$backup"
  echo "Sauvegarde temporaire : $backup"
  tmp=$(mktemp "$(dirname "$json")/.pg-ui.XXXXXX")
  jq -e --arg n "$name" --arg u "$url" '.[$n].icon=$u' "$backup" > "$tmp"
  chown --reference="$json" "$tmp"
  chmod --reference="$json" "$tmp"
  cmp -s "$backup" "$json" || { echo 'Cache en cours de modification, relancer ce script.'; exit 1; }
  mv -fT "$tmp" "$json"
fi
jq -er --arg n "$name" '.[$n].icon' "$json"
echo 'Actualiser la page Docker avec Ctrl + F5.'
