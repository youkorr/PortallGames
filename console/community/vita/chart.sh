#!/bin/sh
# Requires VitaSDK tools in PATH. Write to a new directory outside the sources.
set -eu
src=$(dirname "$0")/chart.c
out=$(mktemp -d)
arm-vita-eabi-gcc -O2 -Wl,-z,nocopyreloc "$src" -o "$out/chart.elf" -lSceDisplay_stub -lSceSysmem_stub
cd "$out"
vita-elf-create chart.elf chart.velf
vita-make-fself -s chart.velf eboot.bin
vita-mksfoex -s TITLE_ID=PGTEST001 "Portall Test" param.sfo
vita-pack-vpk -s param.sfo -b eboot.bin Portall-Test.vpk
echo "$out/Portall-Test.vpk"
