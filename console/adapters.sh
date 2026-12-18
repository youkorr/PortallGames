#!/bin/sh
set -eu
cd /opt/pg
mkdir -p pad
for core in /usr/lib/x86_64-linux-gnu/libretro/*_libretro.so /opt/pg/*_libretro.so; do
    cc -std=c11 -O2 -Wall -Wextra -Werror -fPIC -shared -o "pad/${core##*/}" pad.c \
        -Wl,-z,now,-z,relro,--no-as-needed -Wl,-rpath,"${core%/*}" "$core" -ldl
done
