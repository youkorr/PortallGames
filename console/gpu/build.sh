#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
docker image inspect portall-games:1.0-preview1 >/dev/null || {
    echo 'Image locale portall-games:1.0-preview1 requise.' >&2
    exit 1
}
ctx=$(mktemp -d "$PWD/.build.XXXXXXXX")
trap 'rm -rf -- "$ctx"' EXIT
cp Dockerfile app.py retro.py smoke.py test_gpu.py "$ctx/"
curl -fLsS --retry 3 --connect-timeout 15 --max-time 180 --proto '=https' --proto-redir '=https' \
    https://github.com/VirtualGL/virtualgl/releases/download/3.1.5/virtualgl_3.1.5_amd64.deb -o "$ctx/virtualgl.deb"
docker build -t portall-games:1.0-preview2 "$ctx"
