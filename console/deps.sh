#!/bin/sh
set -eu
export DEBIAN_FRONTEND=noninteractive
# Keep the Ozone font and icons, skip the optional wallpaper and multilingual font packs.
printf '%s\n' 'path-exclude=/usr/share/libretro/assets/wallpapers/*' \
  'path-exclude=/usr/share/fonts/truetype/noto/*' >/etc/dpkg/dpkg.cfg.d/pg
apt-get -o Acquire::Retries=3 update --error-on=any
apt-get -o Acquire::Retries=3 install -y --no-install-recommends \
    python3-pil gcc libc6-dev ca-certificates xvfb libxtst6 libgl1-mesa-dri libglx-mesa0 \
    fonts-dejavu-core retroarch libretro-core-info libretro-nestopia libretro-gambatte \
    libretro-mgba libretro-bsnes-mercury-performance libretro-desmume
