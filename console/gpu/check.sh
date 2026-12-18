#!/bin/bash
# A working Xvfb window is not proof of hardware rendering.
set -euo pipefail
log=$1
grep -Fq 'Autotest PortallGames OK' "$log" || exit 1
grep -Fq 'DRM OK • RetroArch utilise renderD128' "$log" || exit 1
render=$(grep -F '[GL]: Vendor:' "$log" | tail -1)
printf '%s\n' "$render"
[[ $render =~ Renderer:.*[Ii]ntel ]] || exit 1
if grep -Eiq 'llvmpipe|softpipe|swrast|virgl|software rasterizer' <<<"$render"; then exit 1; fi
