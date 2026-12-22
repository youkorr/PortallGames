#!/bin/bash
# The app against the server code on every screen size of the launcher's boards: bash client/pc/screens.sh FOLDER
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python3 -B "$here/../../console/portallretro/package.py" --stage "$1/stage"
jobs=()
# 7" boards, 7B with panel surfaces, 4.3", Tab5, Tab5 with panel surfaces mounted either way, 3.5"
for size in '1024 600 0' '1024 600 258' '800 480 0' '1280 720 0' '1280 720 513' '1280 720 515' '480 320 0'; do
    read -r w h r <<<"$size"
    timeout 90 python3 -B "$here/run.py" "$1/stage" "$1/app" "$w" "$h" "$r" "$1/${w}x$h-$r-" & jobs+=($!)
done
bad=0
for job in "${jobs[@]}"; do wait "$job" || bad=1; done
exit $bad
