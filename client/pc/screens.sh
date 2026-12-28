#!/bin/bash
# The app against the server code on every screen size of the launcher's boards: bash client/pc/screens.sh FOLDER
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python3 -B "$here/../../console/portallretro/package.py" --stage "$1/stage"
bad=0
jobs=()
run(){ # FOLDER WIDTH HEIGHT RESERVED NAME
    timeout 90 python3 -B "$here/run.py" "$1/stage" "$1/app" "$2" "$3" "$4" "$1/$5-" & jobs+=($!)
}
# Four at a time: more of them slow a small PC below what each is asked for.
end(){ for job in "${jobs[@]}"; do wait "$job" || bad=1; done; jobs=(); }
# 7" boards, 7B with panel surfaces, Tab5, Tab5 with panel surfaces
run "$1" 1024 600 0 1024x600-0
run "$1" 1024 600 258 1024x600-258
run "$1" 1280 720 0 1280x720-0
run "$1" 1280 720 513 1280x720-513
end
# 4.3", 3.5", Tab5 mounted the other way, and a network that lets no datagram through: the answers stay on TCP
run "$1" 800 480 0 800x480-0
run "$1" 480 320 0 480x320-0
run "$1" 1280 720 515 1280x720-515
PG_NO_UDP=1 run "$1" 1280 720 513 tcp
end
# the Tab5 on a link that holds the answers back for 0.7 s every 3 s: the game goes on
PG_STALL=700 run "$1" 1280 720 513 stall
# and with threads that interrupt each other right after reading the clock
PG_PREEMPT=97 run "$1" 1280 720 513 preempt
# and with all that leaves the board in 300 ms lost every 2 s: the first answer after it says the rest
PG_LOSS=300 run "$1" 1280 720 513 loss
end
exit $bad
