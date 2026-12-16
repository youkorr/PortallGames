#!/bin/bash
# Compare JPEG quality levels on an existing Waveshare installation.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")"
name=portall-games-batocera
trial=portall-games-video-trial
duration=${1:-60}
case ${2:-80} in
  compare) modes=(92 80) ;;
  92|80|75) modes=("${2:-80}") ;;
  *) echo "Usage: bash play.sh [secondes] [compare|92|80|75]" >&2; exit 2 ;;
esac
[[ $duration =~ ^[1-9][0-9]{0,2}$ ]] || exit 2
[[ $(virsh domstate Portall-Batocera) == running ]] || { echo "Démarrer Portall-Batocera."; exit 1; }
[[ $(docker inspect -f '{{.State.Running}}' "$name") == true ]] || { echo "Démarrer $name."; exit 1; }
if [[ -n $(docker ps -q --filter "name=^/${trial}(-.*)?$") ]]; then
  echo "Un essai est déjà actif."; exit 1
fi
img=$(docker inspect -f '{{.Image}}' "$name")
panel=$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$name" | grep '^PANEL=')
chmod 644 bridge.py
opts=(--network host --read-only --memory=256m --cap-drop=ALL --security-opt=no-new-privileges -e "$panel" -e PANEL_MODE=waveshare -v "$PWD/bridge.py:/app/bridge.py:ro")
docker run --rm "${opts[@]}" -e PG_DELTA=1 --entrypoint python "$img" -Bc 'import sys; sys.path.insert(0,"/app"); import bridge as b; assert b.QUALITY==92 and b.DELTA and b.jpeg(b.canvas(1024,600),False)'
id=
cleanup(){
  if [[ -n $id ]]; then docker rm -f "$id" >/dev/null || true; fi
  docker start "$name"
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP
docker stop -t 3 "$name"
for mode in "${modes[@]}"; do
  echo "PortallGames 0.5.0-test1 — JPEG $mode — $duration s"
  id=$(docker create --name "$trial-$$-$mode" "${opts[@]}" -e PG_DELTA=1 -e PG_QUALITY="$mode" "$img")
  docker start "$id" >/dev/null
  timeout "${duration}s" docker logs -f "$id" || [[ $? == 124 ]]
  [[ $(docker inspect -f '{{.State.Running}}' "$id") == true ]] || { echo "Passerelle interrompue"; exit 1; }
  docker stop -t 2 "$id" >/dev/null
  docker rm "$id" >/dev/null
  id=
done
