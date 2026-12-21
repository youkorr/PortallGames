# PortallRetro public edition. Always built from Debian, never from an older PortallGames image.
FROM debian:13-slim AS runtime
USER root
WORKDIR /opt/pg
COPY inputs/virtualgl.deb /tmp/
RUN set -eu; export DEBIAN_FRONTEND=noninteractive; \
    apt-get -o Acquire::Retries=3 update --error-on=any; \
    echo 'df3f7788ce41b182a47c0d298e5cd6d2d63579522cb41825970b7726e825485e  /tmp/virtualgl.deb' | sha256sum -c -; \
    printf '%s\n' 'path-exclude=/usr/share/libretro/assets/wallpapers/*' 'path-exclude=/usr/share/fonts/truetype/noto/*' >/etc/dpkg/dpkg.cfg.d/pg; \
    apt-get -o Acquire::Retries=3 install -y --no-install-recommends \
      python3-pil ca-certificates xvfb libxtst6 libgl1-mesa-dri libglx-mesa0 \
      fonts-dejavu-core retroarch libretro-core-info libretro-nestopia libretro-gambatte \
      libretro-mgba libretro-bsnes-mercury-performance libretro-desmume libegl-mesa0 libxv1 libglu1-mesa libegl1 \
      libusb-1.0-0 libcurl4t64 libgomp1 libxi6 libudev1 libepoxy0 libsamplerate0 libvulkan1 libopengl0 liblz4-1 libfontconfig1 \
      fonts-noto-cjk fonts-ibm-plex mesa-vulkan-drivers; \
    test -s /usr/share/fonts/truetype/ibm-plex/IBMPlexSans-SemiBold.ttf || find /usr/share/fonts -name 'IBMPlexSans-SemiBold.*' | grep -q .; \
    dpkg-deb -x /tmp/virtualgl.deb /; ldconfig; \
    test -x /opt/VirtualGL/bin/vglrun; \
    rm -rf /var/lib/apt/lists/* /tmp/virtualgl.*
FROM runtime AS compile
RUN apt-get -o Acquire::Retries=3 update --error-on=any && apt-get -o Acquire::Retries=3 install -y --no-install-recommends gcc libc6-dev
COPY inputs/ inputs/
COPY adapters.sh pad.c cores.py install.py edition.py library.py resources.py bios.py ./
RUN set -eu; python3 -B install.py; sh adapters.sh; mkdir -p /stage/system; \
    cp -a pad /stage/; cp *_libretro.so /stage/; \
    cp -a system/dolphin-emu system/pcsx2 system/PPSSPP system/emutos /stage/system/; \
    chmod -R a+rX /stage
FROM runtime
LABEL org.portall.owner="portallretro-1" org.opencontainers.image.title="PortallRetro" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.description="Public edition. No games, BIOS, firmware, keys or game licences included."
COPY --from=compile /stage/ ./
COPY --chmod=644 *.py *.md strings.txt Comete.nes icon.png ./
RUN chmod 755 /opt /opt/pg && test -s system/PPSSPP/ppge_atlas.zim && test -s system/emutos/etos192us.img && \
    for f in *vita3k* *xemu* *xenia* *genesis_plus_gx* *fbneo* pad/*vita3k* pad/*xemu* pad/*xenia* pad/*genesis_plus_gx* pad/*fbneo*; do \
      [ ! -e "$f" ] || { echo "Cœur exclu présent : $f"; exit 1; }; done
ENV HOME=/tmp/player XDG_RUNTIME_DIR=/tmp/runtime LP_NUM_THREADS=2 LANG=C.UTF-8 PG_RENDER=cpu PG_FPS=60 PG_LANG=en
USER 99:100
ENTRYPOINT ["python3","-Bu","/opt/pg/salon.py"]
