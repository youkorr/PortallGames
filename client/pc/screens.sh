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
# the screens first, then the faults: all at once slows a small PC below what the test asks for
bad=0
for job in "${jobs[@]}"; do wait "$job" || bad=1; done
jobs=()
# the Tab5 on a link that holds the answers back for 0.7 s every 3 s: the game goes on
PG_STALL=700 timeout 90 python3 -B "$here/run.py" "$1/stage" "$1/app" 1280 720 513 "$1/stall-" & jobs+=($!)
# and with threads that interrupt each other right after reading the clock
PG_PREEMPT=97 timeout 90 python3 -B "$here/run.py" "$1/stage" "$1/app" 1280 720 513 "$1/preempt-" & jobs+=($!)
# and with all that leaves the board in 300 ms lost every 2 s: the first answer after it says the rest
PG_LOSS=300 timeout 90 python3 -B "$here/run.py" "$1/stage" "$1/app" 1280 720 513 "$1/loss-" & jobs+=($!)
for job in "${jobs[@]}"; do wait "$job" || bad=1; done
jobs=()
# and with a network that lets no datagram through: the answers stay on TCP
PG_NO_UDP=1 timeout 90 python3 -B "$here/run.py" "$1/stage" "$1/app" 1280 720 513 "$1/tcp-" & jobs+=($!)
for job in "${jobs[@]}"; do wait "$job" || bad=1; done
exit $bad
