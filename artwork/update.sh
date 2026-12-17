#!/bin/bash
set -eu
cd "$(dirname "$0")"
bash icon.sh --copy-only
for app in portall-games-batocera portall-games-lakka portall-games-debian; do
  if docker container inspect "$app" >/dev/null 2>&1; then
    bash docker-icon.sh "$app"
  fi
done
