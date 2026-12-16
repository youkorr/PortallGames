#!/bin/bash
set -eu
name=portall-games-batocera
old=$name-avant-hd
if [ "${1:-}" = retour ]; then
  docker inspect "$old" >/dev/null
  if [ "$(docker inspect -f '{{index .Config.Labels "pg.waveshare"}}' "$name")" = 1 ]; then
    docker stop -t 3 "$name"
    docker rm "$name"
    docker rename "$old" "$name"
    docker start "$name"
  fi
  exit
fi
if docker inspect "$old" >/dev/null 2>&1; then echo "Sauvegarde déjà présente"; exit 1; fi
panel=$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$name" | grep '^PANEL=')
base=$(docker inspect -f '{{.Image}}' "$name")
file=$(cd "$(dirname "$0")" && pwd)/bridge.py
test -s "$file"
chmod 644 "$file"
opts=(--network host --read-only --memory=256m --cap-drop=ALL --security-opt=no-new-privileges --log-opt max-size=5m --log-opt max-file=2 -e "$panel" -e PANEL_MODE=waveshare --label pg.waveshare=1 -v "$file:/app/bridge.py:ro")
docker run --rm "${opts[@]}" --entrypoint python "$base" -Bc 'import sys; sys.path.insert(0,"/app"); import bridge as b; assert b.WIDTH==1024 and b.jpeg(b.canvas(1920,1080),False)'
docker stop -t 3 "$name"
docker rename "$name" "$old" || { docker start "$name"; exit 1; }
if ! docker create --name "$name" "${opts[@]}" "$base"; then
  docker rename "$old" "$name"
  docker start "$name"
  exit 1
fi
docker start "$name" || { bash "$0" retour; exit 1; }
sleep 4
docker logs --tail 6 "$name"
