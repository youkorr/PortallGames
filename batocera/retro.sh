#!/bin/bash
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")"
base=portall-games-batocera
trial=portall-games-pad060
[[ $(virsh domstate Portall-Batocera) == running ]]
[[ $(docker inspect -f '{{.State.Running}}' "$base") == true ]] || { echo "Démarrer $base et terminer les autres essais"; exit 1; }
image=$(docker inspect -f '{{.Image}}' "$base")
panel=$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$base"|grep '^PANEL=')
opts=(--network host --read-only --memory=256m --cap-drop=ALL --security-opt=no-new-privileges -e "$panel" -e PANEL_MODE=waveshare -e PG_PAD=1 -e PG_DELTA=1 -e PG_QUALITY=80 -v "$PWD/bridge.py:/app/bridge.py:ro")
chmod 644 bridge.py
docker run --rm "${opts[@]}" --entrypoint python "$image" -Bc 'import sys; sys.path.insert(0,"/app");import bridge as b;assert b.PAD and b.jpeg(b.canvas(1024,600),False)'
agent=$(gzip -c pad.py | base64 | tr -d '\n')
rom=$(gzip -c Comete.nes | base64 | tr -d '\n')
tmp=$(mktemp -d)
mkfifo "$tmp/in"
id=
pid=
restore=0
cleanup(){
  if [[ -n $pid ]]; then kill "$pid" 2>/dev/null || true; fi
  if [[ -n $id ]]; then docker rm -f "$id" >/dev/null || true; fi
  rm -f "$tmp/in"
  rmdir "$tmp"
  if [[ $restore == 1 ]]; then docker start "$base"; fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP
id=$(docker create --name "$trial" --log-opt max-size=1m --log-opt max-file=1 "${opts[@]}" "$image")
restore=1
docker stop -t 3 "$base"
docker start "$id" >/dev/null
docker logs -f "$id" >"$tmp/in" &
pid=$!
echo "Ouvrir PortallPad. Ctrl+C pour rétablir la passerelle initiale."
ssh -T -o ServerAliveInterval=5 -o ServerAliveCountMax=3 root@batocera.local "python3 -u -c 'import gzip,base64;rom=gzip.decompress(base64.b64decode(\"$rom\"));exec(gzip.decompress(base64.b64decode(\"$agent\")))'" <"$tmp/in"
