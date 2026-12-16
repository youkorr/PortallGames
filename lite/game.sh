#!/bin/sh
export SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy
export LD_PRELOAD=/console.so
exec /bin/ra -v -c /retroarch.cfg "$@"
